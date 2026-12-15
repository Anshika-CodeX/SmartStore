from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from ..auth import log_audit, require_roles
from ..database import get_db
from ..models import Product, Sale, User
from ..schemas import SaleOut
from ..services import export_sales_bytes, import_sales_file

router = APIRouter(prefix="/api/sales", tags=["Sales"])


@router.get("", response_model=list[SaleOut])
def list_sales(
    days: int = Query(default=90, ge=1, le=365),
    channel: str = Query(default=""),
    limit: int = Query(default=150, ge=1, le=1000),
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(Sale, Product).join(Product, Sale.product_id == Product.id).filter(Sale.sold_at >= cutoff)
    if channel:
        q = q.filter(Sale.channel == channel)
    rows = q.order_by(Sale.sold_at.desc()).limit(limit).all()
    return [
        SaleOut(
            id=s.id,
            order_id=s.order_id,
            sku=s.sku,
            product_name=p.name,
            category=p.category,
            quantity=s.quantity,
            unit_price=s.unit_price,
            total_amount=s.total_amount,
            channel=s.channel,
            region=s.region,
            sold_at=s.sold_at,
        )
        for s, p in rows
    ]


@router.post("/upload")
async def upload_sales(
    file: UploadFile = File(...),
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        report = import_sales_file(db, content, file.filename or "sales.csv")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    log_audit(
        db,
        "human",
        user.email,
        "UPLOAD_SALES",
        file.filename or "sales",
        "success",
        f"inserted={report['inserted']}, errors={report['error_count']}",
    )
    return report


@router.get("/download")
def download_sales(
    format: str = Query(default="csv", pattern="^(xlsx|csv)$"),
    days: int | None = Query(default=None, ge=1, le=365),
    user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    data, media_type, fname = export_sales_bytes(db, format, days=days)
    log_audit(db, "human", user.email, "DOWNLOAD_SALES", fname, "success", f"format={format}, days={days}")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )
