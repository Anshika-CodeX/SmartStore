import json
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import log_audit, require_roles
from ..database import get_db
from ..models import Agent, Inventory, Product, Sale, SavedDashboard, User
from ..schemas import ChartSpec, SaveDashboardRequest
from ..services import run_whitelisted_dashboard_query

router = APIRouter(prefix="/api", tags=["Dashboards"])


@router.get("/dashboard/overview")
def dashboard_overview(
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    total_products = db.query(func.count(Product.id)).scalar() or 0
    total_units = db.query(func.sum(Inventory.quantity)).scalar() or 0
    low_stock_count = db.query(func.count(Inventory.id)).filter(Inventory.quantity <= Inventory.reorder_level).scalar() or 0
    active_agents = db.query(func.count(Agent.id)).filter(Agent.is_active == True).scalar() or 0  # noqa: E712

    cutoff_30 = datetime.now(timezone.utc) - timedelta(days=30)
    rev_30 = db.query(func.sum(Sale.total_amount)).filter(Sale.sold_at >= cutoff_30).scalar() or 0.0
    orders_30 = db.query(func.count(Sale.id)).filter(Sale.sold_at >= cutoff_30).scalar() or 0

    sales_by_cat = run_whitelisted_dashboard_query(
        db,
        ChartSpec(title="Sales by Category (30d)", chart_type="bar", x="category", y="revenue", sql_safe_params={"query_name": "sales_by_category", "days": 30}),
    )
    daily_trend = run_whitelisted_dashboard_query(
        db,
        ChartSpec(title="Daily Revenue Trend (30d)", chart_type="line", x="date", y="revenue", sql_safe_params={"query_name": "sales_trend_daily", "days": 30}),
    )
    sales_by_channel = run_whitelisted_dashboard_query(
        db,
        ChartSpec(title="Sales by Channel (30d)", chart_type="pie", x="channel", y="revenue", sql_safe_params={"query_name": "sales_by_channel", "days": 30}),
    )
    low_stock_items = run_whitelisted_dashboard_query(
        db,
        ChartSpec(title="Low Stock Alerts", chart_type="table", x="sku", y="stock", sql_safe_params={"query_name": "low_stock", "threshold": 15, "limit": 8}),
    )

    return {
        "kpis": {
            "total_products": int(total_products),
            "total_stock_units": int(total_units),
            "low_stock_count": int(low_stock_count),
            "revenue_30d": round(float(rev_30), 2),
            "orders_30d": int(orders_30),
            "active_agents": int(active_agents),
        },
        "sales_by_category": sales_by_cat,
        "daily_trend": daily_trend,
        "sales_by_channel": sales_by_channel,
        "low_stock_items": low_stock_items,
    }


@router.get("/dashboards")
def list_saved_dashboards(
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    rows = db.query(SavedDashboard).order_by(SavedDashboard.created_at.desc()).all()
    results = []
    for r in rows:
        spec = ChartSpec(**json.loads(r.chart_spec_json))
        data = run_whitelisted_dashboard_query(db, spec)
        results.append({
            "id": r.id,
            "title": r.title,
            "prompt_text": r.prompt_text,
            "chart_spec": spec.model_dump(),
            "data": data,
            "created_at": r.created_at,
        })
    return results


@router.post("/dashboards", status_code=status.HTTP_201_CREATED)
def save_dashboard(
    payload: SaveDashboardRequest,
    user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    row = SavedDashboard(
        title=payload.title,
        prompt_text=payload.prompt_text,
        chart_spec_json=payload.chart_spec.model_dump_json(),
        created_by=user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    log_audit(db, "human", user.email, "SAVE_DASHBOARD", f"dashboard:{row.id}", "success", row.title)
    return {"id": row.id, "title": row.title}


@router.delete("/dashboards/{dashboard_id}")
def delete_dashboard(
    dashboard_id: int,
    user: User = Depends(require_roles("Admin", "Inventory Manager")),
    db: Session = Depends(get_db),
):
    row = db.query(SavedDashboard).filter(SavedDashboard.id == dashboard_id).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Saved dashboard not found")
    db.delete(row)
    db.commit()
    log_audit(db, "human", user.email, "DELETE_DASHBOARD", f"dashboard:{dashboard_id}", "success", row.title)
    return {"deleted": True}
