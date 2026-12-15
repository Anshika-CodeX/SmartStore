# Reusable Brand Onboarding & Agentic Setup Prompt

Use this parameterized prompt template (or run `python scripts/setup_brand.py`) to onboard any D2C brand into the admin, storefront export, agentic JSON, and MCP stack.

## Parameters
- `{BRAND_URL}`: Public brand storefront URL (e.g. `https://smartstore.com`)
- `{DB_UPLOAD_FILE}`: Path to an inventory `.xlsx` or `.csv` file (e.g. `sample-data/inventory.xlsx`)

## Prompt Template
```text
You are onboarding a D2C brand at {BRAND_URL} using inventory file {DB_UPLOAD_FILE}.
Execute these 4 steps in order:
1. Catalog Ingestion:
   - If {DB_UPLOAD_FILE} is provided and exists, parse SKU, name, category, brand, price, MRP, stock, and image_url.
   - Otherwise fetch {BRAND_URL}/products.json (limit=60) and normalize into the product schema; if blocked, generate a realistic 60-item catalog for the brand.
2. Base Storefront Sync:
   - If SHOPIFY_STORE and SHOPIFY_ADMIN_TOKEN are configured in the environment, push products via the Shopify Admin REST API (/admin/api/2024-10/products.json).
   - Otherwise, export a Shopify-compatible product import file at shopify_products_import.csv.
3. Database Seed:
   - Initialize the SQLite/PostgreSQL schema and seed roles, RBAC demo users, scoped demo agents, catalog products, inventory, and 90-day historical sales.
4. Agentic Layer & MCP Config:
   - Expose /agent/v1/*, /.well-known/agent.json, and /agent docs page.
   - Write agentic_manifest.json and verify mcp-server/mcp.json points to the running backend and MCP endpoints.
```

## Runnable Automation Script
```bash
python scripts/setup_brand.py --brand-url https://smartstore.com --db-upload-file sample-data/inventory.xlsx
```
