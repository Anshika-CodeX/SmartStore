# Deployment Guide (Render + Vercel / Netlify)

## 1. Backend & MCP Server on Render (Free Tier)
This repository includes `render.yaml` and `Dockerfile`.

### Steps
1. Push this repo to GitHub (`.env` and `*.db` are gitignored).
2. In the [Render Dashboard](https://dashboard.render.com), click **New + -> Blueprint** and connect your GitHub repository.
3. Render reads `render.yaml` and provisions two Python Web Services:
   - `smartstore-admin-backend` (FastAPI on `$PORT`, `/health` check)
   - `smartstore-mcp-server` (FastMCP streamable HTTP on `$PORT`, `/health` check)
4. Set environment variables in Render Dashboard:
   - `JWT_SECRET`: generate a strong 32+ char secret (shared between backend and MCP server!).
   - `DATABASE_URL`: SQLite (`sqlite:///./smartstore_admin.db`) for quick demo, or attach a free Render PostgreSQL `DATABASE_URL` for persistence.
   - `GEMINI_API_KEY`: optional (if omitted, `llm.py` automatically uses the deterministic rule-based fallback).
   - `CORS_ORIGINS`: set to your deployed Vercel/Netlify frontend URL (e.g., `https://smartstore-admin.vercel.app`).
   - On `smartstore-mcp-server`, set `BACKEND_BASE_URL` to your deployed backend URL (e.g., `https://smartstore-admin-backend.onrender.com`).

## 2. Frontend on Vercel (or Netlify)
### Vercel
1. Import the GitHub repo in Vercel and set **Root Directory** to `frontend`.
2. Build Command: `npm run build`, Output Directory: `dist`.
3. Add Environment Variable:
   - `VITE_API_BASE_URL=https://smartstore-admin-backend.onrender.com`
4. Deploy.

### Netlify
1. Set **Base directory** to `frontend`, **Build command** `npm run build`, **Publish directory** `frontend/dist`.
2. Add Environment Variable `VITE_API_BASE_URL` pointing to your Render backend URL.
