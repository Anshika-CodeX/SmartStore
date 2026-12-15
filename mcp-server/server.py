"""SmartStore Agentic MCP Server (FastMCP) supporting streamable-http and stdio.

Enforces Bearer Agent JWT auth and per-tool scope validation, forwarding requests
to the backend /agent/v1/* endpoints.
"""
import argparse
import contextvars
import json
import os
from typing import Any

import httpx
import jwt
from mcp.server.fastmcp import FastMCP
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

BACKEND_BASE_URL = os.getenv("BACKEND_BASE_URL", "http://localhost:8000").rstrip("/")
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me-in-production-32bytes")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8001"))

_current_token: contextvars.ContextVar[str] = contextvars.ContextVar("mcp_agent_token", default="")
_current_scopes: contextvars.ContextVar[list[str]] = contextvars.ContextVar("mcp_agent_scopes", default=[])

mcp = FastMCP(
    "SmartStore Inventory & Catalog MCP",
    host=MCP_HOST,
    port=MCP_PORT,
    stateless_http=True,
)


def _exchange_env_credentials_sync() -> str:
    """For stdio mode when MCP_AGENT_TOKEN isn't pre-set, exchange client_id + api_key."""
    env_token = os.getenv("MCP_AGENT_TOKEN", "").strip()
    if env_token:
        return env_token
    cid = os.getenv("MCP_AGENT_CLIENT_ID", "").strip()
    key = os.getenv("MCP_AGENT_API_KEY", "").strip()
    if cid and key:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(f"{BACKEND_BASE_URL}/api/agent/login", json={"client_id": cid, "api_key": key})
            resp.raise_for_status()
            return resp.json()["access_token"]
    raise PermissionError("Missing Bearer agent token (set Authorization header or MCP_AGENT_TOKEN / MCP_AGENT_CLIENT_ID)")


def _decode_and_check_scope(required_scope: str) -> str:
    token = _current_token.get()
    scopes = _current_scopes.get()

    if not token:
        token = _exchange_env_credentials_sync()
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        if payload.get("token_type") != "agent":
            raise PermissionError("401 Unauthorized: token is not an agent JWT")
        scopes = payload.get("scopes") or []

    if required_scope not in scopes:
        raise PermissionError(
            f"403 Forbidden: agent token lacks required scope '{required_scope}'. Granted: {scopes}"
        )
    return token


async def _backend_request(method: str, path: str, required_scope: str, **kwargs) -> dict[str, Any]:
    token = _decode_and_check_scope(required_scope)
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bearer {token}"
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.request(method, f"{BACKEND_BASE_URL}{path}", headers=headers, **kwargs)
    if resp.status_code == 403:
        raise PermissionError(f"403 Forbidden from backend: {resp.text}")
    if resp.status_code >= 400:
        raise RuntimeError(f"Backend error {resp.status_code}: {resp.text}")
    return resp.json()


@mcp.tool()
async def list_products(page: int = 1, limit: int = 20, category: str = "") -> dict[str, Any]:
    """List SmartStore catalog products with optional category filter and pagination. Requires scope: catalog:read."""
    params: dict[str, Any] = {"page": page, "limit": limit}
    if category:
        params["category"] = category
    return await _backend_request("GET", "/agent/v1/catalog", "catalog:read", params=params)


@mcp.tool()
async def get_product(sku: str) -> dict[str, Any]:
    """Get full product details and variants for a specific SKU. Requires scope: catalog:read."""
    return await _backend_request("GET", f"/agent/v1/catalog/{sku.upper()}", "catalog:read")


@mcp.tool()
async def search_products(query: str, limit: int = 20) -> dict[str, Any]:
    """Search SmartStore products by keyword, SKU, or category. Requires scope: catalog:read."""
    return await _backend_request("GET", "/agent/v1/catalog", "catalog:read", params={"search": query, "limit": limit})


@mcp.tool()
async def get_inventory(sku: str = "", low_stock_only: bool = False) -> dict[str, Any]:
    """Get inventory stock levels for a specific SKU or list all inventory. Requires scope: inventory:read."""
    if sku:
        return await _backend_request("GET", f"/agent/v1/inventory/{sku.upper()}", "inventory:read")
    return await _backend_request(
        "GET",
        "/agent/v1/inventory",
        "inventory:read",
        params={"low_stock_only": low_stock_only, "limit": 50},
    )


@mcp.tool()
async def update_inventory(sku: str, quantity: int) -> dict[str, Any]:
    """Update stock quantity for a SKU. Requires scope: inventory:write."""
    return await _backend_request(
        "PATCH",
        f"/agent/v1/inventory/{sku.upper()}",
        "inventory:write",
        json={"quantity": quantity},
    )


@mcp.tool()
async def low_stock_report(below: int = 15) -> dict[str, Any]:
    """Return products with inventory below the given threshold. Requires scope: inventory:read."""
    return await _backend_request(
        "GET",
        "/agent/v1/inventory",
        "inventory:read",
        params={"below": below, "limit": 50},
    )


@mcp.tool()
async def sales_summary(days: int = 30) -> dict[str, Any]:
    """Get aggregated sales revenue, orders, category breakdown, and top SKUs. Requires scope: sales:read."""
    return await _backend_request(
        "GET",
        "/agent/v1/sales/summary",
        "sales:read",
        params={"days": days},
    )


@mcp.tool()
async def create_product(sku: str, name: str, price: float, stock: int = 20, category: str = "Apparel") -> dict[str, Any]:
    """Create a new product in the catalog. Scope-restricted: requires catalog:write."""
    return await _backend_request(
        "POST",
        "/agent/v1/catalog",
        "catalog:write",
        json={"sku": sku, "name": name, "price": price, "stock": stock, "category": category},
    )


@mcp.resource("catalog://products")
async def catalog_products_resource() -> str:
    """Live JSON resource of the SmartStore product catalog."""
    res = await _backend_request("GET", "/agent/v1/catalog", "catalog:read", params={"limit": 60})
    return json.dumps(res, indent=2)


@mcp.resource("catalog://product/{sku}")
async def catalog_product_resource(sku: str) -> str:
    """Live JSON resource for a single product SKU."""
    res = await _backend_request("GET", f"/agent/v1/catalog/{sku.upper()}", "catalog:read")
    return json.dumps(res, indent=2)


class BearerAgentAuthMiddleware(BaseHTTPMiddleware):
    """Require valid Bearer agent JWT on HTTP /mcp requests before passing to FastMCP."""

    async def dispatch(self, request, call_next):
        if request.url.path == "/health":
            return JSONResponse({"status": "ok", "service": "smartstore-mcp-server"})

        auth_header = request.headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "UNAUTHORIZED", "message": "Missing Authorization: Bearer <agent_jwt> header"}},
            )
        token = auth_header.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        except jwt.PyJWTError as exc:
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "INVALID_TOKEN", "message": str(exc)}},
            )
        if payload.get("token_type") != "agent":
            return JSONResponse(
                status_code=403,
                content={"error": {"code": "FORBIDDEN", "message": "Agent JWT required"}},
            )

        tok_reset = _current_token.set(token)
        scp_reset = _current_scopes.set(payload.get("scopes") or [])
        try:
            return await call_next(request)
        finally:
            _current_token.reset(tok_reset)
            _current_scopes.reset(scp_reset)


def build_http_app():
    app = mcp.streamable_http_app()
    app.add_middleware(BearerAgentAuthMiddleware)
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SmartStore MCP Server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="http")
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        import uvicorn
        uvicorn.run(build_http_app(), host=MCP_HOST, port=MCP_PORT)
