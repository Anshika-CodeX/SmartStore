import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import create_jwt, hash_secret, log_audit, require_roles, verify_secret
from ..config import get_settings
from ..database import get_db
from ..models import Agent, User
from ..schemas import AgentCreate, AgentCreatedOut, AgentLoginRequest, AgentOut, AgentTokenResponse

router = APIRouter(prefix="/api", tags=["Agents"])
settings = get_settings()

VALID_SCOPES = {
    "catalog:read",
    "catalog:write",
    "inventory:read",
    "inventory:write",
    "sales:read",
    "admin:read",
}


def _agent_out(a: Agent) -> AgentOut:
    return AgentOut(
        id=a.id,
        name=a.name,
        client_id=a.client_id,
        scopes=[s.strip() for s in a.scopes.split(",") if s.strip()],
        rate_limit_per_min=a.rate_limit_per_min,
        is_active=a.is_active,
        created_at=a.created_at,
        last_used_at=a.last_used_at,
    )


@router.get("/agents", response_model=list[AgentOut])
def list_agents(
    _admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    agents = db.query(Agent).order_by(Agent.created_at.desc()).all()
    return [_agent_out(a) for a in agents]


@router.post("/agents", response_model=AgentCreatedOut, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: AgentCreate,
    admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    invalid = [s for s in payload.scopes if s not in VALID_SCOPES]
    if invalid:
        raise HTTPException(status_code=400, detail=f"Invalid scopes: {invalid}. Allowed: {sorted(VALID_SCOPES)}")
    if not payload.scopes:
        raise HTTPException(status_code=400, detail="At least one scope must be provided")

    client_id = f"agt_{secrets.token_hex(6)}"
    raw_api_key = f"bb_agt_{secrets.token_urlsafe(24)}"
    agent = Agent(
        name=payload.name.strip(),
        client_id=client_id,
        api_key_hash=hash_secret(raw_api_key),
        scopes=",".join(payload.scopes),
        rate_limit_per_min=payload.rate_limit_per_min,
        is_active=True,
        created_by=admin.id,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    log_audit(db, "human", admin.email, "CREATE_AGENT", f"agent:{client_id}", "success", f"scopes={payload.scopes}")
    return AgentCreatedOut(**_agent_out(agent).model_dump(), api_key=raw_api_key)


@router.post("/agents/{client_id}/revoke", response_model=AgentOut)
def revoke_agent(
    client_id: str,
    admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.client_id == client_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent.is_active = False
    db.commit()
    db.refresh(agent)
    log_audit(db, "human", admin.email, "REVOKE_AGENT", f"agent:{client_id}", "success", "Agent deactivated")
    return _agent_out(agent)


@router.post("/agents/{client_id}/activate", response_model=AgentOut)
def activate_agent(
    client_id: str,
    admin: User = Depends(require_roles("Admin")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.client_id == client_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent.is_active = True
    db.commit()
    db.refresh(agent)
    log_audit(db, "human", admin.email, "ACTIVATE_AGENT", f"agent:{client_id}", "success", "Agent reactivated")
    return _agent_out(agent)


@router.post("/agent/login", response_model=AgentTokenResponse)
def agent_login(payload: AgentLoginRequest, db: Session = Depends(get_db)):
    agent = db.query(Agent).filter(Agent.client_id == payload.client_id.strip()).first()
    if not agent or not verify_secret(payload.api_key, agent.api_key_hash):
        log_audit(db, "agent", payload.client_id, "AGENT_LOGIN", "/api/agent/login", "denied", "Invalid client_id or api_key")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid agent credentials")
    if not agent.is_active:
        log_audit(db, "agent", agent.client_id, "AGENT_LOGIN", "/api/agent/login", "denied", "Agent is revoked")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Agent key has been revoked")

    scopes = [s.strip() for s in agent.scopes.split(",") if s.strip()]
    token = create_jwt(
        {"sub": agent.client_id, "name": agent.name, "scopes": scopes, "token_type": "agent"},
        expires_minutes=settings.agent_token_expire_minutes,
    )
    log_audit(db, "agent", agent.client_id, "AGENT_LOGIN", "/api/agent/login", "success", f"scopes={scopes}")
    return AgentTokenResponse(
        access_token=token,
        expires_in=settings.agent_token_expire_minutes * 60,
        scopes=scopes,
    )
