"""Generate realistic SmartStore D2C catalog (~60 products) & ~500 sales rows.

Attempts a quick public /products.json fetch once if reachable; falls back to
curated realistic SmartStore menswear catalog data so seed data is deterministic
and rich offline or behind Cloudflare.
"""
from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = ROOT / "sample-data"
SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

CATEGORIES = {
    "Suits & Blazers": [
        ("TechPro Navy Two-Piece Formal Suit", 12995, 15995),
        ("Regal Charcoal Slim-Fit Suit", 14995, 17995),
        ("Midnight Black Bandhgala Blazer", 9995, 11995),
        ("Oxford Grey Textured Single-Breasted Blazer", 8495, 9995),
        ("Royal Indigo Linen Summer Blazer", 7995, 9495),
        ("Classic Camel Herringbone Wool Blazer", 10995, 12995),
        ("Jet Black Tuxedo Velvet-Lapel Suit", 16995, 19995),
        ("Slate Blue Checked Three-Piece Suit", 15495, 18495),
        ("Olive Khaki Smart Casual Linen Blazer", 7495, 8995),
        ("Burgundy Wine Evening Party Blazer", 9495, 11495),
    ],
    "Formal Shirts": [
        ("Crisp White Egyptian Cotton Formal Shirt", 2495, 2995),
        ("Sky Blue Twill Wrinkle-Free Shirt", 2295, 2695),
        ("Powder Pink Oxford Slim-Fit Shirt", 2395, 2795),
        ("Navy Micro-Print Dobby Formal Shirt", 2595, 2995),
        ("Lavender Striped Executive Shirt", 2495, 2895),
        ("Charcoal Satin Stretch Evening Shirt", 2795, 3295),
        ("Ice Mint Linen-Blend Mandarin Shirt", 2695, 3195),
        ("Burgundy Solid Stretch Formal Shirt", 2395, 2795),
        ("Classic Ivory Herringbone Dress Shirt", 2895, 3495),
        ("Steel Blue Checked Poplin Formal Shirt", 2295, 2695),
        ("Black Super-Slim Stretch Party Shirt", 2595, 2995),
        ("Peach Micro-Dot Cotton Formal Shirt", 2195, 2595),
    ],
    "Trousers & Chinos": [
        ("TechPro Khaki 4-Way Stretch Chinos", 2795, 3295),
        ("Jet Black Slim-Fit Formal Trousers", 2995, 3595),
        ("Navy Textured Pleated Dress Trousers", 3195, 3795),
        ("Charcoal Grey Wool-Blend Formal Pants", 3495, 4195),
        ("Stone Beige Tapered Cotton Chinos", 2595, 2995),
        ("Olive Green Smart Casual Chinos", 2695, 3195),
        ("Espresso Brown Slim-Fit Trousers", 2895, 3495),
        ("Light Grey Melange Tech Trousers", 3095, 3695),
        ("Midnight Blue Ankle-Length Chinos", 2695, 3195),
        ("Sandstone Stretch Twill Travel Trousers", 3295, 3895),
    ],
    "Ethnic & Nehru Jackets": [
        ("Indigo Jacquard Festive Nehru Jacket", 4995, 5995),
        ("Ivory Raw Silk Embroidered Modi Jacket", 5995, 6995),
        ("Maroon Velvet Heritage Bandhgala Vest", 5495, 6495),
        ("Mustard Gold Textured Linen Nehru Jacket", 4495, 5495),
        ("Black Silk-Blend Asymmetric Kurta Jacket", 6495, 7995),
        ("Teal Blue Woven Paisley Nehru Jacket", 4795, 5795),
        ("Classic Beige Khadi Cotton Nehru Vest", 3995, 4795),
        ("Emerald Green Wedding Bandhgala Jacket", 6995, 8495),
    ],
    "Casuals & Polos": [
        ("Navy Pique Mercerized Cotton Polo", 1995, 2395),
        ("White Tipped Collar Slim Polo T-Shirt", 1895, 2295),
        ("Wine Red Knit Structured Polo", 2195, 2595),
        ("Olive Crew-Neck Supima Cotton Tee", 1495, 1795),
        ("Black Ribbed Half-Zip Polo Sweater", 2995, 3495),
        ("Sky Blue Chambray Casual Denim Shirt", 2795, 3295),
        ("Charcoal Indigo Slim Stretch Jeans", 3295, 3995),
        ("Mid-Wash Tapered Selvedge Denim", 3495, 4195),
        ("Heather Grey Cashmere-Feel Pullover", 3695, 4495),
        ("Navy Quilted Lightweight Bomber Jacket", 4995, 5995),
    ],
    "Accessories": [
        ("SmartStore Reversible Italian Leather Belt", 1795, 2195),
        ("Midnight Silk Micro-Dot Formal Tie", 1295, 1595),
        ("Burgundy Paisley Pure Silk Pocket Square", 795, 995),
        ("Cognac Tan Goodyear-Welted Oxford Shoes", 5995, 6995),
        ("Jet Black Patent Leather Derby Shoes", 5495, 6495),
        ("Brushed Silver Geometric Cufflinks Set", 1495, 1895),
        ("Classic Navy Jacquard Silk Tie & Square Box", 1995, 2495),
        ("Tan Leather Textured Cardholder Wallet", 1595, 1995),
        ("Charcoal Mercerized Cotton Dress Socks 3-Pack", 695, 895),
        ("Espresso Suede Penny Loafers", 4995, 5995),
    ],
}

