from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from ..auth import require_scopes
from ..database import get_db
from ..models import Agent, Inventory, Product, Sale
from ..schemas import AgentEnvelope, InventoryPatch, ProductCreate

router = APIRouter(tags=["Agentic JSON API"])


def _envelope(data, meta: dict | None = None) -> dict:
    return {"data": data, "meta": meta or {}, "error": None}


@router.get("/agent/v1/catalog")
def agent_catalog(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    category: str = Query(default=""),
    search: str = Query(default=""),
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    agent: Agent = Depends(require_scopes("catalog:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Product).outerjoin(Inventory, Inventory.product_id == Product.id)
    if category:
        q = q.filter(Product.category.ilike(f"%{category.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Product.name.ilike(term), Product.sku.ilike(term), Product.category.ilike(term)))
    if min_price is not None:
        q = q.filter(Product.price >= min_price)
    if max_price is not None:
        q = q.filter(Product.price <= max_price)

    total = q.count()
    items = q.order_by(Product.id.asc()).offset((page - 1) * limit).limit(limit).all()
    data = [
        {
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "brand": p.brand,
            "price": p.price,
            "mrp": p.mrp,
            "currency": "INR",
            "in_stock": (p.inventory.quantity if p.inventory else 0) > 0,
            "stock": p.inventory.quantity if p.inventory else 0,
            "image_url": p.image_url,
            "variants": [{"variant_sku": v.variant_sku, "size": v.size, "color": v.color} for v in p.variants],
        }
        for p in items
    ]
    return _envelope(data, {"page": page, "limit": limit, "total": total, "agent": agent.client_id})


@router.post("/agent/v1/catalog", status_code=status.HTTP_201_CREATED)
def agent_catalog_create(
    payload: ProductCreate,
    agent: Agent = Depends(require_scopes("catalog:write")),
    db: Session = Depends(get_db),
):
    sku = payload.sku.strip().upper()
    if db.query(Product).filter(Product.sku == sku).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"data": None, "meta": {}, "error": {"code": "CONFLICT", "message": f"SKU '{sku}' already exists"}},
        )
    prod = Product(
        sku=sku,
        name=payload.name.strip(),
        category=payload.category.strip(),
        brand=payload.brand.strip(),
        description=payload.description,
        price=payload.price,
        mrp=payload.mrp if payload.mrp and payload.mrp >= payload.price else payload.price,
        image_url=payload.image_url or f"https://placehold.co/400x500/1e293b/f8fafc?text={sku}",
        is_active=True,
    )
    db.add(prod)
    db.flush()
    db.add(Inventory(
        product_id=prod.id,
        sku=sku,
        quantity=payload.stock,
        reorder_level=payload.reorder_level,
        warehouse=payload.warehouse,
    ))
    db.commit()
    return _envelope(
        {"sku": prod.sku, "name": prod.name, "category": prod.category, "price": prod.price, "stock": payload.stock},
        {"agent": agent.client_id, "created": True},
    )


@router.get("/agent/v1/catalog/{sku}")
def agent_catalog_item(
    sku: str,
    agent: Agent = Depends(require_scopes("catalog:read")),
    db: Session = Depends(get_db),
):
    p = db.query(Product).filter(Product.sku == sku.upper()).first()
    if not p:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"data": None, "meta": {}, "error": {"code": "NOT_FOUND", "message": f"SKU '{sku}' not found"}},
        )
    return _envelope(
        {
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "brand": p.brand,
            "description": p.description,
            "price": p.price,
            "mrp": p.mrp,
            "currency": "INR",
            "stock": p.inventory.quantity if p.inventory else 0,
            "warehouse": p.inventory.warehouse if p.inventory else "Gurugram-DC-01",
            "image_url": p.image_url,
            "variants": [{"variant_sku": v.variant_sku, "size": v.size, "color": v.color} for v in p.variants],
        },
        {"agent": agent.client_id},
    )


@router.get("/agent/v1/inventory")
def agent_inventory_list(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    low_stock_only: bool = Query(default=False),
    below: int | None = Query(default=None, ge=0),
    warehouse: str = Query(default=""),
    agent: Agent = Depends(require_scopes("inventory:read")),
    db: Session = Depends(get_db),
):
    q = db.query(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)
    if low_stock_only:
        q = q.filter(Inventory.quantity <= Inventory.reorder_level)
    if below is not None:
        q = q.filter(Inventory.quantity < below)
    if warehouse:
        q = q.filter(Inventory.warehouse == warehouse)

    total = q.count()
    rows = q.order_by(Inventory.quantity.asc()).offset((page - 1) * limit).limit(limit).all()
    data = [
        {
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "quantity": inv.quantity,
            "reorder_level": inv.reorder_level,
            "low_stock": inv.quantity <= inv.reorder_level,
            "warehouse": inv.warehouse,
            "updated_at": inv.updated_at.isoformat() if inv.updated_at else None,
        }
        for p, inv in rows
    ]
    return _envelope(data, {"page": page, "limit": limit, "total": total, "agent": agent.client_id})


@router.get("/agent/v1/inventory/{sku}")
def agent_inventory_get(
    sku: str,
    agent: Agent = Depends(require_scopes("inventory:read")),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Product, Inventory)
        .join(Inventory, Inventory.product_id == Product.id)
        .filter(Product.sku == sku.upper())
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"data": None, "meta": {}, "error": {"code": "NOT_FOUND", "message": f"Inventory '{sku}' not found"}},
        )
    p, inv = row
    return _envelope(
        {
            "sku": p.sku,
            "name": p.name,
            "quantity": inv.quantity,
            "reorder_level": inv.reorder_level,
            "low_stock": inv.quantity <= inv.reorder_level,
            "warehouse": inv.warehouse,
        },
        {"agent": agent.client_id},
    )


