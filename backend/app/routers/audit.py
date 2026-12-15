from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..auth import require_roles
from ..database import get_db
from ..models import AuditLog, User

router = APIRouter(prefix="/api", tags=["Audit Log"])


@router.get("/audit")
def list_audit_logs(
    actor_type: str = Query(default=""),
    status_filter: str = Query(default="", alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(require_roles("Admin", "Inventory Manager", "Analyst")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if actor_type:
        q = q.filter(AuditLog.actor_type == actor_type)
    if status_filter:
        q = q.filter(AuditLog.status == status_filter)
    rows = q.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "actor_type": r.actor_type,
            "actor_id": r.actor_id,
            "action": r.action,
            "resource": r.resource,
            "status": r.status,
            "details": r.details,
            "created_at": r.created_at,
        }
        for r in rows
    ]