SIZES_BY_CAT = {
    "Suits & Blazers": ["38", "40", "42", "44"],
    "Formal Shirts": ["39", "40", "42", "44"],
    "Trousers & Chinos": ["30", "32", "34", "36"],
    "Ethnic & Nehru Jackets": ["38", "40", "42", "44"],
    "Casuals & Polos": ["S", "M", "L", "XL"],
    "Accessories": ["OS"],
}

COLORS = ["Navy", "Black", "Charcoal", "White", "Khaki", "Burgundy", "Sky Blue", "Olive", "Ivory", "Brown"]
WAREHOUSES = ["Gurugram-DC-01", "Mumbai-DC-02", "Bengaluru-DC-03"]
CHANNELS = ["D2C-Web", "D2C-App", "Marketplace-Myntra", "EBO-Omnichannel"]
REGIONS = ["Delhi NCR", "Mumbai", "Bengaluru", "Hyderabad", "Pune", "Chandigarh", "Jaipur"]


def try_scrape_smartstore() -> list[dict] | None:
    """Single polite attempt against smartstore.com/products.json; returns None if unavailable."""
    try:
        import urllib.request
        req = urllib.request.Request(
            "https://smartstore.com/products.json?limit=60",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            items = payload.get("products") or []
            if len(items) >= 10:
                return items
    except Exception:
        return None
    return None


def build_products() -> list[dict]:
    random.seed(42)
    scraped = try_scrape_smartstore()
    products: list[dict] = []

    if scraped:
        for idx, raw in enumerate(scraped[:60], start=1):
            v0 = (raw.get("variants") or [{}])[0]
            price = float(v0.get("price") or 2495)
            mrp = float(v0.get("compare_at_price") or round(price * 1.2))
            sku = (v0.get("sku") or f"BB-LIVE-{idx:03d}").upper()[:40]
            cat = raw.get("product_type") or "Apparel"
            img = (raw.get("images") or [{}])[0].get("src") or f"https://placehold.co/400x500?text={sku}"
            stock = random.choice([4, 6, 8, 12, 24, 38, 55, 72, 95])
            products.append({
                "sku": sku,
                "name": raw.get("title", f"SmartStore Item {idx}")[:120],
                "category": cat,
                "brand": "SmartStore",
                "description": f"SmartStore D2C {cat} crafted for modern tailored fit.",
                "price": price,
                "mrp": max(mrp, price),
                "image_url": img,
                "stock": stock,
                "reorder_level": 15,
                "warehouse": random.choice(WAREHOUSES),
                "variants": [
                    {"variant_sku": f"{sku}-{sz}", "size": sz, "color": "Navy", "additional_price": 0.0}
                    for sz in ["M", "L"]
                ],
            })
        return products

    idx = 1
    cat_codes = {
        "Suits & Blazers": "SB",
        "Formal Shirts": "FS",
        "Trousers & Chinos": "TC",
        "Ethnic & Nehru Jackets": "EN",
        "Casuals & Polos": "CP",
        "Accessories": "AC",
    }
    for cat, items in CATEGORIES.items():
        code = cat_codes[cat]
        sizes = SIZES_BY_CAT[cat]
        for name, price, mrp in items:
            sku = f"BB-{code}-{idx:03d}"
            # Ensure a realistic mix of low-stock (<10) and healthy stock items
            if idx % 7 == 0:
                stock = random.randint(2, 9)
            else:
                stock = random.randint(16, 110)
            primary_color = next((c for c in COLORS if c.lower() in name.lower()), random.choice(COLORS[:5]))
            alt_color = "Black" if primary_color != "Black" else "Navy"
            variants = []
            for sz in sizes[:2]:
                variants.append({
                    "variant_sku": f"{sku}-{sz}-{primary_color[:3].upper()}",
                    "size": sz,
                    "color": primary_color,
                    "additional_price": 0.0,
                })
            if len(sizes) > 2:
                variants.append({
                    "variant_sku": f"{sku}-{sizes[2]}-{alt_color[:3].upper()}",
                    "size": sizes[2],
                    "color": alt_color,
                    "additional_price": 0.0,
                })
            products.append({
                "sku": sku,
                "name": name,
                "category": cat,
                "brand": "SmartStore",
                "description": f"SmartStore {name} — signature tailored D2C menswear in {primary_color}.",
                "price": float(price),
                "mrp": float(mrp),
                "image_url": f"https://placehold.co/400x500/1e293b/f8fafc?text={sku}",
                "stock": stock,
                "reorder_level": 15,
                "warehouse": random.choice(WAREHOUSES),
                "variants": variants,
            })
            idx += 1
    return products


def build_sales(products: list[dict], count: int = 500) -> list[dict]:
    random.seed(108)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    sales: list[dict] = []
    for i in range(1, count + 1):
        prod = random.choice(products)
        days_ago = random.randint(0, 89)
        hours_ago = random.randint(0, 23)
        sold_at = now - timedelta(days=days_ago, hours=hours_ago)
        qty = random.choices([1, 2, 3, 4], weights=[68, 20, 8, 4])[0]
        unit_price = prod["price"]
        sales.append({
            "order_id": f"ORD-BB-{90000 + i}",
            "sku": prod["sku"],
            "quantity": qty,
            "unit_price": unit_price,
            "total_amount": round(qty * unit_price, 2),
            "channel": random.choice(CHANNELS),
            "region": random.choice(REGIONS),
            "sold_at": sold_at.strftime("%Y-%m-%d %H:%M:%S"),
        })
    sales.sort(key=lambda r: r["sold_at"], reverse=True)
    return sales


def write_outputs(products: list[dict], sales: list[dict]) -> None:
    (SAMPLE_DIR / "products_seed.json").write_text(json.dumps(products, indent=2), encoding="utf-8")

    # inventory.xlsx ready for upload (includes full product + inventory columns)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inventory"
    headers = ["sku", "name", "category", "brand", "price", "mrp", "quantity", "reorder_level", "warehouse", "image_url"]
    ws.append(headers)
    for p in products:
        ws.append([
            p["sku"], p["name"], p["category"], p["brand"],
            p["price"], p["mrp"], p["stock"], p["reorder_level"], p["warehouse"], p["image_url"]
        ])
    wb.save(SAMPLE_DIR / "inventory.xlsx")

    # sales.csv (120 rows sample upload) and sales_seed.csv (all 500 rows)
    sales_headers = ["order_id", "sku", "quantity", "unit_price", "total_amount", "channel", "region", "sold_at"]
    for fname, subset in [("sales_seed.csv", sales), ("sales.csv", sales[:120])]:
        with (SAMPLE_DIR / fname).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=sales_headers)
            writer.writeheader()
            writer.writerows(subset)

    print(f"Generated {len(products)} products and {len(sales)} sales rows in {SAMPLE_DIR}")


if __name__ == "__main__":
    prods = build_products()
    sls = build_sales(prods, count=500)
    write_outputs(prods, sls)
