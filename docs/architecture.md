# Architecture — SmartStore Agentic E-Commerce Admin & Inventory System

## Overview
This monorepo implements an **admin-only** D2C e-commerce operations platform with four cooperating planes:
1. **Human Admin UI (`frontend/`)** — React + TypeScript + Tailwind + Recharts console for Admins, Inventory Managers, and Analysts.
2. **Backend API & Prompt Layer (`backend/`)** — FastAPI + SQLAlchemy (SQLite default / PostgreSQL via `DATABASE_URL`) with RBAC, Excel/CSV ingestion, Gemini function-calling + rule-based fallback (`llm.py`), and whitelisted parameterized analytics.
3. **Agentic JSON Layer (`/agent/v1/*`, `/.well-known/agent.json`, `/agent`)** — Scope-restricted, rate-limited JSON envelope endpoints for autonomous AI agents.
4. **MCP Server (`mcp-server/`)** — FastMCP server exposing tools and catalog resources over `streamable-http` and `stdio`, enforcing Bearer agent JWTs and tool-level scopes.

## System Diagram

```mermaid
flowchart LR
    subgraph Clients
        UI["Admin Web UI (React + Recharts)"]
        LLMClient["External AI Agent / Claude / Cursor"]
    end

    subgraph Backend["FastAPI Backend (:8000)"]
        Auth["Human JWT + RBAC Dependency"]
        CRUD["Catalog, Inventory & Sales APIs + Excel/CSV"]
        Prompt["POST /api/prompt -> llm.py (Gemini + Fallback)"]
        SafeQ["Whitelisted Parameterized Queries"]
        AgentAuth["POST /api/agent/login + Scope + Rate Limit"]
        AgentAPI["/agent/v1/* + /.well-known/agent.json + /agent"]
    end

    subgraph MCP["MCP Server (:8001)"]
        MCPMid["Bearer Agent JWT Middleware"]
        MCPTools["Tools: list_products, update_inventory, sales_summary, create_product"]
    end

    DB[("SQLite / PostgreSQL\nusers, roles, products, variants,\ninventory, sales, agents, audit_log")]

    UI -->|Human Bearer JWT| Auth
    Auth --> CRUD
    Auth --> Prompt
    Prompt -->|ChartSpec JSON| SafeQ
    CRUD --> DB
    SafeQ --> DB
    LLMClient -->|Client ID + API Key| AgentAuth
    AgentAuth -->|Short-lived Scoped JWT| AgentAPI
    AgentAPI --> DB
    LLMClient -->|MCP Streamable HTTP / stdio| MCPMid
    MCPMid --> MCPTools
    MCPTools -->|Bearer Agent JWT| AgentAPI
```

## Key Design Decisions
- **Safe Prompt-to-Dashboard**: `llm.py` never generates SQL. It emits a structured `ChartSpec` referencing a whitelisted `query_name` (`sales_by_category`, `top_products_by_revenue`, `low_stock`, etc.) executed via SQLAlchemy parameterized queries.
- **Deterministic Offline Fallback**: When `GEMINI_API_KEY` is unset or unreachable, `llm.py` uses a regex/keyword parser so all CRUD, export, upload, and dashboard prompts continue to function.
- **Unified Audit Trail**: Every human login, prompt action, Excel upload/download, agent token exchange, and RBAC/scope denial is recorded in `audit_log`.
