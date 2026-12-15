# Authentication & Role-Based Access Control (RBAC)

## 1. Human Auth & Roles
- Passwords are salted and hashed with `bcrypt`.
- `POST /api/auth/login` issues a HS256 JWT (`token_type: "human"`, 8-hour TTL).
- Backend enforces roles on every route via `require_roles(...)` FastAPI dependencies — never relying on UI hiding alone.

| Capability / Endpoint | Admin | Inventory Manager | Analyst |
| :--- | :---: | :---: | :---: |
| Dashboard Overview & Saved Charts | ✅ | ✅ | ✅ |
| Products Read / Search | ✅ | ✅ | ✅ |
| Products Create / Edit / Delete | ✅ | ✅ | ❌ (403) |
| Inventory Read & Excel/CSV Download | ✅ | ✅ | ✅ |
| Inventory Stock Edit & Excel/CSV Upload | ✅ | ✅ | ❌ (403) |
| Sales Read & Download | ✅ | ✅ | ✅ |
| Sales Upload | ✅ | ✅ | ❌ (403) |
| Prompt Console (Read & Dashboards) | ✅ | ✅ | ✅ |
| Prompt Console (Write / Delete / Upload) | ✅ | ✅ | ❌ (403) |
| Agent Key Management (`/api/agents`) | ✅ | ❌ (403) | ❌ (403) |
| User List (`/api/users`) | ✅ | ❌ (403) | ❌ (403) |
| Audit Log Read (`/api/audit`) | ✅ | ✅ | ✅ |

## 2. Agent Auth & Scopes
- Admins create Agents in the UI (`POST /api/agents`), receiving a `client_id` and one-time `api_key` (stored hashed with `bcrypt`).
- Agents exchange credentials at `POST /api/agent/login` for a short-lived JWT (`token_type: "agent"`, 60-minute TTL) containing granted `scopes`.
- Every `/agent/v1/*` request verifies:
  1. Valid non-expired agent JWT.
  2. Agent is still active in the database (instant revocation check).
  3. Sliding-window per-minute rate limit (`rate_limit_per_min`).
  4. Required scope via `require_scopes(...)`; missing scopes return `403 Forbidden` with a structured envelope `{data: null, meta: {...}, error: {code: "FORBIDDEN", message: ...}}`.
- The MCP server (`mcp-server/server.py`) runs a `BearerAgentAuthMiddleware` and re-checks required scopes on every tool invocation.
