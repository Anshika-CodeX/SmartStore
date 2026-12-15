import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import get_current_user, log_audit
from ..database import get_db
from ..llm import interpret_prompt
from ..models import Inventory, Product, Sale, User
from ..schemas import ChartSpec, PromptRequest, PromptResponse
from ..services import run_whitelisted_dashboard_query

router = APIRouter(prefix="/api", tags=["Prompt Console"])

WRITE_ACTIONS = {"create_product", "update_stock", "delete_product", "trigger_upload"}


@router.post("/prompt", response_model=PromptResponse)
async def run_prompt(
    payload: PromptRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role_name = user.role.name if user.role else "Analyst"
    interpreted, llm_mode = await interpret_prompt(payload.prompt)
    action = interpreted.get("action", "search_products")
    params = interpreted.get("params") or {}

    # Enforce RBAC on interpreted action
    if action in WRITE_ACTIONS and role_name not in ("Admin", "Inventory Manager"):
        log_audit(
            db,
            "human",
            user.email,
            f"PROMPT:{action}",
            json.dumps(params),
            "denied",
            f"Role '{role_name}' is not permitted to run '{action}'",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Forbidden: role '{role_name}' cannot execute '{action}' via prompt.",
        )

    # 1. Create Product
    if action == "create_product":
        sku = str(params.get("sku", "")).strip().upper()
        name = str(params.get("name", "")).strip()
        price = float(params.get("price", 1999))
        stock = int(params.get("stock", 25))
        category = str(params.get("category", "Apparel")).strip()
        if not sku or not name:
            raise HTTPException(status_code=400, detail="Product name and SKU are required")
        if db.query(Product).filter(Product.sku == sku).first():
            raise HTTPException(status_code=409, detail=f"SKU '{sku}' already exists")
        prod = Product(
            sku=sku,
            name=name,
            category=category,
            brand="SmartStore",
            price=price,
            mrp=round(price * 1.2, 2),
            image_url=f"https://placehold.co/400x500/1e293b/f8fafc?text={sku}",
        )
        db.add(prod)
        db.flush()
        db.add(Inventory(product_id=prod.id, sku=sku, quantity=stock, reorder_level=15, warehouse="Gurugram-DC-01"))
        db.commit()
        log_audit(db, "human", user.email, "PROMPT:create_product", f"product:{sku}", "success", json.dumps(params))
        return PromptResponse(
            interpreted_action=interpreted,
            status="executed",
            message=f"Created product '{name}' (SKU: {sku}) at ₹{price:.0f} with {stock} units in stock.",
            data={"sku": sku, "name": name, "price": price, "stock": stock, "category": category},
            llm_mode=llm_mode,
        )

    # 2. Update Stock
    if action == "update_stock":
        sku = str(params.get("sku", "")).strip().upper()
        qty = int(params.get("quantity", 0))
        if qty < 0:
            raise HTTPException(status_code=400, detail="Stock quantity cannot be negative")
        inv = db.query(Inventory).filter(Inventory.sku == sku).first()
        if not inv:
            raise HTTPException(status_code=404, detail=f"SKU '{sku}' not found in inventory")
        old_qty = inv.quantity
        inv.quantity = qty
        db.commit()
        log_audit(db, "human", user.email, "PROMPT:update_stock", f"inventory:{sku}", "success", f"{old_qty} -> {qty}")
        return PromptResponse(
            interpreted_action=interpreted,
            status="executed",
            message=f"Updated stock for {sku} from {old_qty} to {qty} units.",
            data={"sku": sku, "previous_quantity": old_qty, "quantity": qty},
            llm_mode=llm_mode,
        )

    # 3. Delete Product (requires confirmation)
    if action == "delete_product":
        sku = str(params.get("sku", "")).strip().upper()
        prod = db.query(Product).filter(Product.sku == sku).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Product SKU '{sku}' not found")
        if not payload.confirm:
            log_audit(db, "human", user.email, "PROMPT:delete_product_preview", f"product:{sku}", "success", "Awaiting confirmation")
            return PromptResponse(
                interpreted_action=interpreted,
                status="needs_confirm",
                message=f"Confirm deletion of '{prod.name}' (SKU: {sku})? This will permanently remove the product and its inventory.",
                data={"sku": sku, "name": prod.name, "price": prod.price},
                llm_mode=llm_mode,
            )
        db.query(Sale).filter(Sale.product_id == prod.id).delete()
        db.delete(prod)
        db.commit()
        log_audit(db, "human", user.email, "PROMPT:delete_product", f"product:{sku}", "success", f"Deleted {prod.name}")
        return PromptResponse(
            interpreted_action=interpreted,
            status="executed",
            message=f"Deleted product '{prod.name}' (SKU: {sku}).",
            data={"deleted": True, "sku": sku},
            llm_mode=llm_mode,
        )

    # 4. List Low Stock
    if action == "list_low_stock":
        threshold = int(params.get("threshold", 10))
        rows = (
            db.query(Product, Inventory)
            .join(Inventory, Inventory.product_id == Product.id)
            .filter(Inventory.quantity < threshold)
            .order_by(Inventory.quantity.asc())
            .all()
        )
        items = [
            {"sku": p.sku, "name": p.name, "category": p.category, "price": p.price, "stock": inv.quantity, "warehouse": inv.warehouse}
            for p, inv in rows
        ]
        log_audit(db, "human", user.email, "PROMPT:list_low_stock", "inventory", "success", f"threshold<{threshold}, count={len(items)}")
        return PromptResponse(
            interpreted_action=interpreted,
            status="executed",
            message=f"Found {len(items)} product(s) with stock below {threshold}.",
            data=items,
            llm_mode=llm_mode,
        )

    # 5. Export Data
    if action == "export_data":
        dataset = params.get("dataset", "inventory")
        fmt = params.get("format", "xlsx")
        days = params.get("days")
        if dataset == "sales":
            url = f"/api/sales/download?format={fmt}" + (f"&days={int(days)}" if days else "")
        else:
            url = f"/api/inventory/download?format={fmt}"
        log_audit(db, "human", user.email, "PROMPT:export_data", dataset, "success", url)
        return PromptResponse(
            interpreted_action=interpreted,
            status="executed",
            message=f"Ready to download {dataset} as .{fmt}.",
            download_url=url,
            llm_mode=llm_mode,
        )

    # 6. Trigger Upload
    if action == "trigger_upload":
        dataset = params.get("dataset", "inventory")
        log_audit(db, "human", user.email, "PROMPT:trigger_upload", dataset, "success", "Requested upload picker")
        return PromptResponse(
            interpreted_action=interpreted,
            status="requires_upload",
            message=f"Select a .xlsx or .csv file to upload {dataset}.",
            data={"dataset": dataset},
            llm_mode=llm_mode,
        )

    # 7. Render Dashboard
    if action == "render_dashboard":
        spec = ChartSpec(
            title=str(params.get("title", "Analytics Dashboard")),
            chart_type=params.get("chart_type", "bar"),
            x=str(params.get("x", "category")),
            y=str(params.get("y", "revenue")),
            sql_safe_params=params.get("sql_safe_params") or {"query_name": "sales_by_category", "days": 30},
        )
        rows = run_whitelisted_dashboard_query(db, spec)
        log_audit(db, "human", user.email, "PROMPT:render_dashboard", spec.title, "success", json.dumps(spec.sql_safe_params))
        return PromptResponse(
            interpreted_action=interpreted,
            status="executed",
            message=f"Rendered '{spec.title}' ({len(rows)} rows).",
            data=rows,
            chart_spec=spec,
            llm_mode=llm_mode,
        )

    # 8. Search Products (default)
    q_text = str(params.get("query", "")).strip()
    q = db.query(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)
    if q_text:
        term = f"%{q_text}%"
        q = q.filter(or_(Product.name.ilike(term), Product.sku.ilike(term), Product.category.ilike(term)))
    rows = q.limit(25).all()
    items = [
        {"sku": p.sku, "name": p.name, "category": p.category, "price": p.price, "stock": inv.quantity}
        for p, inv in rows
    ]
    log_audit(db, "human", user.email, "PROMPT:search_products", "products", "success", f"query={q_text}, count={len(items)}")
    return PromptResponse(
        interpreted_action=interpreted,
        status="executed",
        message=f"Found {len(items)} matching product(s).",
        data=items,
        llm_mode=llm_mode,
    )