@router.patch("/agent/v1/inventory/{sku}")
def agent_inventory_patch(
    sku: str,
    payload: InventoryPatch,
    agent: Agent = Depends(require_scopes("inventory:write")),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Product, Inventory)
        .join(Inventory, Inventory.product_id == Product.id)
        .filter(Product.sku == sku.upper())
        .first()
    )
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"data": None, "meta": {}, "error": {"code": "NOT_FOUND", "message": f"Inventory '{sku}' not found"}},
        )
    p, inv = row
    new_qty = inv.quantity
    if payload.quantity is not None:
        new_qty = payload.quantity
    elif payload.delta is not None:
        new_qty = inv.quantity + payload.delta
    if new_qty < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"data": None, "meta": {}, "error": {"code": "INVALID_QUANTITY", "message": "Resulting quantity cannot be negative"}},
        )
    inv.quantity = new_qty
    if payload.reorder_level is not None:
        inv.reorder_level = payload.reorder_level
    if payload.warehouse is not None:
        inv.warehouse = payload.warehouse
    db.commit()
    db.refresh(inv)
    return _envelope(
        {
            "sku": p.sku,
            "name": p.name,
            "quantity": inv.quantity,
            "reorder_level": inv.reorder_level,
            "warehouse": inv.warehouse,
        },
        {"agent": agent.client_id, "updated": True},
    )


