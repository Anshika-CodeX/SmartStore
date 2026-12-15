"""End-to-end smoke test script:
1. Starts backend (:8000) and MCP server (:8001) as subprocesses (if not already up)
2. Human admin login
3. Upload sample-data/inventory.xlsx
4. Prompt CRUD (add -> verify -> delete with confirm) + dashboard query
5. Agent login (full & read-only)
6. Agent JSON API call (/agent/v1/catalog, /agent/v1/inventory)
7. MCP streamable-http tool call (low_stock_report)
8. Forbidden RBAC (Analyst write -> 403) and Agent scope denial (RO agent PATCH -> 403, MCP update_inventory -> error)
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parent.parent
BACKEND_URL = "http://127.0.0.1:8000"
MCP_URL = "http://127.0.0.1:8001/mcp"


def wait_for_health(url: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Service did not become healthy at {url}")


async def run_mcp_checks(ro_agent_jwt: str) -> None:
    async with streamablehttp_client(
        MCP_URL,
        headers={"Authorization": f"Bearer {ro_agent_jwt}"},
        sse_read_timeout=10,
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            assert "low_stock_report" in names and "create_product" in names, f"Unexpected tools: {names}"
            res = await session.call_tool("low_stock_report", {"below": 15})
            assert not res.isError, f"MCP tool failed: {res.content}"
            print("[PASS] MCP tool call (low_stock_report) succeeded")
            res = await session.call_tool("update_inventory", {"sku": "BB-SB-001", "quantity": 50})
            assert res.isError or "403" in res.content[0].text, f"Expected 403 scope denial in MCP, got: {res}"
            print("[PASS] MCP scope denial (update_inventory with RO token) blocked")


def main() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / "backend")
    env["BACKEND_BASE_URL"] = BACKEND_URL
    env["JWT_SECRET"] = "change-me-to-a-long-random-secret-in-production"
    env["MCP_PORT"] = "8001"

    backend_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"), "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    mcp_proc = subprocess.Popen(
        [sys.executable, str(ROOT / "mcp-server" / "server.py"), "--transport", "http"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    try:
        wait_for_health(f"{BACKEND_URL}/health")
        wait_for_health("http://127.0.0.1:8001/health")
        print("[PASS] Backend and MCP server healthy")

        with httpx.Client(base_url=BACKEND_URL, timeout=15.0) as client:
            # 1. Admin login
            r = client.post("/api/auth/login", json={"email": "admin@demo.com", "password": "Admin@123"})
            assert r.status_code == 200, r.text
            admin_token = r.json()["access_token"]
            admin_hdr = {"Authorization": f"Bearer {admin_token}"}
            print("[PASS] Admin login")

            # 2. Upload sample inventory.xlsx
            xlsx_path = ROOT / "sample-data" / "inventory.xlsx"
            with xlsx_path.open("rb") as f:
                r = client.post("/api/inventory/upload", headers=admin_hdr, files={"file": ("inventory.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
            assert r.status_code == 200 and r.json()["error_count"] == 0, r.text
            print(f"[PASS] Uploaded sample-data/inventory.xlsx ({r.json()})")

            # 3. Prompt CRUD + Dashboard
            r = client.post("/api/prompt", headers=admin_hdr, json={"prompt": "add product Smoke Test Blazer sku BB-SMK-901 price 7999 stock 12"})
            assert r.status_code == 200 and r.json()["status"] == "executed", r.text
            r_dash = client.post("/api/prompt", headers=admin_hdr, json={"prompt": "show sales by category for last 30 days"})
            assert r_dash.status_code == 200 and r_dash.json()["chart_spec"]["chart_type"] == "bar", r_dash.text
            r_del1 = client.post("/api/prompt", headers=admin_hdr, json={"prompt": "delete product BB-SMK-901", "confirm": False})
            assert r_del1.status_code == 200 and r_del1.json()["status"] == "needs_confirm", r_del1.text
            r_del2 = client.post("/api/prompt", headers=admin_hdr, json={"prompt": "delete product BB-SMK-901", "confirm": True})
            assert r_del2.status_code == 200 and r_del2.json()["status"] == "executed", r_del2.text
            print("[PASS] Prompt CRUD (add, dashboard, delete with confirm)")

            # 4. Human RBAC 403 check (Analyst trying to write)
            r_an = client.post("/api/auth/login", json={"email": "analyst@demo.com", "password": "Analyst@123"})
            assert r_an.status_code == 200
            an_hdr = {"Authorization": f"Bearer {r_an.json()['access_token']}"}
            r_forb = client.post("/api/prompt", headers=an_hdr, json={"prompt": "update stock of BB-SB-001 to 99"})
            assert r_forb.status_code == 403, f"Expected 403 for Analyst write, got {r_forb.status_code}: {r_forb.text}"
            print("[PASS] Human RBAC denial (Analyst prompt write -> 403)")

            # 5. Agent login & Agentic JSON calls
            r_ag = client.post("/api/agent/login", json={"client_id": "agt_smartstore_demo", "api_key": "ss_demo_agent_key_2026"})
            assert r_ag.status_code == 200, r_ag.text
            full_agent_jwt = r_ag.json()["access_token"]

            r_cat = client.get("/agent/v1/catalog?page=1&limit=5", headers={"Authorization": f"Bearer {full_agent_jwt}"})
            assert r_cat.status_code == 200 and len(r_cat.json()["data"]) == 5, r_cat.text
            r_wk = client.get("/.well-known/agent.json")
            assert r_wk.status_code == 200 and "endpoints" in r_wk.json()
            print("[PASS] Agent login & /agent/v1/catalog + /.well-known/agent.json")

            # 6. Agent scope denial (RO agent PATCH -> 403)
            r_ro = client.post("/api/agent/login", json={"client_id": "agt_smartstore_ro", "api_key": "ss_ro_agent_key_2026"})
            assert r_ro.status_code == 200, r_ro.text
            ro_jwt = r_ro.json()["access_token"]
            r_ag_forb = client.patch("/agent/v1/inventory/BB-SB-001", headers={"Authorization": f"Bearer {ro_jwt}"}, json={"quantity": 10})
            assert r_ag_forb.status_code == 403, f"Expected 403 for RO agent PATCH, got {r_ag_forb.status_code}: {r_ag_forb.text}"
            print("[PASS] Agent scope denial (RO agent PATCH /agent/v1/inventory -> 403)")

        # 7. MCP tool calls
        asyncio.run(run_mcp_checks(ro_jwt))
        print("\nALL SMOKE TESTS PASSED!")
    finally:
        backend_proc.terminate()
        mcp_proc.terminate()
        backend_proc.wait(timeout=5)
        mcp_proc.wait(timeout=5)


if __name__ == "__main__":
    main()
