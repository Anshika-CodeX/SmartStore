from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import log_audit, require_roles
from ..database import get_db
from ..models import Inventory, Product, Sale, User, Variant
from ..schemas import ProductCreate, ProductOut, ProductUpdate, VariantOut

router = APIRouter(prefix="/api", tags=["Products"])


def _to_product_out(p: Product) -> ProductOut:
    return ProductOut(
        id=p.id,
        sku=p.sku,
        name=p.name,
        category=p.category,
        brand=p.brand,
        description=p.description or "",
        price=p.price,
        mrp=p.mrp,
        image_url=p.image_url or "",
        is_active=p.is_active,
        stock=p.inventory.quantity if p.inventory else 0,
        reorder_level=p.inventory.reorder_level if p.inventory else 15,
        warehouse=p.inventory.warehouse if p.inventory else "Gurugram-DC-01",
        variants=[VariantOut.model_validate(v) for v in p.variants],
    )


@router.get("/categories", response_model=list[str])
def list_categories(
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    rows = db.query(Product.category).distinct().order_by(Product.category.asc()).all()
    return [r[0] for r in rows]


@router.get("/products", response_model=list[ProductOut])
def list_products(
    search: str = Query(default=""),
    category: str = Query(default=""),
    low_stock_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    q = db.query(Product).outerjoin(Inventory, Inventory.product_id == Product.id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(Product.name.ilike(term), Product.sku.ilike(term), Product.category.ilike(term)))
    if category:
        q = q.filter(Product.category == category)
    if low_stock_only:
        q = q.filter(Inventory.quantity <= Inventory.reorder_level)
    items = q.order_by(Product.id.desc()).offset(offset).limit(limit).all()
    return [_to_product_out(p) for p in items]


@router.get("/products/{sku}", response_model=ProductOut)
def get_product(
    sku: str,
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.sku == sku.upper()).first()
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product '{sku}' not found")
    return _to_product_out(prod)


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    sku = payload.sku.strip().upper()
    if db.query(Product).filter(Product.sku == sku).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"SKU '{sku}' already exists")

    prod = Product(
        sku=sku,
        name=payload.name.strip(),
        category=payload.category.strip(),
        brand=payload.brand.strip(),
        description=payload.description,
        price=payload.price,
        mrp=payload.mrp if payload.mrp and payload.mrp >= payload.price else payload.price,
        image_url=payload.image_url or f"https://placehold.co/400x500/1e293b/f8fafc?text={sku}",
        is_active=True,
    )
    db.add(prod)
    db.flush()
    db.add(Inventory(
        product_id=prod.id,
        sku=sku,
        quantity=payload.stock,
        reorder_level=payload.reorder_level,
        warehouse=payload.warehouse,
    ))
    for v in payload.variants:
        db.add(Variant(
            product_id=prod.id,
            variant_sku=v.variant_sku,
            size=v.size,
            color=v.color,
            additional_price=v.additional_price,
        ))
    db.commit()
    db.refresh(prod)
    log_audit(db, "human", user.email, "CREATE_PRODUCT", f"product:{sku}", "success", f"name={prod.name}, price={prod.price}")
    return _to_product_out(prod)


@router.put("/products/{sku}", response_model=ProductOut)
def update_product(
    sku: str,
    payload: ProductUpdate,
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.sku == sku.upper()).first()
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product '{sku}' not found")

    for field in ["name", "category", "brand", "description", "price", "mrp", "image_url", "is_active"]:
        val = getattr(payload, field)
        if val is not None:
            setattr(prod, field, val)
    if payload.stock is not None and prod.inventory:
        prod.inventory.quantity = payload.stock

    db.commit()
    db.refresh(prod)
    log_audit(db, "human", user.email, "UPDATE_PRODUCT", f"product:{prod.sku}", "success", "Updated product fields")
    return _to_product_out(prod)


@router.delete("/products/{sku}")
def delete_product(
    sku: str,
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    prod = db.query(Product).filter(Product.sku == sku.upper()).first()
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product '{sku}' not found")

    # Remove associated sales first if any so FK stays clean
    db.query(Sale).filter(Sale.product_id == prod.id).delete()
    db.delete(prod)
    db.commit()
    log_audit(db, "human", user.email, "DELETE_PRODUCT", f"product:{sku.upper()}", "success", "Deleted product")
    return {"deleted": True, "sku": sku.upper()}
