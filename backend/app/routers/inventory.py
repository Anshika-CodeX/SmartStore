from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import log_audit, require_roles
from ..database import get_db
from ..models import Inventory, Product, User
from ..schemas import InventoryOut, InventoryUpdate
from ..services import export_inventory_bytes, import_inventory_file

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


def _to_inv_out(p: Product, inv: Inventory) -> InventoryOut:
    return InventoryOut(
        id=inv.id,
        product_id=p.id,
        sku=p.sku,
        product_name=p.name,
        category=p.category,
        price=p.price,
        quantity=inv.quantity,
        reorder_level=inv.reorder_level,
        warehouse=inv.warehouse,
        low_stock=inv.quantity <= inv.reorder_level,
        updated_at=inv.updated_at,
    )


@router.get("", response_model=list[InventoryOut])
def list_inventory(
    search: str = Query(default=""),
    low_stock_only: bool = Query(default=False),
    below: int | None = Query(default=None, ge=0),
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    q = db.query(Product, Inventory).join(Inventory, Inventory.product_id == Product.id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Product.sku.ilike(term), Product.name.ilike(term), Product.category.ilike(term)))
    if low_stock_only:
        q = q.filter(Inventory.quantity <= Inventory.reorder_level)
    if below is not None:
        q = q.filter(Inventory.quantity < below)
    rows = q.order_by(Inventory.quantity.asc()).all()
    return [_to_inv_out(p, inv) for p, inv in rows]


@router.patch("/{sku}", response_model=InventoryOut)
def update_inventory(
    sku: str,
    payload: InventoryUpdate,
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    row = (
        db.query(Product, Inventory)
        .join(Inventory, Inventory.product_id == Product.id)
        .filter(Product.sku == sku.upper())
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Inventory for SKU '{sku}' not found")
    prod, inv = row
    inv.quantity = payload.quantity
    if payload.reorder_level is not None:
        inv.reorder_level = payload.reorder_level
    if payload.warehouse is not None:
        inv.warehouse = payload.warehouse
    db.commit()
    db.refresh(inv)
    log_audit(db, "human", user.email, "UPDATE_INVENTORY", f"inventory:{prod.sku}", "success", f"quantity={inv.quantity}")
    return _to_inv_out(prod, inv)


@router.post("/upload")
async def upload_inventory(
    file: UploadFile = File(...),
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        report = import_inventory_file(db, content, file.filename or "upload.xlsx")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    log_audit(
        db,
        "human",
        user.email,
        "UPLOAD_INVENTORY",
        file.filename or "upload",
        "success",
        f"inserted={report['inserted']}, updated={report['updated']}, errors={report['error_count']}",
    )
    return report


@router.get("/download")
def download_inventory(
    format: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
    user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    data, media_type, fname = export_inventory_bytes(db, format)
    log_audit(db, "human", user.email, "DOWNLOAD_INVENTORY", fname, "success", f"format={format}")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
