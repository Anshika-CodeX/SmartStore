"""Business logic: Excel/CSV import/export & whitelisted parameterized analytics queries."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

import pandas as pd
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from .models import Inventory, Product, Sale
from .schemas import ChartSpec


def _read_tabular_bytes(content: bytes, filename: str) -> pd.DataFrame:
    lower = filename.lower()
    buf = BytesIO(content)
    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        return pd.read_excel(buf)
    if lower.endswith(".csv"):
        return pd.read_csv(buf)
    raise ValueError("Unsupported file format. Please upload .xlsx or .csv")


def import_inventory_file(db: Session, content: bytes, filename: str) -> dict[str, Any]:
    df = _read_tabular_bytes(content, filename)
    df.columns = [str(c).strip().lower() for c in df.columns]

    if "sku" not in df.columns or ("quantity" not in df.columns and "stock" not in df.columns):
        raise ValueError("File must include 'sku' and 'quantity' (or 'stock') columns")

    qty_col = "quantity" if "quantity" in df.columns else "stock"
    inserted = 0
    updated = 0
    errors: list[dict[str, Any]] = []

    for idx, row in df.iterrows():
        row_num = int(idx) + 2
        sku = str(row.get("sku", "")).strip()
        if not sku or sku.lower() == "nan":
            errors.append({"row": row_num, "sku": "", "error": "Missing SKU"})
            continue

        try:
            qty = int(float(row.get(qty_col)))
            if qty < 0:
                raise ValueError("Quantity cannot be negative")
        except Exception as exc:
            errors.append({"row": row_num, "sku": sku, "error": f"Invalid quantity: {exc}"})
            continue

        reorder = 15
        if "reorder_level" in df.columns and pd.notna(row.get("reorder_level")):
            try:
                reorder = max(0, int(float(row.get("reorder_level"))))
            except Exception:
                errors.append({"row": row_num, "sku": sku, "error": "Invalid reorder_level"})
                continue

        warehouse = str(row.get("warehouse", "Gurugram-DC-01")).strip() if "warehouse" in df.columns and pd.notna(row.get("warehouse")) else "Gurugram-DC-01"
        product = db.query(Product).filter(Product.sku == sku).first()

        if not product:
            # Allow upserting new product if name & price are present
            name = str(row.get("name", "")).strip() if "name" in df.columns and pd.notna(row.get("name")) else ""
            if not name:
                errors.append({"row": row_num, "sku": sku, "error": "Unknown SKU and missing 'name' column to create product"})
                continue
            try:
                price = float(row.get("price", 1995)) if pd.notna(row.get("price")) else 1995.0
                mrp = float(row.get("mrp", price)) if "mrp" in df.columns and pd.notna(row.get("mrp")) else price
            except Exception:
                errors.append({"row": row_num, "sku": sku, "error": "Invalid price/mrp"})
                continue
            category = str(row.get("category", "Apparel")).strip() if "category" in df.columns and pd.notna(row.get("category")) else "Apparel"
            brand = str(row.get("brand", "SmartStore")).strip() if "brand" in df.columns and pd.notna(row.get("brand")) else "SmartStore"
            image_url = str(row.get("image_url", f"https://placehold.co/400x500?text={sku}")).strip() if "image_url" in df.columns and pd.notna(row.get("image_url")) else f"https://placehold.co/400x500?text={sku}"

            product = Product(
                sku=sku,
                name=name,
                category=category,
                brand=brand,
                price=price,
                mrp=max(mrp, price),
                image_url=image_url,
            )
            db.add(product)
            db.flush()
            db.add(Inventory(
                product_id=product.id,
                sku=sku,
                quantity=qty,
                reorder_level=reorder,
                warehouse=warehouse,
            ))
            inserted += 1
        else:
            if "price" in df.columns and pd.notna(row.get("price")):
                try:
                    product.price = float(row.get("price"))
                except Exception:
                    pass
            if "name" in df.columns and pd.notna(row.get("name")):
                product.name = str(row.get("name")).strip()
            inv = db.query(Inventory).filter(Inventory.product_id == product.id).first()
            if inv:
                inv.quantity = qty
                inv.reorder_level = reorder
                inv.warehouse = warehouse
            else:
                db.add(Inventory(
                    product_id=product.id,
                    sku=sku,
                    quantity=qty,
                    reorder_level=reorder,
                    warehouse=warehouse,
                ))
            updated += 1

    db.commit()
    return {
        "total_rows": len(df),
        "inserted": inserted,
        "updated": updated,
        "error_count": len(errors),
        "errors": errors[:50],
    }


def import_sales_file(db: Session, content: bytes, filename: str) -> dict[str, Any]:
    df = _read_tabular_bytes(content, filename)
    df.columns = [str(c).strip().lower() for c in df.columns]
    required = {"order_id", "sku", "quantity"}
    if not required.issubset(set(df.columns)):
        raise ValueError("Sales file must include 'order_id', 'sku', and 'quantity' columns")

    sku_map = {p.sku: p for p in db.query(Product).all()}
    inserted = 0
    errors: list[dict[str, Any]] = []

    for idx, row in df.iterrows():
        row_num = int(idx) + 2
        sku = str(row.get("sku", "")).strip()
        order_id = str(row.get("order_id", "")).strip()
        prod = sku_map.get(sku)
        if not prod:
            errors.append({"row": row_num, "sku": sku, "error": f"Unknown product SKU '{sku}'"})
            continue
        try:
            qty = int(float(row.get("quantity")))
            if qty <= 0:
                raise ValueError("Quantity must be > 0")
            unit_price = float(row.get("unit_price")) if "unit_price" in df.columns and pd.notna(row.get("unit_price")) else prod.price
            total = float(row.get("total_amount")) if "total_amount" in df.columns and pd.notna(row.get("total_amount")) else round(qty * unit_price, 2)
        except Exception as exc:
            errors.append({"row": row_num, "sku": sku, "error": f"Invalid numeric field: {exc}"})
            continue

        sold_at = datetime.now(timezone.utc)
        if "sold_at" in df.columns and pd.notna(row.get("sold_at")):
            try:
                sold_at = pd.to_datetime(row.get("sold_at"), utc=True).to_pydatetime()
            except Exception:
                errors.append({"row": row_num, "sku": sku, "error": "Invalid sold_at timestamp"})
                continue

        channel = str(row.get("channel", "D2C-Web")).strip() if "channel" in df.columns and pd.notna(row.get("channel")) else "D2C-Web"
        region = str(row.get("region", "Delhi NCR")).strip() if "region" in df.columns and pd.notna(row.get("region")) else "Delhi NCR"

        db.add(Sale(
            order_id=order_id or f"ORD-IMP-{row_num}",
            product_id=prod.id,
            sku=sku,
            quantity=qty,
            unit_price=unit_price,
            total_amount=total,
            channel=channel,
            region=region,
            sold_at=sold_at,
        ))
        inserted += 1

    db.commit()
    return {
        "total_rows": len(df),
        "inserted": inserted,
        "error_count": len(errors),
        "errors": errors[:50],
    }


def export_inventory_bytes(db: Session, fmt: str = "xlsx") -> tuple[bytes, str, str]:
    rows = (
        db.query(Product, Inventory)
        .join(Inventory, Inventory.product_id == Product.id)
        .order_by(Product.sku.asc())
        .all()
    )
    records = [
        {
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "brand": p.brand,
            "price": p.price,
            "mrp": p.mrp,
            "quantity": inv.quantity,
            "reorder_level": inv.reorder_level,
            "low_stock": inv.quantity <= inv.reorder_level,
            "warehouse": inv.warehouse,
        }
        for p, inv in rows
    ]
    df = pd.DataFrame(records)
    buf = BytesIO()
    if fmt == "csv":
        df.to_csv(buf, index=False)
        return buf.getvalue(), "text/csv", "inventory_export.csv"
    df.to_excel(buf, index=False, engine="openpyxl")
    return (
        buf.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "inventory_export.xlsx",
    )


def export_sales_bytes(db: Session, fmt: str = "csv", days: int | None = None) -> tuple[bytes, str, str]:
    q = db.query(Sale, Product).join(Product, Sale.product_id == Product.id)
    if days is not None and days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        q = q.filter(Sale.sold_at >= cutoff)
    rows = q.order_by(Sale.sold_at.desc()).all()
    records = [
        {
            "order_id": s.order_id,
            "sku": s.sku,
            "product_name": p.name,
            "category": p.category,
            "quantity": s.quantity,
            "unit_price": s.unit_price,
            "total_amount": s.total_amount,
            "channel": s.channel,
            "region": s.region,
            "sold_at": s.sold_at.isoformat() if s.sold_at else "",
        }
        for s, p in rows
    ]
    df = pd.DataFrame(records)
    buf = BytesIO()
    if fmt == "xlsx":
        df.to_excel(buf, index=False, engine="openpyxl")
        return (
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "sales_export.xlsx",
        )
    df.to_csv(buf, index=False)
    return buf.getvalue(), "text/csv", "sales_export.csv"


def run_whitelisted_dashboard_query(db: Session, spec: ChartSpec) -> list[dict[str, Any]]:
    """Execute ONLY whitelisted parameterized ORM queries — never raw LLM-generated SQL."""
    params = spec.sql_safe_params or {}
    query_name = str(params.get("query_name", "sales_by_category"))
    days = int(params.get("days", 30) or 30)
    limit = min(max(int(params.get("limit", 10) or 10), 1), 50)
    threshold = int(params.get("threshold", 15) or 15)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    if query_name == "sales_by_category":
        rows = (
            db.query(Product.category, func.sum(Sale.total_amount).label("revenue"), func.sum(Sale.quantity).label("units"))
            .join(Sale, Sale.product_id == Product.id)
            .filter(Sale.sold_at >= cutoff)
            .group_by(Product.category)
            .order_by(desc("revenue"))
            .all()
        )
        return [{"category": r[0], "revenue": round(float(r[1] or 0), 2), "units": int(r[2] or 0)} for r in rows]

    if query_name == "top_products_by_revenue":
        rows = (
            db.query(Product.name, Product.sku, func.sum(Sale.total_amount).label("revenue"), func.sum(Sale.quantity).label("units"))
            .join(Sale, Sale.product_id == Product.id)
            .filter(Sale.sold_at >= cutoff)
            .group_by(Product.id, Product.name, Product.sku)
            .order_by(desc("revenue"))
            .limit(limit)
            .all()
        )
        return [{"product": r[0][:28], "sku": r[1], "revenue": round(float(r[2] or 0), 2), "units": int(r[3] or 0)} for r in rows]

    if query_name == "sales_trend_daily":
        rows = (
            db.query(func.date(Sale.sold_at).label("day"), func.sum(Sale.total_amount).label("revenue"), func.sum(Sale.quantity).label("units"))
            .filter(Sale.sold_at >= cutoff)
            .group_by(func.date(Sale.sold_at))
            .order_by(func.date(Sale.sold_at).asc())
            .all()
        )
        return [{"date": str(r[0]), "revenue": round(float(r[1] or 0), 2), "units": int(r[2] or 0)} for r in rows]

    if query_name == "sales_by_channel":
        rows = (
            db.query(Sale.channel, func.sum(Sale.total_amount).label("revenue"), func.count(Sale.id).label("orders"))
            .filter(Sale.sold_at >= cutoff)
            .group_by(Sale.channel)
            .order_by(desc("revenue"))
            .all()
        )
        return [{"channel": r[0], "revenue": round(float(r[1] or 0), 2), "orders": int(r[2] or 0)} for r in rows]

    if query_name == "sales_by_region":
        rows = (
            db.query(Sale.region, func.sum(Sale.total_amount).label("revenue"))
            .filter(Sale.sold_at >= cutoff)
            .group_by(Sale.region)
            .order_by(desc("revenue"))
            .all()
        )
        return [{"region": r[0], "revenue": round(float(r[1] or 0), 2)} for r in rows]

    if query_name == "low_stock":
        rows = (
            db.query(Product.sku, Product.name, Product.category, Inventory.quantity, Inventory.reorder_level)
            .join(Inventory, Inventory.product_id == Product.id)
            .filter(Inventory.quantity <= threshold)
            .order_by(Inventory.quantity.asc())
            .limit(limit)
            .all()
        )
        return [
            {"sku": r[0], "name": r[1][:28], "category": r[2], "stock": int(r[3]), "reorder_level": int(r[4])}
            for r in rows
        ]

    if query_name == "inventory_by_category":
        rows = (
            db.query(Product.category, func.sum(Inventory.quantity).label("stock"))
            .join(Inventory, Inventory.product_id == Product.id)
            .group_by(Product.category)
            .order_by(desc("stock"))
            .all()
        )
        return [{"category": r[0], "stock": int(r[1] or 0)} for r in rows]

    # Default fallback
    return run_whitelisted_dashboard_query(
        db,
        ChartSpec(
            title=spec.title,
            chart_type="bar",
            x="category",
            y="revenue",
            sql_safe_params={"query_name": "sales_by_category", "days": days},
        ),
    )
