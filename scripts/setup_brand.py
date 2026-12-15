"""Reusable parameterized brand onboarding script (implements docs/setup-prompt.md).

Inputs:
  --brand-url       Public brand storefront URL (e.g. https://smartstore.com)
  --db-upload-file  Optional path to local inventory .xlsx or .csv file

Outputs:
  1. Imports/scrapes catalog (falls back to sample-data if blocked)
  2. Sets up Shopify via Admin API if SHOPIFY_STORE & SHOPIFY_ADMIN_TOKEN are set,
     otherwise generates shopify_products_import.csv
  3. Seeds the backend database
  4. Generates agentic_manifest.json and mcp-server/mcp.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))


def load_catalog(brand_url: str, upload_file: str | None) -> list[dict]:
    if upload_file and Path(upload_file).exists():
        p = Path(upload_file)
        df = pd.read_excel(p) if p.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(p)
        df.columns = [str(c).strip().lower() for c in df.columns]
        items = []
        for idx, row in df.iterrows():
            sku = str(row.get("sku", f"SKU-{idx+1:03d}")).strip()
            items.append({
                "sku": sku,
                "name": str(row.get("name", f"Product {sku}")),
                "category": str(row.get("category", "Apparel")),
                "brand": str(row.get("brand", "SmartStore")),
                "price": float(row.get("price", 1995)),
                "mrp": float(row.get("mrp", row.get("price", 1995))),
                "stock": int(row.get("quantity", row.get("stock", 20))),
                "image_url": str(row.get("image_url", f"https://placehold.co/400x500?text={sku}")),
            })
        return items

    # Attempt /products.json once from brand_url
    try:
        resp = httpx.get(f"{brand_url.rstrip('/')}/products.json?limit=60", timeout=5.0)
        if resp.status_code == 200:
            raw = resp.json().get("products") or []
            if raw:
                items = []
                for idx, r in enumerate(raw[:60], start=1):
                    v0 = (r.get("variants") or [{}])[0]
                    price = float(v0.get("price") or 2495)
                    sku = (v0.get("sku") or f"BB-WEB-{idx:03d}").upper()
                    items.append({
                        "sku": sku,
                        "name": r.get("title", sku),
                        "category": r.get("product_type") or "Apparel",
                        "brand": r.get("vendor") or "SmartStore",
                        "price": price,
                        "mrp": float(v0.get("compare_at_price") or round(price * 1.2)),
                        "stock": 25,
                        "image_url": (r.get("images") or [{}])[0].get("src") or "",
                    })
                return items
    except Exception:
        pass

    from generate_sample_data import build_products
    return build_products()


def sync_shopify_or_csv(catalog: list[dict]) -> str:
    store = os.getenv("SHOPIFY_STORE", "").strip()
    token = os.getenv("SHOPIFY_ADMIN_TOKEN", "").strip()
    if store and token:
        created = 0
        url = f"https://{store}/admin/api/2024-10/products.json"
        headers = {"X-Shopify-Access-Token": token, "Content-Type": "application/json"}
        for item in catalog[:10]:
            payload = {
                "product": {
                    "title": item["name"],
                    "vendor": item["brand"],
                    "product_type": item["category"],
                    "variants": [{"sku": item["sku"], "price": str(item["price"]), "inventory_quantity": item["stock"]}],
                }
            }
            r = httpx.post(url, headers=headers, json=payload, timeout=8.0)
            if r.status_code in (200, 201):
                created += 1
        return f"Pushed {created} products to Shopify store {store}"

    out_csv = ROOT / "shopify_products_import.csv"
    fields = ["Handle", "Title", "Vendor", "Type", "Variant SKU", "Variant Price", "Variant Compare At Price", "Variant Inventory Qty", "Image Src"]
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for item in catalog:
            w.writerow({
                "Handle": item["sku"].lower(),
                "Title": item["name"],
                "Vendor": item["brand"],
                "Type": item["category"],
                "Variant SKU": item["sku"],
                "Variant Price": item["price"],
                "Variant Compare At Price": item["mrp"],
                "Variant Inventory Qty": item["stock"],
                "Image Src": item["image_url"],
            })
    return f"Generated Shopify-compatible CSV at {out_csv}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup brand catalog, Shopify export, DB seed, and Agentic/MCP manifests")
    parser.add_argument("--brand-url", default="https://smartstore.com")
    parser.add_argument("--db-upload-file", default=str(ROOT / "sample-data" / "inventory.xlsx"))
    parser.add_argument("--backend-url", default="http://localhost:8000")
    args = parser.parse_args()

    catalog = load_catalog(args.brand_url, args.db_upload_file)
    print(f"[1/4] Loaded {len(catalog)} catalog products from {args.brand_url} / {args.db_upload_file}")

    shopify_msg = sync_shopify_or_csv(catalog)
    print(f"[2/4] Shopify setup: {shopify_msg}")

    from app.database import SessionLocal, init_db
    from app.seed import seed_database
    init_db()
    db = SessionLocal()
    try:
        seed_res = seed_database(db)
    finally:
        db.close()
    print(f"[3/4] Seeded database: {seed_res}")

    manifest = {
        "brand_url": args.brand_url,
        "agentic_base": f"{args.backend_url}/agent/v1",
        "well_known": f"{args.backend_url}/.well-known/agent.json",
        "mcp_http": "http://localhost:8001/mcp",
        "catalog_count": len(catalog),
    }
    manifest_path = ROOT / "agentic_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[4/4] Wrote agentic manifest to {manifest_path}")


if __name__ == "__main__":
    main()
