import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import select

from app.api.deps import CurrentUser, OwnerOrAdmin, SessionDep
from app.core.upload import validate_upload
from app.models.tenant import Tenant, TenantRead
from app.services.site_blog import site_url_for
from app.models.user import User, UserRead
from app.schemas.tenants import TenantUpdateRequest

_UPLOADS_DIR = Path("/app/uploads")
_LOGO_MIMES = {"image/jpeg", "image/png", "image/webp", "image/svg+xml"}
_LOGO_MIME_TO_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/svg+xml": "svg"}
_LOGO_MAX_BYTES = 2 * 1024 * 1024  # 2 MB

router = APIRouter()


@router.get("/me", response_model=TenantRead)
def get_my_tenant(current_user: CurrentUser, session: SessionDep):
    """Retorna os dados do tenant do usuário autenticado."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")
    return _tenant_read(tenant, session)


def _tenant_read(tenant: Tenant, session) -> TenantRead:
    data = TenantRead.model_validate(tenant)
    data.public_site_url = site_url_for(session, tenant.id)
    return data


@router.get("/me/users", response_model=list[UserRead])
def list_tenant_users(current_user: OwnerOrAdmin, session: SessionDep):
    """Lista todos os usuários do tenant. Requer role OWNER ou ADMIN."""
    users = session.exec(
        select(User).where(User.tenant_id == current_user.tenant_id)
    ).all()
    return users


@router.patch("/me", response_model=TenantRead)
def update_my_tenant(
    body: TenantUpdateRequest,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Atualiza dados do tenant via corpo JSON. Requer role OWNER ou ADMIN."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    # exclude_unset=True: processa apenas campos enviados no JSON
    # val=None → limpar campo (null no JSON); val=str → atualizar
    for field, val in body.model_dump(exclude_unset=True).items():
        if val is None or (isinstance(val, str) and not val.strip()):
            setattr(tenant, field, None)   # limpa
        elif isinstance(val, str):
            setattr(tenant, field, val.strip())  # atualiza

    tenant.updated_at = datetime.utcnow()
    session.add(tenant)
    session.commit()
    session.refresh(tenant)
    return _tenant_read(tenant, session)


@router.post("/me/logo", response_model=TenantRead)
async def upload_logo(
    current_user: OwnerOrAdmin,
    session: SessionDep,
    file: UploadFile = File(...),
):
    """Faz upload da imagem de logo do tenant. Aceita JPEG, PNG, WebP ou SVG (máx 2 MB)."""
    contents, detected_mime = await validate_upload(file, _LOGO_MIMES, _LOGO_MAX_BYTES)

    ext = _LOGO_MIME_TO_EXT[detected_mime]
    rel_dir = Path("logos") / str(current_user.tenant_id)
    abs_dir = _UPLOADS_DIR / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.{ext}"
    dest = abs_dir / filename
    dest.write_bytes(contents)

    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    tenant.logo_url = f"/uploads/logos/{current_user.tenant_id}/{filename}"
    tenant.updated_at = datetime.utcnow()
    session.add(tenant)
    session.commit()
    session.refresh(tenant)
    return tenant


VALID_STEPS = {"school_data", "asaas", "first_student", "first_contract", "first_invoice"}


class OnboardingStepsRequest(BaseModel):
    completed_steps: list[str]


class OnboardingStepsResponse(BaseModel):
    completed_steps: Optional[list[str]]


@router.patch("/me/onboarding", response_model=OnboardingStepsResponse)
def update_onboarding_steps(
    body: OnboardingStepsRequest,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Salva os steps de onboarding concluídos pelo tenant."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    steps = [s for s in body.completed_steps if s in VALID_STEPS]
    tenant.onboarding_steps = json.dumps(steps)
    tenant.updated_at = datetime.utcnow()
    session.add(tenant)
    session.commit()
    return OnboardingStepsResponse(completed_steps=steps)


@router.get("/me/onboarding", response_model=OnboardingStepsResponse)
def get_onboarding_steps(current_user: OwnerOrAdmin, session: SessionDep):
    """Retorna os steps de onboarding já concluídos."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")
    # None = campo nunca preenchido (usuário novo, modal não visto)
    # [] = modal foi dispensado ou steps em progresso
    if tenant.onboarding_steps is None:
        return OnboardingStepsResponse(completed_steps=None)
    return OnboardingStepsResponse(completed_steps=json.loads(tenant.onboarding_steps))