@router.get("/agent/v1/sales/summary")
def agent_sales_summary(
    days: int = Query(default=30, ge=1, le=365),
    agent: Agent = Depends(require_scopes("sales:read")),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    totals = (
        db.query(func.count(Sale.id), func.sum(Sale.quantity), func.sum(Sale.total_amount))
        .filter(Sale.sold_at >= cutoff)
        .first()
    )
    by_category = (
        db.query(Product.category, func.sum(Sale.total_amount).label("rev"), func.sum(Sale.quantity).label("units"))
        .join(Sale, Sale.product_id == Product.id)
        .filter(Sale.sold_at >= cutoff)
        .group_by(Product.category)
        .order_by(desc("rev"))
        .all()
    )
    top_skus = (
        db.query(Sale.sku, Product.name, func.sum(Sale.total_amount).label("rev"), func.sum(Sale.quantity).label("units"))
        .join(Product, Sale.product_id == Product.id)
        .filter(Sale.sold_at >= cutoff)
        .group_by(Sale.sku, Product.name)
        .order_by(desc("rev"))
        .limit(10)
        .all()
    )
    return _envelope(
        {
            "window_days": days,
            "total_orders": int(totals[0] or 0),
            "total_units_sold": int(totals[1] or 0),
            "total_revenue": round(float(totals[2] or 0.0), 2),
            "by_category": [
                {"category": r[0], "revenue": round(float(r[1] or 0), 2), "units": int(r[2] or 0)} for r in by_category
            ],
            "top_products": [
                {"sku": r[0], "name": r[1], "revenue": round(float(r[2] or 0), 2), "units": int(r[3] or 0)} for r in top_skus
            ],
        },
        {"agent": agent.client_id},
    )


@router.get("/agent/v1/admin/stats")
def agent_admin_stats(
    agent: Agent = Depends(require_scopes("admin:read")),
    db: Session = Depends(get_db),
):
    total_products = db.query(func.count(Product.id)).scalar() or 0
    total_units = db.query(func.sum(Inventory.quantity)).scalar() or 0
    low_stock = db.query(func.count(Inventory.id)).filter(Inventory.quantity <= Inventory.reorder_level).scalar() or 0
    total_sales_rows = db.query(func.count(Sale.id)).scalar() or 0
    active_agents = db.query(func.count(Agent.id)).filter(Agent.is_active == True).scalar() or 0  # noqa: E712
    return _envelope(
        {
            "total_products": int(total_products),
            "total_stock_units": int(total_units),
            "low_stock_skus": int(low_stock),
            "total_sales_records": int(total_sales_rows),
            "active_agents": int(active_agents),
        },
        {"agent": agent.client_id},
    )


@router.get("/agent/v1/openapi.json")
def agent_openapi_spec(request: Request):
    base = str(request.base_url).rstrip("/")
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "SmartStore Agentic Commerce & Inventory API",
            "version": "1.0.0",
            "description": "Scope-enforced JSON API for autonomous AI agents.",
        },
        "servers": [{"url": base}],
        "components": {
            "securitySchemes": {
                "AgentBearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
            }
        },
        "security": [{"AgentBearerAuth": []}],
        "paths": {
            "/api/agent/login": {"post": {"summary": "Exchange client_id + api_key for short-lived scoped JWT"}},
            "/agent/v1/catalog": {"get": {"summary": "List catalog products (scope: catalog:read)"}},
            "/agent/v1/catalog/{sku}": {"get": {"summary": "Get product by SKU (scope: catalog:read)"}},
            "/agent/v1/inventory": {"get": {"summary": "List inventory & low stock (scope: inventory:read)"}},
            "/agent/v1/inventory/{sku}": {
                "get": {"summary": "Get inventory by SKU (scope: inventory:read)"},
                "patch": {"summary": "Update inventory quantity or delta (scope: inventory:write)"},
            },
            "/agent/v1/sales/summary": {"get": {"summary": "Get sales summary (scope: sales:read)"}},
            "/agent/v1/admin/stats": {"get": {"summary": "Get system stats (scope: admin:read)"}},
        },
    }


@router.get("/.well-known/agent.json")
def well_known_agent(request: Request):
    base = str(request.base_url).rstrip("/")
    return {
        "schema_version": "1.0",
        "name": "SmartStore Agentic Inventory & Commerce Service",
        "brand": "SmartStore",
        "auth": {
            "type": "client_credentials_jwt",
            "token_endpoint": f"{base}/api/agent/login",
            "header": "Authorization: Bearer <access_token>",
            "scopes": ["catalog:read", "inventory:read", "inventory:write", "sales:read", "admin:read"],
        },
        "response_envelope": {"data": "payload", "meta": "pagination & context", "error": "null | {code, message}"},
        "endpoints": {
            "catalog": f"{base}/agent/v1/catalog",
            "catalog_item": f"{base}/agent/v1/catalog/{{sku}}",
            "inventory": f"{base}/agent/v1/inventory",
            "inventory_item": f"{base}/agent/v1/inventory/{{sku}}",
            "sales_summary": f"{base}/agent/v1/sales/summary",
            "admin_stats": f"{base}/agent/v1/admin/stats",
            "openapi": f"{base}/agent/v1/openapi.json",
        },
        "mcp": {
            "transport": "streamable-http",
            "path": "/mcp",
        },
    }


