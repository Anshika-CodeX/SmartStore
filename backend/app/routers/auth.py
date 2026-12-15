from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import (
    create_jwt,
    get_current_user,
    log_audit,
    require_roles,
    verify_secret,
)
from ..config import get_settings
from ..database import get_db
from ..models import User
from ..schemas import LoginRequest, TokenResponse, UserOut

router = APIRouter(prefix="/api", tags=["Auth & Users"])
settings = get_settings()


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_secret(payload.password, user.password_hash):
        log_audit(db, "human", payload.email, "LOGIN", "/api/auth/login", "denied", "Invalid credentials")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled")

    role_name = user.role.name if user.role else "Analyst"
    token = create_jwt(
        {"sub": str(user.id), "email": user.email, "role": role_name, "token_type": "human"},
        expires_minutes=settings.access_token_expire_minutes,
    )
    log_audit(db, "human", user.email, "LOGIN", "/api/auth/login", "success", f"Role: {role_name}")
    return TokenResponse(
        access_token=token,
        user=UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=role_name,
            is_active=user.is_active,
        ),
    )


@router.get("/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "Analyst",
        is_active=user.is_active,
    )


@router.get("/users", response_model=list[UserOut])
def list_users(
    _admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        UserOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role.name if u.role else "Analyst",
            is_active=u.is_active,
        )
        for u in users
    ]
