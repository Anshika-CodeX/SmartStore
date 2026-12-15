"""Seed roles, demo users, demo agents, SmartStore products, inventory, and 90-day sales."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from .auth import hash_secret, log_audit
from .database import SessionLocal, init_db
from .models import Agent, Inventory, Product, Role, Sale, User, Variant

ROOT = Path(__file__).resolve().parent.parent.parent
SAMPLE_DIR = ROOT / "sample-data"


def ensure_sample_files() -> None:
    if (SAMPLE_DIR / "products_seed.json").exists() and (SAMPLE_DIR / "sales_seed.csv").exists():
        return
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from generate_sample_data import build_products, build_sales, write_outputs
    prods = build_products()
    sls = build_sales(prods, count=500)
    write_outputs(prods, sls)


def seed_database(db: Session, force: bool = False) -> dict:
    ensure_sample_files()

    # 1. Roles
    role_defs = {
        "Admin": "Full access including user/agent management, CRUD, uploads, dashboards",
        "Inventory Manager": "Products and inventory CRUD, upload/download, dashboards; no user or agent management",
        "Analyst": "Read-only access to catalog, inventory, sales, dashboards, and downloads",
    }
    roles: dict[str, Role] = {}
    for rname, rdesc in role_defs.items():
        role = db.query(Role).filter(Role.name == rname).first()
        if not role:
            role = Role(name=rname, description=rdesc)
            db.add(role)
            db.flush()
        roles[rname] = role

    # 2. Demo Users
    demo_users = [
        ("admin@demo.com", "Aarav Mehta (Admin)", "Admin@123", "Admin"),
        ("manager@demo.com", "Priya Sharma (Inventory Mgr)", "Manager@123", "Inventory Manager"),
        ("analyst@demo.com", "Rohan Verma (Analyst)", "Analyst@123", "Analyst"),
    ]
    for email, full_name, pwd, rname in demo_users:
        if not db.query(User).filter(User.email == email).first():
            db.add(User(
                email=email,
                full_name=full_name,
                password_hash=hash_secret(pwd),
                role_id=roles[rname].id,
                is_active=True,
            ))
    db.flush()

    admin_user = db.query(User).filter(User.email == "admin@demo.com").first()

    # 3. Demo Agents
    demo_agents = [
        (
            "SmartStore Ops Agent (Full)",
            "agt_smartstore_demo",
            "ss_demo_agent_key_2026",
            "catalog:read,catalog:write,inventory:read,inventory:write,sales:read,admin:read",
            120,
        ),
        (
            "SmartStore Catalog Reader (Read-Only)",
            "agt_smartstore_ro",
            "ss_ro_agent_key_2026",
            "catalog:read,inventory:read",
            60,
        ),
    ]
    for name, client_id, raw_key, scopes, rpm in demo_agents:
        if not db.query(Agent).filter(Agent.client_id == client_id).first():
            db.add(Agent(
                name=name,
                client_id=client_id,
                api_key_hash=hash_secret(raw_key),
                scopes=scopes,
                rate_limit_per_min=rpm,
                is_active=True,
                created_by=admin_user.id if admin_user else None,
            ))

    # 4. Products, Variants & Inventory
    existing_products = db.query(Product).count()
    products_loaded = 0
    if existing_products == 0 or force:
        products_data = json.loads((SAMPLE_DIR / "products_seed.json").read_text(encoding="utf-8"))
        for item in products_data:
            prod = db.query(Product).filter(Product.sku == item["sku"]).first()
            if not prod:
                prod = Product(
                    sku=item["sku"],
                    name=item["name"],
                    category=item["category"],
                    brand=item.get("brand", "SmartStore"),
                    description=item.get("description", ""),
                    price=float(item["price"]),
                    mrp=float(item.get("mrp", item["price"])),
                    image_url=item.get("image_url", ""),
                    is_active=True,
                )
                db.add(prod)
                db.flush()
                for v in item.get("variants", []):
                    db.add(Variant(
                        product_id=prod.id,
                        variant_sku=v["variant_sku"],
                        size=v["size"],
                        color=v["color"],
                        additional_price=float(v.get("additional_price", 0.0)),
                    ))
                db.add(Inventory(
                    product_id=prod.id,
                    sku=prod.sku,
                    quantity=int(item.get("stock", 20)),
                    reorder_level=int(item.get("reorder_level", 15)),
                    warehouse=item.get("warehouse", "Gurugram-DC-01"),
                ))
                products_loaded += 1
        db.flush()

    # 5. Sales (500 rows over last 90 days)
    sales_loaded = 0
    if db.query(Sale).count() == 0 or force:
        sku_to_prod = {p.sku: p for p in db.query(Product).all()}
        with (SAMPLE_DIR / "sales_seed.csv").open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                prod = sku_to_prod.get(row["sku"])
                if not prod:
                    continue
                sold_dt = datetime.strptime(row["sold_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                db.add(Sale(
                    order_id=row["order_id"],
                    product_id=prod.id,
                    sku=row["sku"],
                    quantity=int(row["quantity"]),
                    unit_price=float(row["unit_price"]),
                    total_amount=float(row["total_amount"]),
                    channel=row.get("channel", "D2C-Web"),
                    region=row.get("region", "Delhi NCR"),
                    sold_at=sold_dt,
                ))
                sales_loaded += 1

    db.commit()
    if products_loaded > 0 or sales_loaded > 0:
        log_audit(
            db,
            "system",
            "seed.py",
            "SEED_DATABASE",
            "database",
            "success",
            f"Seeded {products_loaded} products and {sales_loaded} sales rows",
        )
    return {"products_loaded": products_loaded, "sales_loaded": sales_loaded}


if __name__ == "__main__":
    init_db()
    db = SessionLocal()
    try:
        res = seed_database(db)
        print("Seed complete:", res)
    finally:
        db.close()