@router.get("/agent", response_class=HTMLResponse)
def agentic_site_page(request: Request, db: Session = Depends(get_db)):
    base = str(request.base_url).rstrip("/")
    sample_products = db.query(Product).limit(3).all()
    sample_json = {
        "data": [
            {"sku": p.sku, "name": p.name, "category": p.category, "price": p.price, "stock": p.inventory.quantity if p.inventory else 0}
            for p in sample_products
        ],
        "meta": {"page": 1, "limit": 3, "total": db.query(func.count(Product.id)).scalar() or 0},
        "error": None,
    }
    import json as _json
    pretty_sample = _json.dumps(sample_json, indent=2)
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>SmartStore — Agentic JSON Portal</title>
  <style>
    body {{ font-family: ui-sans-serif, system-ui, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 2rem; }}
    .wrap {{ max-width: 960px; margin: 0 auto; }}
    h1 {{ color: #38bdf8; margin-bottom: 0.25rem; }}
    .badge {{ display: inline-block; background: #1e293b; border: 1px solid #334155; padding: 0.25rem 0.6rem; border-radius: 6px; font-size: 0.8rem; color: #94a3b8; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 1.25rem; margin-top: 1.25rem; }}
    table {{ width: 100%; border-collapse: collapse; margin-top: 0.5rem; }}
    th, td {{ text-align: left; padding: 0.5rem; border-bottom: 1px solid #334155; font-size: 0.9rem; }}
    code, pre {{ background: #020617; padding: 0.2rem 0.45rem; border-radius: 6px; color: #7dd3fc; }}
    pre {{ padding: 1rem; overflow-x: auto; font-size: 0.85rem; }}
    a {{ color: #38bdf8; }}
  </style>
</head>
<body>
  <div class="wrap">
    <h1>SmartStore Agentic JSON Gateway</h1>
    <span class="badge">Machine-Readable Commerce & Inventory API v1</span>
    <span class="badge">Discovery: <a href="/.well-known/agent.json">/.well-known/agent.json</a></span>
    <span class="badge">OpenAPI: <a href="/agent/v1/openapi.json">/agent/v1/openapi.json</a></span>

    <div class="card">
      <h3>1. Authentication Flow</h3>
      <p>Exchange your Agent <code>client_id</code> and <code>api_key</code> for a short-lived scoped Bearer JWT:</p>
      <pre>curl -X POST {base}/api/agent/login -H "Content-Type: application/json" -d '{{"client_id":"agt_smartstore_demo","api_key":"ss_demo_agent_key_2026"}}'</pre>
    </div>

    <div class="card">
      <h3>2. Agentic JSON Endpoints</h3>
      <table>
        <tr><th>Method</th><th>Endpoint</th><th>Required Scope</th><th>Description</th></tr>
        <tr><td>GET</td><td><code>/agent/v1/catalog</code></td><td><code>catalog:read</code></td><td>Paginated, filterable product catalog</td></tr>
        <tr><td>GET</td><td><code>/agent/v1/catalog/{{sku}}</code></td><td><code>catalog:read</code></td><td>Single SKU details & variants</td></tr>
        <tr><td>GET</td><td><code>/agent/v1/inventory</code></td><td><code>inventory:read</code></td><td>Stock levels & low-stock filtering</td></tr>
        <tr><td>PATCH</td><td><code>/agent/v1/inventory/{{sku}}</code></td><td><code>inventory:write</code></td><td>Update stock quantity or delta</td></tr>
        <tr><td>GET</td><td><code>/agent/v1/sales/summary</code></td><td><code>sales:read</code></td><td>Revenue, category & top SKU breakdown</td></tr>
        <tr><td>GET</td><td><code>/agent/v1/admin/stats</code></td><td><code>admin:read</code></td><td>Store-wide KPI counters</td></tr>
      </table>
    </div>

    <div class="card">
      <h3>3. Live Catalog Sample Envelope</h3>
      <pre>{pretty_sample}</pre>
    </div>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html)
