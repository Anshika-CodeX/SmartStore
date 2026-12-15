"""Small MCP test client demonstrating authenticated streamable-http tool calls & scope denial."""
from __future__ import annotations

import asyncio
import os

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

BACKEND_URL = os.getenv("BACKEND_BASE_URL", "http://localhost:8000").rstrip("/")
MCP_URL = os.getenv("MCP_URL", "http://localhost:8001/mcp")


async def main() -> None:
    async with httpx.AsyncClient() as http:
        # Use the read-only token for both the authorized read and denied write.
        r_ro = await http.post(
            f"{BACKEND_URL}/api/agent/login",
            json={"client_id": "agt_smartstore_ro", "api_key": "ss_ro_agent_key_2026"},
        )
        r_ro.raise_for_status()
        ro_token = r_ro.json()["access_token"]

    print("Testing MCP streamable-http with read-only agent token...")
    async with streamablehttp_client(
        MCP_URL,
        headers={"Authorization": f"Bearer {ro_token}"},
        sse_read_timeout=10,
    ) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("Discovered tools:", [t.name for t in tools.tools])
            res = await session.call_tool("low_stock_report", {"below": 12})
            print("low_stock_report result:", res.content[0].text[:220], "...")
            res = await session.call_tool("update_inventory", {"sku": "BB-SB-001", "quantity": 99})
            print("update_inventory with read-only token isError=", res.isError, "msg=", res.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
