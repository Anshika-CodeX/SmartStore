# SmartStore Agentic E-Commerce Admin & Inventory Management System

An **admin-only** D2C e-commerce operations platform for **SmartStore** featuring RBAC-enforced inventory & sales management, Excel/CSV ingestion & export, a Gemini-powered (with rule-based fallback) **Prompt Console**, a scope-restricted **Agentic JSON API** (`/agent/v1/*`, `/.well-known/agent.json`, `/agent`), and a **FastMCP Server** (`mcp-server/`).

## Live Links (Deployment Placeholders)
- **Admin App (Frontend):** `https://<your-frontend>.vercel.app` (local: `http://localhost:5173`)
- **Agentic JSON Base URL:** `https://<your-backend>.onrender.com/agent/v1` (portal: `http://localhost:8000/agent`)
- **MCP Server URL:** `https://<your-mcp>.onrender.com/mcp` (local: `http://localhost:8001/mcp`)

## Tech Stack
- **Backend (`backend/`):** Python 3.12, FastAPI, SQLAlchemy, SQLite (default) / PostgreSQL (`DATABASE_URL`), PyJWT, bcrypt, openpyxl, pandas, httpx
- **Frontend (`frontend/`):** React 18, Vite, TypeScript, Tailwind CSS, Recharts, Lucide React
- **MCP Server (`mcp-server/`):** Python MCP SDK (`FastMCP`), Starlette Bearer JWT Auth Middleware, `streamable-http` + `stdio`
- **LLM Prompt Layer (`backend/app/llm.py`):** Google Gemini API function-calling (`GEMINI_API_KEY`) with deterministic regex/keyword fallback

## Sensible Design Decisions
- **Admin-Only Scope:** No customer storefront is included; `/` is purely the administrative console and `/agent` is the machine-readable portal.
- **Offline-Resilient Seeding:** `scripts/generate_sample_data.py` attempts `smartstore.com/products.json` once and deterministically generates 60 realistic SmartStore SKUs (with variants) + 500 90-day sales rows when blocked/offline.
- **Zero Raw LLM SQL:** Prompt-generated dashboards emit a structured `ChartSpec` referencing whitelisted ORM queries (`services.py`).

## Demo Credentials (Seeded Automatically)
| Actor / Role | Email / Client ID | Password / API Key | Permissions |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@demo.com` | `Admin@123` | Full access (CRUD, uploads, dashboards, user/agent management) |
| **Inventory Manager** | `manager@demo.com` | `Manager@123` | Products/Inventory CRUD, uploads/downloads, dashboards |
| **Analyst** | `analyst@demo.com` | `Analyst@123` | Read-only + dashboards + Excel/CSV downloads (403 on writes) |
| **Demo Agent (Full)** | `agt_smartstore_demo` | `ss_demo_agent_key_2026` | `catalog:read, catalog:write, inventory:read, inventory:write, sales:read, admin:read` |
| **Demo Agent (Read-Only)** | `agt_smartstore_ro` | `ss_ro_agent_key_2026` | `catalog:read, inventory:read` |

## Local Setup (Step-by-Step)
1. **Environment & Sample Data**
   ```bash
   cp .env.example .env
   python -m venv .venv
   # Windows: .venv\Scripts\activate  |  Linux/Mac: source .venv/bin/activate
   pip install -r backend/requirements.txt -r mcp-server/requirements.txt
   python scripts/generate_sample_data.py
   ```
2. **Backend API (`:8000`)**
   ```bash
   uvicorn app.main:app --app-dir backend --reload --port 8000
   ```
3. **Frontend Admin UI (`:5173`)**
   ```bash
   cd frontend && npm install && npm run dev
   ```
4. **MCP Server (`:8001`)**
   ```bash
   python mcp-server/server.py --transport http
   ```

## Example Prompt Console Commands
- **CRUD:**
  - `add product SmartStore Silk Scarf sku BB-ACC-888 price 1499 stock 40`
  - `show products with stock below 10`
  - `update stock of BB-SB-001 to 80`
  - `delete product BB-ACC-888` *(requires confirm step)*
- **Uploads & Downloads:**
  - `download inventory as excel`
  - `export last 30 days sales csv`
  - `upload inventory` *(triggers file picker)*
- **Dashboards:**
  - `show sales by category for last 30 days`
  - `top 10 products by revenue`
  - `low stock dashboard`

## Sample `curl` Requests for Agent Endpoints
```bash
# 1. Exchange Agent API key for short-lived scoped JWT
TOKEN=$(curl -s -X POST http://localhost:8000/api/agent/login \
  -H "Content-Type: application/json" \
  -d '{"client_id":"agt_smartstore_demo","api_key":"ss_demo_agent_key_2026"}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# 2. Fetch paginated catalog
curl -s "http://localhost:8000/agent/v1/catalog?page=1&limit=5" \
  -H "Authorization: Bearer $TOKEN"

# 3. Update inventory stock via PATCH
curl -s -X PATCH "http://localhost:8000/agent/v1/inventory/BB-SB-001" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"quantity": 75}'

# 4. Inspect Agent Discovery Metadata
curl -s http://localhost:8000/.well-known/agent.json
```

## Documentation
- [Architecture & Mermaid Diagram](docs/architecture.md)
- [Auth & RBAC Matrix](docs/auth-rbac.md)
- [Reusable Brand Setup Prompt](docs/setup-prompt.md)
- [5-Minute Demo Walkthrough Script](docs/DEMO_SCRIPT.md)
- [Render + Vercel/Netlify Deployment Guide](DEPLOY.md)
