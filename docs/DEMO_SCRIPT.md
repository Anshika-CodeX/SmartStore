# 5-Minute Video Demo Walkthrough Script

## 0:00 – 0:45 | Login & Overview Dashboard
1. Open the Admin UI (`http://localhost:5173`).
2. Click the **Admin** quick-fill button (`admin@demo.com` / `Admin@123`) and sign in.
3. Tour the **Dashboard**: highlight 30d revenue, order count, low-stock count, active agents, category revenue bar chart, and daily trend line.

## 0:45 – 1:45 | Inventory Excel Upload & Export (Phase 1)
1. Navigate to **Inventory**.
2. Point out the amber/red **Low Stock** rows.
3. Click **Upload Excel/CSV** and select `sample-data/inventory.xlsx` -> show the validation & upsert summary banner (`inserted`, `updated`, `errors`).
4. Click **Export .xlsx** to download the live inventory sheet.

## 1:45 – 3:00 | Natural Language Prompt Console (Phase 2)
1. Open **Prompt Console**.
2. Run `"add product SmartStore Silk Tie sku BB-TIE-777 price 1499 stock 45"` -> show interpreted JSON action + created product confirmation.
3. Run `"show sales by category for last 30 days"` -> show whitelisted `ChartSpec` JSON and Recharts bar chart; click **Save Dashboard**.
4. Run `"delete product BB-TIE-777"` -> demonstrate the **Confirm Delete** safety prompt, click Confirm, and verify deletion.

## 3:00 – 4:15 | Agentic JSON Serving & MCP Tool Calls (Phase 3 & 4)
1. Open **Agents & Keys** -> create a new Agent with `catalog:read` + `inventory:read`, show the one-time API key banner.
2. Open `/agent` (`http://localhost:8000/agent`) and `/.well-known/agent.json` to show the machine-readable portal.
3. In terminal, exchange the demo agent key at `POST /api/agent/login` and call `GET /agent/v1/catalog` and `PATCH /agent/v1/inventory/BB-SB-001`.
4. Run `python mcp-server/test_client.py` to execute `low_stock_report` over MCP streamable-http.

## 4:15 – 5:00 | RBAC & Scope Denial Demo + Audit Log
1. Sign out and log in as **Analyst** (`analyst@demo.com` / `Analyst@123`).
2. In **Prompt Console**, run `"update stock of BB-SB-001 to 99"` -> show backend `403 Forbidden` enforcement.
3. Show `test_client.py` calling `update_inventory` with the read-only agent (`agt_smartstore_ro`) -> `403 Forbidden`.
4. Open **Audit Log** to show all human, prompt, and agent events (including `denied` entries) logged.
