from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.lead import Lead, LeadSource, LeadStage
from app.models.student import Language
from app.models.user import UserRole
from app.schemas.crm import (
    LeadConvertRequest,
    LeadCreate,
    LeadList,
    LeadRead,
    LeadUpdate,
)
from app.schemas.pagination import Page
from app.schemas.students import EnrollResponse
from app.services import lead_service
from app.services.lead_service import LeadError
from app.services.student_service import StudentError

router = APIRouter()


def _require_owner_or_admin(current_user: CurrentUser) -> None:
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN podem gerenciar o CRM.",
        )


def _require_crm_read(current_user: CurrentUser) -> None:
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sem permissão para acessar o CRM.",
        )


def _handle_lead(fn):
    try:
        return fn()
    except LeadError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)
    except StudentError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ---------------------------------------------------------------------------
# Listagem
# ---------------------------------------------------------------------------

@router.get("/", response_model=Page[LeadList])
def list_leads(
    current_user: CurrentUser,
    session: SessionDep,
    search: Optional[str] = Query(default=None),
    stage: Optional[LeadStage] = Query(default=None),
    source: Optional[LeadSource] = Query(default=None),
    language: Optional[Language] = Query(default=None),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    _require_crm_read(current_user)

    from app.services.student_service import escape_like
    from sqlmodel import func

    base_filter = [
        Lead.tenant_id == current_user.tenant_id,
        Lead.is_active == True,
    ]
    if search:
        escaped = escape_like(search.lower())
        term = f"%{escaped}%"
        base_filter.append(
            (func.lower(Lead.full_name).like(term, escape="\\"))
            | (func.lower(Lead.email).like(term, escape="\\"))
            | (func.lower(Lead.phone).like(term, escape="\\"))
        )
    if stage:
        base_filter.append(Lead.stage == stage)
    if source:
        base_filter.append(Lead.source == source)
    if language:
        base_filter.append(Lead.language == language)

    total = session.exec(select(func.count(Lead.id)).where(*base_filter)).one()
    items = session.exec(
        select(Lead).where(*base_filter)
        .order_by(Lead.created_at.desc())  # type: ignore[attr-defined]
        .offset(skip).limit(limit)
    ).all()
    return Page(items=items, total=total, skip=skip, limit=limit)


# ---------------------------------------------------------------------------
# CRUD individual
# ---------------------------------------------------------------------------

@router.post("/", response_model=LeadRead, status_code=status.HTTP_201_CREATED)
def create_lead(body: LeadCreate, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    return _handle_lead(
        lambda: lead_service.create_lead(body, current_user.tenant_id, current_user.id, session)
    )


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: int, current_user: CurrentUser, session: SessionDep):
    _require_crm_read(current_user)
    return _handle_lead(
        lambda: lead_service.get_lead(lead_id, current_user.tenant_id, session)
    )


@router.patch("/{lead_id}", response_model=LeadRead)
def update_lead(lead_id: int, body: LeadUpdate, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    lead = _handle_lead(
        lambda: lead_service.get_lead(lead_id, current_user.tenant_id, session)
    )
    return lead_service.update_lead(lead, body, session)


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_lead(lead_id: int, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    lead = _handle_lead(
        lambda: lead_service.get_lead(lead_id, current_user.tenant_id, session)
    )
    lead_service.archive_lead(lead, session)


# ---------------------------------------------------------------------------
# Conversão Lead → Aluno
# ---------------------------------------------------------------------------

@router.post("/{lead_id}/convert", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED)
def convert_lead(lead_id: int, body: LeadConvertRequest, current_user: CurrentUser, session: SessionDep):
    _require_owner_or_admin(current_user)
    lead = _handle_lead(
        lambda: lead_service.get_lead(lead_id, current_user.tenant_id, session)
    )
    return _handle_lead(
        lambda: lead_service.convert_to_student(
            lead, body, current_user.tenant_id, current_user.id, session
        )
    )
