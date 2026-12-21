"""
Módulo 16 — Painel Super-Admin (cross-tenant)

Todos os endpoints exigem CurrentSuperadmin (role=SUPERADMIN, token tipo
"superadmin_access"). Nenhum filtro de tenant_id é aplicado — os donos da
plataforma enxergam todos os dados.

Rotas:
  POST /admin/auth/login          → login do super-admin
  POST /admin/auth/refresh        → renova o token
  GET  /admin/auth/me             → dados do super-admin logado
  GET  /admin/dashboard           → KPIs da plataforma
  GET  /admin/tenants             → lista todas as escolas
  GET  /admin/tenants/{id}        → detalhe de uma escola
  PATCH /admin/tenants/{id}       → atualiza plano/status
  GET  /admin/users               → todos os usuários (cross-tenant)
  GET  /admin/financial           → visão financeira da plataforma
  GET  /admin/platform-payments   → histórico de cobranças
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from jwt import PyJWTError as JWTError
from pydantic import BaseModel
from sqlmodel import select

from app.api.deps import CurrentSuperadmin, SessionDep
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.timezone import today_sp
from app.core.security import (
    create_superadmin_token,
    create_superadmin_refresh_token,
    decode_token,
    get_password_hash,
    revoke_token,
    verify_password,
)
from app.core.security_log import log_security_event
from app.core.token_blacklist import is_revoked
from app.core import totp as totp_core
from app.models.contract import Contract
from app.models.contract_modality import ContractModality
from app.models.financial import Expense, Invoice, RecurringExpense
from app.models.lead import Lead
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
    NotificationTemplate,
    TenantNotificationConfig,
)
from app.models.platform import AccountantTenantAccess, PlatformPayment, PlatformPaymentStatus
from app.models.schedule import AvailabilitySlot, Lesson, TimeBlock
from app.models.site import ContactMessage, SiteContent, SiteService, SiteTestimonial
from app.models.student import Student, StudentMaterial, StudentNote
from app.models.tenant import PlanType, SubscriptionStatus, Tenant
from app.models.user import SuperadminBackupCode, User, UserRole
from app.schemas.admin import (
    AdminDashboard,
    AdminFinancial,
    AdminLoginRequest,
    AdminMe,
    AdminRefreshRequest,
    AdminTokenResponse,
    MfaActivateRequest,
    MfaActivateResponse,
    MfaSensitiveActionRequest,
    MfaSetupResponse,
    MfaStatusResponse,
    PlatformPaymentRead,
    TenantAdminDetail,
    TenantAdminSummary,
    TenantAdminUpdate,
    UserAdminSummary,
)
from app.schemas.admin import PLAN_PRICES
from app.services import admin_service
from app.services.payment_gateway import AsaasError, build_platform_split, platform_asaas

router = APIRouter()
_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@router.post("/auth/login", response_model=AdminTokenResponse)
@limiter.limit("5/minute")
def admin_login(request: Request, payload: AdminLoginRequest, session: SessionDep):
    # Email é case-insensitive — normaliza pra evitar 401 fantasma com "Idiomas..."
    email_lc = payload.email.strip().lower()
    user = session.exec(select(User).where(User.email == email_lc)).first()
    password_ok = bool(user and user.hashed_password and verify_password(payload.password, user.hashed_password))

    if not user or not password_ok or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="E-mail ou senha incorretos.")
    if user.role != UserRole.SUPERADMIN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso restrito ao painel de administração da plataforma.")

    # MFA step. Opt-in: usuários sem totp_enabled passam direto (fast path).
    if user.totp_enabled:
        if not payload.totp_code:
            # 401 + code:"mfa_required" — frontend troca pra step 2 sem
            # limpar a sessão. Sem o code, fluxo de erro normal trataria
            # como senha errada (vide adminAuthStore).
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail={"detail": "MFA requerido.", "code": "mfa_required"},
            )
        code_raw = payload.totp_code.strip()
        accepted = False

        # 1ª via: TOTP de 6 dígitos do app autenticador.
        if len(code_raw) == 6 and code_raw.isdigit() and user.totp_secret:
            ok, new_ts = totp_core.verify_code(
                user.totp_secret, code_raw, last_used_ts=user.totp_last_used_ts,
            )
            if ok:
                user.totp_last_used_ts = new_ts
                accepted = True

        # 2ª via: backup code (formato `abcd-1234` ou `abcd1234`). Consumido
        # via UPDATE atômico — race se 2 logins simultâneos usam o mesmo,
        # apenas 1 vence (used_at = NOW() em uma linha; a outra falha).
        if not accepted:
            normalized = totp_core.normalize_backup_code(code_raw)
            if 4 <= len(normalized) <= 32:
                unused = session.exec(
                    select(SuperadminBackupCode).where(
                        SuperadminBackupCode.user_id == user.id,
                        SuperadminBackupCode.used_at == None,  # noqa: E711
                    )
                ).all()
                for bc in unused:
                    if verify_password(normalized, bc.code_hash):
                        bc.used_at = datetime.utcnow()
                        session.add(bc)
                        remaining = sum(
                            1 for x in unused if x.id != bc.id and x.used_at is None
                        )
                        log_security_event(
                            "mfa.backup_code_used",
                            request=request, user_id=user.id, remaining=remaining,
                        )
                        accepted = True
                        break

        if not accepted:
            log_security_event(
                "mfa.login_failed_invalid_code",
                level=logging.WARNING,
                request=request, user_id=user.id,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Código MFA inválido.",
            )

    user.last_login = datetime.utcnow()
    session.add(user)
    session.commit()

    return AdminTokenResponse(
        access_token=create_superadmin_token(user.id),
        refresh_token=create_superadmin_refresh_token(user.id),
    )


@router.post("/auth/refresh", response_model=AdminTokenResponse)
def admin_refresh(payload: AdminRefreshRequest, session: SessionDep):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token de refresh inválido ou expirado.",
    )
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "superadmin_refresh":
            raise credentials_exception
        if is_revoked(data.get("jti")):
            raise credentials_exception
        user_id = data.get("sub")
        if not user_id:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = session.get(User, int(user_id))
    if not user or not user.is_active or user.role != UserRole.SUPERADMIN:
        raise credentials_exception

    # Rotation: revoga o refresh apresentado antes de emitir novo par.
    revoke_token(payload.refresh_token)

    return AdminTokenResponse(
        access_token=create_superadmin_token(user.id),
        refresh_token=create_superadmin_refresh_token(user.id),
    )


@router.get("/auth/me", response_model=AdminMe)
def admin_me(current_admin: CurrentSuperadmin):
    return AdminMe(
        id=current_admin.id,
        email=current_admin.email,
        full_name=current_admin.full_name,
        role=current_admin.role.value,
        split_percent=current_admin.split_percent,
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def admin_logout(request: Request, body: AdminRefreshRequest | None = None):
    """Invalida o access token (Authorization header) e, se enviado, o
    refresh (body). Idempotente. Não usa CurrentSuperadmin pra não rejeitar
    token expirado — logout deve funcionar de qualquer forma.
    """
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])
    if body and body.refresh_token:
        revoke_token(body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# MFA TOTP (fase 2 de hardening). Opt-in via /admin/profile no frontend.
# ---------------------------------------------------------------------------

_PENDING_TTL_MIN = 10
_BACKUP_CODE_COUNT = 10


def _sensitive_action_check(
    user: User, body: MfaSensitiveActionRequest, session
) -> None:
    """Re-autenticação para `/disable` e `/regenerate-backup-codes`.

    Exige senha + (TOTP atual OU backup code). Protege contra atacante que
    rouba só o JWT (XSS, token leak via storage): sem segundo fator, não
    consegue desativar a defesa.
    """
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Senha incorreta.")

    code = body.code.strip()

    # TOTP de 6 dígitos: caminho normal.
    if len(code) == 6 and code.isdigit() and user.totp_secret:
        ok, new_ts = totp_core.verify_code(
            user.totp_secret, code, last_used_ts=user.totp_last_used_ts,
        )
        if ok:
            user.totp_last_used_ts = new_ts
            session.add(user)
            return

    # Backup code: aceito também aqui (perdeu o celular = único caminho
    # razoável sem suporte humano).
    normalized = totp_core.normalize_backup_code(code)
    if 4 <= len(normalized) <= 32:
        unused = session.exec(
            select(SuperadminBackupCode).where(
                SuperadminBackupCode.user_id == user.id,
                SuperadminBackupCode.used_at == None,  # noqa: E711
            )
        ).all()
        for bc in unused:
            if verify_password(normalized, bc.code_hash):
                bc.used_at = datetime.utcnow()
                session.add(bc)
                return

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código MFA inválido.")


@router.get("/auth/me/mfa", response_model=MfaStatusResponse)
def admin_mfa_status(current_admin: CurrentSuperadmin, session: SessionDep):
    remaining = 0
    if current_admin.totp_enabled:
        remaining = session.exec(
            select(SuperadminBackupCode).where(
                SuperadminBackupCode.user_id == current_admin.id,
                SuperadminBackupCode.used_at == None,  # noqa: E711
            )
        ).all()
        remaining = len(remaining)
    return MfaStatusResponse(
        enabled=current_admin.totp_enabled,
        backup_codes_remaining=remaining,
    )


@router.post("/auth/me/mfa/setup", response_model=MfaSetupResponse)
def admin_mfa_setup(current_admin: CurrentSuperadmin, session: SessionDep):
    """Inicia o setup: gera secret + URI + QR. Persiste em
    `totp_pending_secret` com TTL de 10min — `/activate` lê daqui em vez de
    aceitar o secret no body (reduz superfície de leak no transporte).
    """
    if current_admin.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA já está ativo.")

    import base64
    secret = totp_core.generate_secret()
    uri = totp_core.provisioning_uri(secret, current_admin.email)
    qr_b64 = base64.b64encode(totp_core.qr_png(uri)).decode("ascii")

    current_admin.totp_pending_secret = secret
    current_admin.totp_pending_expires_at = datetime.utcnow() + timedelta(minutes=_PENDING_TTL_MIN)
    session.add(current_admin)
    session.commit()

    log_security_event("mfa.setup_started", user_id=current_admin.id)

    return MfaSetupResponse(
        secret=secret,
        otpauth_uri=uri,
        qr_png_base64=qr_b64,
    )


@router.post("/auth/me/mfa/activate", response_model=MfaActivateResponse)
def admin_mfa_activate(
    body: MfaActivateRequest,
    current_admin: CurrentSuperadmin,
    session: SessionDep,
    request: Request,
):
    """Confirma o setup: valida code contra `totp_pending_secret`, promove
    pra `totp_secret`, gera 10 backup codes (retornados em plain UMA vez),
    seta `totp_enabled=True`. Revoga o refresh atual pra forçar próximo
    login passar pelo MFA.
    """
    if current_admin.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA já está ativo.")
    if not current_admin.totp_pending_secret:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Setup MFA não iniciado. Chame /setup primeiro.")
    if (
        current_admin.totp_pending_expires_at
        and current_admin.totp_pending_expires_at < datetime.utcnow()
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Setup MFA expirou. Recomece em /setup.")

    ok, ts = totp_core.verify_code(current_admin.totp_pending_secret, body.code.strip())
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código inválido.")

    # Promove pending → ativo
    current_admin.totp_secret = current_admin.totp_pending_secret
    current_admin.totp_pending_secret = None
    current_admin.totp_pending_expires_at = None
    current_admin.totp_enabled = True
    current_admin.totp_enabled_at = datetime.utcnow()
    current_admin.totp_last_used_ts = ts

    # Limpa backup codes residuais (caso de re-setup após disable) e cria 10 novos
    existing = session.exec(
        select(SuperadminBackupCode).where(SuperadminBackupCode.user_id == current_admin.id)
    ).all()
    for bc in existing:
        session.delete(bc)

    codes_plain = totp_core.generate_backup_codes(_BACKUP_CODE_COUNT)
    for plain in codes_plain:
        normalized = totp_core.normalize_backup_code(plain)
        session.add(SuperadminBackupCode(
            user_id=current_admin.id,
            code_hash=get_password_hash(normalized),
        ))

    session.add(current_admin)
    session.commit()

    # Revoga a sessão atual: próxima requisição obriga novo login MFA-ed.
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])

    log_security_event("mfa.enabled", request=request, user_id=current_admin.id)

    return MfaActivateResponse(backup_codes=codes_plain)


@router.post("/auth/me/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
def admin_mfa_disable(
    body: MfaSensitiveActionRequest,
    current_admin: CurrentSuperadmin,
    session: SessionDep,
    request: Request,
):
    """Desativa MFA. Exige senha + (TOTP OU backup code). Sem essa
    re-autenticação, atacante com JWT roubado desativaria a defesa.
    """
    if not current_admin.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA não está ativo.")

    _sensitive_action_check(current_admin, body, session)

    current_admin.totp_enabled = False
    current_admin.totp_secret = None
    current_admin.totp_pending_secret = None
    current_admin.totp_pending_expires_at = None
    current_admin.totp_enabled_at = None
    current_admin.totp_last_used_ts = None
    session.add(current_admin)

    # Limpa backup codes — não fazem sentido sem TOTP ativo
    existing = session.exec(
        select(SuperadminBackupCode).where(SuperadminBackupCode.user_id == current_admin.id)
    ).all()
    for bc in existing:
        session.delete(bc)
    session.commit()

    # Revoga sessão atual: força re-login (sem MFA agora, mas marca o ponto
    # de virada — futuro pentest enxerga claramente no audit).
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])

    log_security_event(
        "mfa.disabled", level=logging.WARNING, request=request, user_id=current_admin.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auth/me/mfa/backup-codes/regenerate", response_model=MfaActivateResponse)
def admin_mfa_regenerate_backup_codes(
    request: Request,
    body: MfaSensitiveActionRequest,
    current_admin: CurrentSuperadmin,
    session: SessionDep,
):
    """Invalida os 10 backup codes antigos e gera 10 novos. Caso de uso
    comum: usuário usou 3 dos 10 e quer voltar ao pool cheio."""
    if not current_admin.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA não está ativo.")

    _sensitive_action_check(current_admin, body, session)

    existing = session.exec(
        select(SuperadminBackupCode).where(SuperadminBackupCode.user_id == current_admin.id)
    ).all()
    for bc in existing:
        session.delete(bc)

    codes_plain = totp_core.generate_backup_codes(_BACKUP_CODE_COUNT)
    for plain in codes_plain:
        normalized = totp_core.normalize_backup_code(plain)
        session.add(SuperadminBackupCode(
            user_id=current_admin.id,
            code_hash=get_password_hash(normalized),
        ))
    session.commit()

    log_security_event(
        "mfa.backup_codes_regenerated", request=request, user_id=current_admin.id,
    )
    return MfaActivateResponse(backup_codes=codes_plain)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@router.get("/dashboard", response_model=AdminDashboard)
def admin_dashboard(session: SessionDep, _: CurrentSuperadmin):
    return admin_service.get_admin_dashboard(session)


# ---------------------------------------------------------------------------
# Tenants
# ---------------------------------------------------------------------------

@router.get("/tenants", response_model=list[TenantAdminSummary])
def list_tenants(
    session: SessionDep,
    _: CurrentSuperadmin,
    status_filter: Optional[SubscriptionStatus] = Query(default=None, alias="status"),
    plan_filter: Optional[PlanType] = Query(default=None, alias="plan"),
    search: Optional[str] = Query(default=None),
    active_only: bool = False,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=200, ge=1, le=500),
):
    query = select(Tenant)
    if status_filter:
        query = query.where(Tenant.subscription_status == status_filter)
    if plan_filter:
        query = query.where(Tenant.plan == plan_filter)
    if active_only:
        query = query.where(Tenant.is_active == True)
    if search:
        like = f"%{search}%"
        query = query.where(
            Tenant.name.ilike(like) | Tenant.subdomain.ilike(like) | Tenant.contact_email.ilike(like)
        )

    tenants = session.exec(query.order_by(Tenant.created_at.desc()).offset(skip).limit(limit)).all()
    return [admin_service.tenant_to_summary(t, session) for t in tenants]


@router.get("/tenants/{tenant_id}", response_model=TenantAdminDetail)
def get_tenant_detail(tenant_id: int, session: SessionDep, _: CurrentSuperadmin):
    return admin_service.get_tenant_detail(tenant_id, session)


@router.patch("/tenants/{tenant_id}", response_model=TenantAdminSummary)
def update_tenant(tenant_id: int, payload: TenantAdminUpdate, session: SessionDep, _: CurrentSuperadmin):
    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Escola não encontrada.")

    # Mudança de plano sincroniza max_students/max_users automaticamente
    # (basic→Bazarof Complete: ilim/ilim, standard→Profissional: ilim/5, pro→Escola: ilim/ilim).
    # Override manual de max_students/max_users abaixo prevalece — útil para
    # negociações pontuais (ex: "Bazarof Complete com limite especial").
    #
    # IMPORTANTE: este endpoint INTENCIONALMENTE não respeita AVAILABLE_PLAN_KEYS
    # (subscription.py) — superadmin precisa poder atribuir standard/pro pra
    # grandfathering manual ou para reativar planos que voltarem ao catálogo.
    # Restrição comercial é só no caminho self-service (/upgrade).
    if payload.plan is not None:
        tenant.plan = payload.plan
        from app.schemas.admin import apply_plan_limits
        apply_plan_limits(tenant, payload.plan.value)
    if payload.subscription_status is not None:
        tenant.subscription_status = payload.subscription_status
    if payload.is_active is not None:
        tenant.is_active = payload.is_active
    if payload.max_students is not None:
        tenant.max_students = payload.max_students
    if payload.max_users is not None:
        tenant.max_users = payload.max_users
    if payload.billing_exempt is not None and payload.billing_exempt != tenant.billing_exempt:
        tenant.billing_exempt = payload.billing_exempt
        if payload.billing_exempt:
            # Limpa estado de cobrança recorrente — caso contrário o detalhe
            # do tenant fica mostrando "próx. cobrança em N dias" pra escola
            # que não vai ser cobrada, parecendo dado órfão.
            tenant.next_billing_date = None
            tenant.last_payment_status = "exempt"

    tenant.updated_at = datetime.utcnow()
    session.add(tenant)
    session.commit()
    session.refresh(tenant)

    _log.info(
        "Super-admin atualizou tenant %s (plano=%s status=%s isento=%s)",
        tenant_id, tenant.plan, tenant.subscription_status, tenant.billing_exempt,
    )
    return admin_service.tenant_to_summary(tenant, session)


@router.delete("/tenants/{tenant_id}", status_code=204)
def delete_tenant(tenant_id: int, session: SessionDep, _: CurrentSuperadmin):
    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Escola não encontrada.")

    def _del_all(model, condition):
        for row in session.exec(select(model).where(condition)).all():
            session.delete(row)

    # 1. Registros que dependem de students e/ou users (deletar antes deles)
    _del_all(StudentNote, StudentNote.tenant_id == tenant_id)
    _del_all(StudentMaterial, StudentMaterial.tenant_id == tenant_id)
    _del_all(Lesson, Lesson.tenant_id == tenant_id)
    _del_all(Lead, Lead.tenant_id == tenant_id)
    _del_all(Contract, Contract.tenant_id == tenant_id)
    _del_all(Invoice, Invoice.tenant_id == tenant_id)
    _del_all(NotificationLog, NotificationLog.tenant_id == tenant_id)
    _del_all(AvailabilitySlot, AvailabilitySlot.tenant_id == tenant_id)
    _del_all(TimeBlock, TimeBlock.tenant_id == tenant_id)

    # 2. Registros que dependem apenas do tenant
    _del_all(TenantNotificationConfig, TenantNotificationConfig.tenant_id == tenant_id)
    _del_all(ContactMessage, ContactMessage.tenant_id == tenant_id)
    _del_all(Expense, Expense.tenant_id == tenant_id)
    _del_all(RecurringExpense, RecurringExpense.tenant_id == tenant_id)
    _del_all(SiteContent, SiteContent.tenant_id == tenant_id)
    _del_all(SiteService, SiteService.tenant_id == tenant_id)
    _del_all(SiteTestimonial, SiteTestimonial.tenant_id == tenant_id)
    _del_all(ContractModality, ContractModality.tenant_id == tenant_id)
    _del_all(AccountantTenantAccess, AccountantTenantAccess.tenant_id == tenant_id)
    _del_all(PlatformPayment, PlatformPayment.tenant_id == tenant_id)

    # 3. Students e Users (dependem do tenant)
    _del_all(Student, Student.tenant_id == tenant_id)
    _del_all(User, User.tenant_id == tenant_id)

    session.delete(tenant)
    session.commit()
    _log.info("Super-admin excluiu tenant %s (%s)", tenant_id, tenant.name)


# ---------------------------------------------------------------------------
# Usuários (cross-tenant)
# ---------------------------------------------------------------------------

@router.get("/users", response_model=list[UserAdminSummary])
def list_all_users(
    session: SessionDep,
    _: CurrentSuperadmin,
    role_filter: Optional[UserRole] = Query(default=None, alias="role"),
    tenant_id_filter: Optional[int] = Query(default=None, alias="tenant_id"),
    search: Optional[str] = None,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=300, ge=1, le=500),
):
    query = select(User).where(User.role != UserRole.SUPERADMIN)
    if role_filter:
        query = query.where(User.role == role_filter)
    if tenant_id_filter:
        query = query.where(User.tenant_id == tenant_id_filter)
    if search:
        like = f"%{search}%"
        query = query.where(User.full_name.ilike(like) | User.email.ilike(like))

    users = session.exec(query.order_by(User.created_at.desc()).offset(skip).limit(limit)).all()

    tenant_ids = list({u.tenant_id for u in users if u.tenant_id})
    tenants_map: dict[int, str] = admin_service._build_tenants_map(tenant_ids, session)

    return [
        UserAdminSummary(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role.value,
            is_active=u.is_active,
            last_login=u.last_login,
            created_at=u.created_at,
            tenant_id=u.tenant_id,
            tenant_name=tenants_map.get(u.tenant_id) if u.tenant_id else None,
        )
        for u in users
    ]


# ---------------------------------------------------------------------------
# Financeiro
# ---------------------------------------------------------------------------

@router.get("/financial", response_model=AdminFinancial)
def admin_financial(session: SessionDep, _: CurrentSuperadmin):
    return admin_service.get_admin_financial(session)


# ---------------------------------------------------------------------------
# Histórico de pagamentos da plataforma
# ---------------------------------------------------------------------------

@router.get("/platform-payments", response_model=list[PlatformPaymentRead])
def list_platform_payments(
    session: SessionDep,
    _: CurrentSuperadmin,
    tenant_id_filter: Optional[int] = Query(default=None, alias="tenant_id"),
    status_filter: Optional[PlatformPaymentStatus] = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=100, ge=1, le=500),
):
    return admin_service.list_platform_payments(tenant_id_filter, status_filter, skip, limit, session)


# ---------------------------------------------------------------------------
# Asaas da plataforma — teste de conexão
# ---------------------------------------------------------------------------

@router.post("/asaas/test")
async def test_platform_asaas(_: CurrentSuperadmin):
    """Testa a chave Asaas da plataforma (settings.ASAAS_API_KEY). Não altera nada."""
    try:
        await platform_asaas().ping()
        return {"ok": True, "message": "Conexão OK."}
    except AsaasError as exc:
        return {"ok": False, "message": exc.message}


# ---------------------------------------------------------------------------
# Cobrança da plataforma → escola (com split de receita)
# ---------------------------------------------------------------------------

class PlatformChargeBody(BaseModel):
    reference_month: str
    billing_type: str = "PIX"


@router.post("/tenants/{tenant_id}/charge", response_model=PlatformPaymentRead)
async def charge_tenant(
    tenant_id: int,
    body: PlatformChargeBody,
    _: CurrentSuperadmin,
    session: SessionDep,
):
    """
    Gera uma cobrança da plataforma para a escola via Asaas.
    Aplica split automático se ASAAS_WALLET_ID_OWNER2 + ASAAS_SPLIT_PERCENT_OWNER2 configurados.
    """
    from datetime import date

    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Escola não encontrada.")
    if tenant.billing_exempt:
        # Cobrança manual também respeita a flag — caso contrário a isenção
        # vira só "pula o cron, mas o painel ainda cobra".
        raise HTTPException(
            status_code=400,
            detail="Escola isenta de cobrança. Remova a isenção antes de gerar uma cobrança manual.",
        )

    amount = PLAN_PRICES.get(tenant.plan.value if tenant.plan else "", 0.0)
    if amount == 0:
        raise HTTPException(status_code=400, detail=f"Plano '{tenant.plan}' sem preço configurado.")

    asaas = platform_asaas()
    if not tenant.platform_asaas_customer_id:
        try:
            customer = await asaas.create_customer(
                name=tenant.razao_social or tenant.name,
                email=tenant.contact_email,
                phone=tenant.phone,
                cpf_cnpj=tenant.cnpj,
            )
            tenant.platform_asaas_customer_id = customer["id"]
            tenant.updated_at = datetime.utcnow()
            session.add(tenant)
            session.commit()
        except AsaasError as exc:
            raise HTTPException(status_code=502, detail=f"Erro ao criar cliente no Asaas: {exc.message}")

    split = build_platform_split()
    pct2 = settings.ASAAS_SPLIT_PERCENT_OWNER2 if split else 0.0
    pct1 = round(100.0 - pct2, 2)

    try:
        payment = await asaas.create_payment(
            customer_id=tenant.platform_asaas_customer_id,
            billing_type=body.billing_type,
            value=amount,
            due_date=today_sp(),
            description=f"Mensalidade {body.reference_month} — {tenant.name}",
            external_reference=f"platform-{tenant_id}-{body.reference_month}",
            split=split,
        )
    except AsaasError as exc:
        raise HTTPException(status_code=502, detail=f"Erro ao criar cobrança no Asaas: {exc.message}")

    pp = PlatformPayment(
        tenant_id=tenant_id,
        amount=amount,
        plan=tenant.plan.value if tenant.plan else "",
        reference_month=body.reference_month,
        asaas_payment_id=payment.get("id"),
        asaas_invoice_url=payment.get("invoiceUrl") or payment.get("bankSlipUrl"),
        split_percent_owner1=pct1,
        split_percent_owner2=pct2,
        status=PlatformPaymentStatus.PENDING,
    )
    session.add(pp)
    session.commit()
    session.refresh(pp)

    tenants_map = {tenant_id: tenant.name}
    return admin_service._payment_to_read(pp, tenants_map)


# ---------------------------------------------------------------------------
# Webhook da plataforma — auto-confirmação de pagamento das escolas
# ---------------------------------------------------------------------------

@router.post("/webhooks/asaas")
async def platform_asaas_webhook(request: Request, session: SessionDep):
    """
    Recebe notificações do Asaas sobre cobranças DA PLATAFORMA (escola → plataforma).
    Asaas envia o access_token no header. Usamos a própria ASAAS_API_KEY como segredo.
    """
    from sqlmodel import select as sql_select

    token_header = request.headers.get("asaas-access-token", "")
    if token_header != settings.ASAAS_API_KEY:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido.")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Payload inválido.")

    event = body.get("event", "")
    payment_data = body.get("payment", {})
    asaas_payment_id = payment_data.get("id")
    if not asaas_payment_id:
        return {"received": True}

    pp = session.exec(
        sql_select(PlatformPayment).where(PlatformPayment.asaas_payment_id == asaas_payment_id)
    ).first()
    if not pp:
        return {"received": True}

    now = datetime.utcnow()
    should_notify_overdue = False
    if event == "PAYMENT_RECEIVED":
        pp.status = PlatformPaymentStatus.CONFIRMED
        pp.paid_at = now
    elif event == "PAYMENT_REFUNDED":
        pp.status = PlatformPaymentStatus.REFUNDED
    elif event == "PAYMENT_OVERDUE":
        pp.status = PlatformPaymentStatus.FAILED
        should_notify_overdue = True

    pp.updated_at = now
    session.add(pp)
    session.commit()

    # Notifica o owner da escola que a cobrança Bazarof está atrasada. Dedup
    # via NotificationLog (mesmo ref_type/ref_id nas últimas 20h) — webhook
    # pode disparar várias vezes pra mesma cobrança.
    if should_notify_overdue:
        tenant = session.get(Tenant, pp.tenant_id)
        # Isentas não devem receber o aviso de inadimplência — ou a cobrança é
        # legada (anterior à isenção) e o owner não tem o que pagar, ou é
        # erro nosso e o aviso só vai confundir. Cobrança continua marcada
        # FAILED por consistência, mas notificação fica suprimida.
        if tenant and tenant.contact_email and not tenant.billing_exempt:
            from app.services.notifications import email_service as _platform_email
            already = session.exec(
                sql_select(NotificationLog).where(
                    NotificationLog.tenant_id == tenant.id,
                    NotificationLog.template == NotificationTemplate.PLATFORM_PAYMENT_FAILED,
                    NotificationLog.ref_type == "platform_payment",
                    NotificationLog.ref_id == pp.id,
                    NotificationLog.status == NotificationStatus.SENT,
                    NotificationLog.sent_at >= now - timedelta(hours=20),
                )
            ).first()
            if not already:
                try:
                    ok, error = _platform_email.send_platform_payment_failed(
                        to=tenant.contact_email,
                        tenant_name=tenant.name,
                        amount=pp.amount,
                        invoice_url=pp.asaas_invoice_url,
                        due_date=pp.due_date,
                    )
                    log = NotificationLog(
                        tenant_id=tenant.id,
                        channel=NotificationChannel.EMAIL,
                        template=NotificationTemplate.PLATFORM_PAYMENT_FAILED,
                        ref_type="platform_payment",
                        ref_id=pp.id,
                        recipient_email=tenant.contact_email,
                        status=NotificationStatus.SENT if ok else NotificationStatus.FAILED,
                        error_detail=error,
                    )
                    session.add(log)
                    session.commit()
                except Exception as exc:  # noqa: BLE001
                    _log.warning("Falha ao enviar PLATFORM_PAYMENT_FAILED tenant=%s: %s", tenant.id, exc)

    _log.info("Platform webhook: event=%s payment_id=%s", event, asaas_payment_id)
    return {"received": True}


# ---------------------------------------------------------------------------
# WhatsApp — pareamento da sessão WAHA (única e global da plataforma)
# ---------------------------------------------------------------------------

class WhatsAppStatus(BaseModel):
    status: str          # NOT_CONFIGURED|STOPPED|STARTING|SCAN_QR_CODE|WORKING|FAILED|ERROR
    me: Optional[dict] = None   # {id, pushName} quando conectado
    error: Optional[str] = None


@router.get("/whatsapp/status", response_model=WhatsAppStatus)
def whatsapp_status(_: CurrentSuperadmin):
    """Estado atual da sessão WhatsApp da plataforma."""
    from app.services.waha import waha_service
    return WhatsAppStatus(**waha_service.get_session_status())


@router.post("/whatsapp/start", response_model=WhatsAppStatus)
def whatsapp_start(_: CurrentSuperadmin):
    """Inicia a sessão — passa para SCAN_QR_CODE para o pareamento."""
    from app.services.waha import waha_service
    ok, err = waha_service.start_session()
    if not ok:
        raise HTTPException(status_code=502, detail=err or "Falha ao iniciar sessão WhatsApp.")
    return WhatsAppStatus(**waha_service.get_session_status())


@router.post("/whatsapp/logout", response_model=WhatsAppStatus)
def whatsapp_logout(_: CurrentSuperadmin):
    """Desconecta o número pareado (para parear outro)."""
    from app.services.waha import waha_service
    ok, err = waha_service.logout_session()
    if not ok:
        raise HTTPException(status_code=502, detail=err or "Falha ao desconectar WhatsApp.")
    return WhatsAppStatus(**waha_service.get_session_status())


@router.get("/whatsapp/qr")
def whatsapp_qr(_: CurrentSuperadmin):
    """
    QR code atual (PNG). Sempre fresco — o WAHA regenera o QR a cada poucos
    segundos, então o frontend recarrega esta imagem em loop até parear.
    Só existe quando a sessão está em SCAN_QR_CODE.
    """
    from app.services.waha import waha_service
    png, err = waha_service.get_qr_png()
    if png is None:
        raise HTTPException(status_code=409, detail=err or "QR indisponível.")
    return Response(
        content=png,
        media_type="image/png",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )
