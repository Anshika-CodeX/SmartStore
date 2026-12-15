from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import time
from typing import Callable

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .models import Agent, AuditLog, User

settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=False)

# Simple sliding-window rate limiter per agent client_id
_AGENT_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def hash_secret(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_secret(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_jwt(payload: dict, expires_minutes: int) -> str:
    now = datetime.now(timezone.utc)
    to_encode = {
        **payload,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_jwt(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


def log_audit(
    db: Session,
    actor_type: str,
    actor_id: str,
    action: str,
    resource: str,
    status_val: str,
    details: str = "",
) -> None:
    try:
        entry = AuditLog(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource=resource,
            status=status_val,
            details=details[:1000],
        )
        db.add(entry)
        db.commit()
    except Exception:
        db.rollback()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = decode_jwt(credentials.credentials)
    if payload.get("token_type") != "human":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Human user token required")
    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == int(user_id)).first() if user_id else None
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
    return user


def require_roles(*allowed_roles: str) -> Callable:
    def dependency(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        role_name = user.role.name if user.role else ""
        if role_name not in allowed_roles:
            log_audit(
                db,
                "human",
                user.email,
                f"{request.method} {request.url.path}",
                request.url.path,
                "denied",
                f"Role '{role_name}' lacks required roles {list(allowed_roles)}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: role '{role_name}' cannot perform this action. Required: {', '.join(allowed_roles)}",
            )
        return user

    return dependency


def get_current_agent(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> tuple[Agent, list[str]]:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"data": None, "meta": {}, "error": {"code": "UNAUTHORIZED", "message": "Missing Bearer agent token"}},
        )
    payload = decode_jwt(credentials.credentials)
    if payload.get("token_type") != "agent":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"data": None, "meta": {}, "error": {"code": "UNAUTHORIZED", "message": "Agent token required"}},
        )
    client_id = payload.get("sub")
    agent = db.query(Agent).filter(Agent.client_id == client_id).first()
    if not agent or not agent.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"data": None, "meta": {}, "error": {"code": "AGENT_REVOKED", "message": "Agent is inactive or revoked"}},
        )

    # Rate limit check
    now = time.time()
    bucket = _AGENT_RATE_BUCKETS[agent.client_id]
    while bucket and now - bucket[0] > 60.0:
        bucket.popleft()
    if len(bucket) >= agent.rate_limit_per_min:
        log_audit(db, "agent", agent.client_id, f"{request.method} {request.url.path}", request.url.path, "denied", "Rate limit exceeded")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"data": None, "meta": {}, "error": {"code": "RATE_LIMITED", "message": "Agent rate limit exceeded"}},
        )
    bucket.append(now)

    agent.last_used_at = datetime.now(timezone.utc)
    db.commit()

    token_scopes = payload.get("scopes") or []
    db_scopes = [s.strip() for s in agent.scopes.split(",") if s.strip()]
    effective_scopes = [s for s in token_scopes if s in db_scopes]
    return agent, effective_scopes


def require_scopes(*required_scopes: str) -> Callable:
    def dependency(
        request: Request,
        agent_ctx: tuple[Agent, list[str]] = Depends(get_current_agent),
        db: Session = Depends(get_db),
    ) -> Agent:
        agent, scopes = agent_ctx
        missing = [s for s in required_scopes if s not in scopes]
        if missing:
            log_audit(
                db,
                "agent",
                agent.client_id,
                f"{request.method} {request.url.path}",
                request.url.path,
                "denied",
                f"Missing scopes: {missing}",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "data": None,
                    "meta": {"client_id": agent.client_id, "granted_scopes": scopes},
                    "error": {
                        "code": "FORBIDDEN",
                        "message": f"Agent lacks required scope(s): {', '.join(missing)}",
                    },
                },
            )
        log_audit(
            db,
            "agent",
            agent.client_id,
            f"{request.method} {request.url.path}",
            request.url.path,
            "success",
            f"Scopes checked: {list(required_scopes)}",
        )
        return agent

    return dependency
