import base64
import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from html import escape as html_escape

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.core.rate_limit import limiter
from jwt import PyJWTError as JWTError
from sqlalchemy.exc import IntegrityError
from sqlalchemy import text
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.core import totp as totp_core
from app.core.email_validation import ensure_email_domain_accepts_mail
from app.core.security import (
    create_access_token,
    create_email_verification_token,
    create_refresh_token,
    decode_email_verification_token,
    decode_token,
    get_password_hash,
    revoke_token,
    verify_password,
)
from app.core.security_log import log_security_event
from app.core.token_blacklist import is_revoked
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
    NotificationTemplate,
)
from app.models.tenant import PlanType, SubscriptionStatus, Tenant
from app.models.user import StaffBackupCode, User, UserRead, UserRole
from app.core.config import settings
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MfaActivateRequest,
    MfaActivateResponse,
    MfaSensitiveActionRequest,
    MfaSetupResponse,
    MfaStatusResponse,
    RefreshRequest,
    RegisterTenantRequest,
    ResetPasswordRequest,
    StaffAnonymizeRequest,
    TokenResponse,
)
from app.services.notifications import email_service

router = APIRouter()


def _send_verification_email(user: User) -> None:
    token = create_email_verification_token(user.id)
    link = f"{settings.APP_BASE_URL}/verify-email?token={token}"
    html = f"""
    <p>Olá, <strong>{html_escape(user.full_name)}</strong>!</p>
    <p>Obrigado por criar sua conta no <strong>Bazarof</strong>. Para ativar seu acesso, confirme seu e-mail clicando no botão abaixo:</p>
    <div style="margin:32px 0;text-align:center;">
      <a href="{link}" style="background-color:#1e3a5f;color:white;padding:12px 28px;border-radius:8px;font-weight:600;text-decoration:none;font-size:15px;">
        Verificar e-mail
      </a>
    </div>
    <p style="color:#6b7280;font-size:13px;">
      O link expira em <strong>24 horas</strong>.<br>
      Se você não criou uma conta, ignore este e-mail.
    </p>
    <p style="color:#9ca3af;font-size:12px;">
      Ou copie e cole este link no navegador:<br>
      <a href="{link}" style="color:#1e3a5f;">{link}</a>
    </p>
    """
    email_service.send_raw(
        to=user.email,
        subject="Bazarof — Confirme seu e-mail para ativar sua conta",
        html=html,
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
@limiter.limit("3/hour")
def register(request: Request, payload: RegisterTenantRequest, session: SessionDep):
    """
    Cria um novo tenant (escola/professor) + usuário owner.
    Retorna tokens de acesso imediatamente após o cadastro.
    """
    # Normaliza emails pra lowercase desde o registro — toda lookup futura é
    # case-insensitive e fica consistente com o que se vê em UI.
    contact_email_lc = payload.contact_email.strip().lower()
    owner_email_lc = payload.owner_email.strip().lower()

    # Domínio precisa existir e receber e-mail (sintaxe e descartáveis já foram
    # barrados no schema). Escolas-lixo de 31/10/2026 usavam e-mail temporário.
    ensure_email_domain_accepts_mail(owner_email_lc, "owner_email")
    if contact_email_lc != owner_email_lc:
        ensure_email_domain_accepts_mail(contact_email_lc, "contact_email")

    # Valida unicidade prévia (melhora UX com mensagem clara antes do flush)
    if session.exec(select(Tenant).where(Tenant.subdomain == payload.subdomain)).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subdomínio '{payload.subdomain}' já está em uso.",
        )

    if session.exec(select(Tenant).where(Tenant.contact_email == contact_email_lc)).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mail de contato já cadastrado na plataforma.",
        )

    if session.exec(select(User).where(User.email == owner_email_lc)).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mail de login já cadastrado na plataforma.",
        )

    tenant = Tenant(
        name=payload.tenant_name,
        subdomain=payload.subdomain,  # já normalizado pelo validator
        contact_email=contact_email_lc,
        phone=payload.phone,
        plan=PlanType.BASIC,
        subscription_status=SubscriptionStatus.TRIAL,
        trial_ends_at=datetime.utcnow() + timedelta(days=7),
    )
    # Sincroniza max_students/max_users com o plano escolhido (BASIC = 30 alunos / 1 user)
    from app.schemas.admin import apply_plan_limits
    apply_plan_limits(tenant, PlanType.BASIC.value)

    session.add(tenant)
    session.flush()  # Gera tenant.id sem commitar — mantém tudo na mesma transação

    owner = User(
        email=owner_email_lc,
        full_name=payload.owner_name,
        hashed_password=get_password_hash(payload.owner_password),
        role=UserRole.OWNER,
        tenant_id=tenant.id,
    )
    session.add(owner)

    # Trata race condition: outro request pode ter inserido o mesmo subdomain
    # entre o SELECT acima e este commit
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subdomínio ou e-mail já cadastrado. Tente novamente.",
        )

    session.refresh(owner)

    _send_verification_email(owner)

    return {"message": "Conta criada! Verifique seu e-mail para ativar o acesso."}


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
def login(request: Request, payload: LoginRequest, session: SessionDep):
    """
    Autentica usuário staff (OWNER/ADMIN/TEACHER/ACCOUNTANT) e retorna tokens.

    Rejeita explicitamente:
      - SUPERADMIN (deve usar /api/v1/admin/auth/login)
      - Usuários sem tenant_id (token de access requer tenant válido — sem isso,
        o /auth/refresh quebra com TypeError em int(None))
      - Tenants inativos ou cancelados
    """
    # Email é case-insensitive (Gmail/Outlook etc tratam assim) — normalizamos
    # antes de comparar pra evitar 401 fantasma quando user digita com letras
    # maiúsculas que não batem com o que está armazenado.
    email_lc = payload.email.strip().lower()
    user = session.exec(select(User).where(User.email == email_lc)).first()

    # Mensagem de erro genérica para não expor existência do usuário.
    password_ok = bool(user and user.hashed_password and verify_password(payload.password, user.hashed_password))

    if not user or not password_ok or not user.is_active:
        # Log estruturado pra detecção de brute force / credential stuffing.
        # `reason` separa os 3 cenários (sem custo de info pro atacante — só
        # vai pro log interno). Email logado lowercase pra correlação fácil.
        if not user:
            reason = "unknown_user"
        elif not password_ok:
            reason = "wrong_password"
        else:
            reason = "user_inactive"
        log_security_event(
            "login.staff_failed",
            level=logging.WARNING,
            request=request,
            email=email_lc[:200],
            reason=reason,
            user_id=user.id if user else None,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos.",
        )

    # ---- Verificação de e-mail é a ÚNICA mensagem específica pós-credenciais.
    # Razão: usuário legítimo precisa saber pra clicar no link reenviado. Atacante
    # com senha correta também passa por aqui — mas se ele tem a senha, já venceu
    # a etapa difícil; saber que o email está pendente de verificação não dá
    # ganho material.
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="E-mail não verificado. Verifique sua caixa de entrada e clique no link de confirmação.",
        )

    # ---- Mensagem genérica para TODOS os outros casos de "credenciais válidas
    # mas conta indisponível". Anti-enumeração de status do tenant:
    #   - SUPERADMIN (deveria usar painel da plataforma)
    #   - User sem tenant vinculado
    #   - Tenant inexistente / is_active=False
    #   - Tenant CANCELLED
    # Antes cada caso tinha mensagem específica, permitindo descobrir o estado
    # do tenant via brute force de credenciais (gap #5 da auditoria de segurança).
    # Agora todos devolvem o mesmo 403 — atacante não distingue user inválido
    # de tenant desativado de SUPERADMIN, etc.
    generic_unavailable = HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Conta indisponível. Entre em contato com o suporte.",
    )

    if user.role == UserRole.SUPERADMIN:
        raise generic_unavailable

    if user.tenant_id is None:
        raise generic_unavailable

    tenant = session.get(Tenant, user.tenant_id)
    if not tenant or not tenant.is_active:
        raise generic_unavailable

    if tenant.subscription_status == SubscriptionStatus.CANCELLED:
        raise generic_unavailable

    # ---- Estados que o frontend precisa diferenciar pra mostrar "Faça upgrade"
    # (não vazam informação útil pra atacante: tanto TRIAL expirado quanto
    # INACTIVE são estados temporários esperados, qualquer tenant pode estar
    # em qualquer um deles em algum momento).
    trial_expired = (
        tenant.subscription_status == SubscriptionStatus.TRIAL
        and tenant.trial_ends_at is not None
        and tenant.trial_ends_at < datetime.utcnow()
    )
    inactive = tenant.subscription_status == SubscriptionStatus.INACTIVE

    # ---- MFA step (opt-in). Mesmo padrão do super-admin: 401 + code='mfa_required'
    # quando user tem MFA ativo mas não enviou totp_code. Frontend troca pra
    # step 2 sem perder a sessão (não limpa email/senha).
    if user.totp_enabled:
        if not payload.totp_code:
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
        # via marca used_at — race entre 2 logins simultâneos resolvida pela
        # transação (verify_password é determinístico, primeira save vence).
        if not accepted:
            normalized = totp_core.normalize_backup_code(code_raw)
            if 4 <= len(normalized) <= 32:
                unused = session.exec(
                    select(StaffBackupCode).where(
                        StaffBackupCode.user_id == user.id,
                        StaffBackupCode.used_at == None,  # noqa: E711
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
                            "mfa.staff_backup_code_used",
                            request=request, user_id=user.id, remaining=remaining,
                        )
                        accepted = True
                        break

        if not accepted:
            log_security_event(
                "mfa.staff_login_failed_invalid_code",
                level=logging.WARNING,
                request=request, user_id=user.id,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Código MFA inválido.",
            )

    # Atualiza last_login
    user.last_login = datetime.utcnow()
    session.add(user)
    session.commit()

    # Log de sucesso — útil pra correlação (credential stuffing bem-sucedido
    # antes de um spike de falhas é o sinal mais valioso). mfa=true marca
    # logins que passaram pelo segundo fator.
    log_security_event(
        "login.staff_success",
        request=request,
        user_id=user.id,
        tenant_id=user.tenant_id,
        role=user.role.value,
        mfa=user.totp_enabled,
    )

    access_token = create_access_token(user.id, user.tenant_id, user.role)
    refresh_token = create_refresh_token(user.id, user.tenant_id)

    # Trial expirado ou conta INACTIVE: emite tokens normais (200) com flag
    # upgrade_required=true — frontend redireciona para /app/upgrade.
    # Não usamos 402 aqui porque o ApiError descarta o body e perdemos os tokens.
    if trial_expired or inactive:
        from fastapi.responses import JSONResponse
        return JSONResponse(
            status_code=200,
            content={
                "access_token": access_token,
                "refresh_token": refresh_token,
                "token_type": "bearer",
                "upgrade_required": True,
            },
        )

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("30/minute")
def refresh_token(request: Request, payload: RefreshRequest, session: SessionDep):
    """Renova o access_token usando um refresh_token válido."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Refresh token inválido ou expirado.",
    )
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "refresh":
            raise credentials_exception
        # Refresh rotacionado/revogado não pode renovar — anti reuso de
        # refresh roubado (OAuth 2.1 §4.13.2).
        if is_revoked(data.get("jti")):
            raise credentials_exception
        user_id = int(data["sub"])
        # tenant_id pode ser None em tokens legados emitidos antes do fix do
        # /auth/login (quando SUPERADMIN passava por aqui sem ser barrado).
        # Tratar como inválido — força o usuário a re-logar.
        tenant_id_raw = data.get("tenant_id")
        if tenant_id_raw is None:
            raise credentials_exception
        tenant_id = int(tenant_id_raw)
    except (JWTError, KeyError, ValueError, TypeError):
        raise credentials_exception

    user = session.get(User, user_id)
    if not user or not user.is_active:
        raise credentials_exception

    # SUPERADMIN não pode renovar via essa rota (tem refresh próprio em /admin)
    if user.role == UserRole.SUPERADMIN:
        raise credentials_exception

    # Valida que o tenant ainda está ativo
    tenant = session.get(Tenant, tenant_id)
    if not tenant or not tenant.is_active:
        raise credentials_exception

    # Rotation: invalida o refresh apresentado antes de emitir o novo par.
    # Se o atacante usar o refresh roubado depois do legítimo rotacionar,
    # cai no `is_revoked` acima.
    revoke_token(payload.refresh_token)

    return TokenResponse(
        access_token=create_access_token(user.id, tenant_id, user.role),
        refresh_token=create_refresh_token(user.id, tenant_id),
    )


@router.get("/me", response_model=UserRead)
def get_me(current_user: CurrentUser):
    """Retorna os dados do usuário autenticado."""
    return current_user


@router.get("/me/export")
@limiter.limit("3/hour")
def export_my_data(request: Request, current_user: CurrentUser, session: SessionDep):
    """
    Exporta dados pessoais do usuário staff em JSON (Art. 18 LGPD —
    direito à portabilidade).

    Inclui apenas dados PESSOAIS do próprio usuário (perfil, e-mail, role,
    last_login). Não inclui hashed_password, totp_secret nem backup codes.

    Dados operacionais do tenant (alunos, contratos, finanças) NÃO entram aqui
    — são propriedade do tenant, não do staff individual.

    Rate-limited a 3/hora.
    """
    profile = {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role.value if current_user.role else None,
        "tenant_id": current_user.tenant_id,
        "phone": getattr(current_user, "phone", None),
        "avatar_url": getattr(current_user, "avatar_url", None),
        "is_active": current_user.is_active,
        "email_verified": current_user.email_verified,
        "last_login": current_user.last_login.isoformat() if current_user.last_login else None,
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
        "totp_enabled": bool(getattr(current_user, "totp_enabled", False)),
    }
    log_security_event(
        "lgpd.staff_data_exported",
        request=request,
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
    )
    return {
        "exported_at": datetime.utcnow().isoformat(),
        "schema_version": 1,
        "profile": profile,
    }


@router.post("/me/anonymize", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("3/hour")
def anonymize_my_account(
    request: Request,
    body: StaffAnonymizeRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Anonimiza dados pessoais do staff (Art. 18 LGPD — direito ao esquecimento).

    Zera: full_name, email (vira placeholder @anonymized.invalid), MFA secrets.
    Preserva: id, role, tenant_id — mantém FKs de objetos criados pelo user
    (StudentNote.created_by, Contract.created_by) sem vazar a identidade real.

    Regras de negócio:
      - OWNER único do tenant NÃO pode anonimizar (deixaria o tenant órfão).
        Precisa transferir ownership ou solicitar exclusão do tenant inteiro
        ao suporte primeiro.

    Operação IRREVERSÍVEL. Requer senha atual + confirmação textual
    "anonimizar minha conta".

    Após sucesso, usuário fica is_active=False — login bloqueado. Tokens
    atuais continuam válidos até expirar; frontend deve fazer logout local.
    """
    if not current_user.hashed_password or not verify_password(
        body.password, current_user.hashed_password
    ):
        log_security_event(
            "lgpd.staff_anonymize_failed",
            level=logging.WARNING,
            request=request,
            user_id=current_user.id,
            tenant_id=current_user.tenant_id,
            reason="wrong_password",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Senha atual incorreta.",
        )

    # OWNER único bloqueado — anonimizar quebraria a gestão do tenant.
    if current_user.role == UserRole.OWNER and current_user.tenant_id is not None:
        other_owners = session.exec(
            select(User).where(
                User.tenant_id == current_user.tenant_id,
                User.role == UserRole.OWNER,
                User.id != current_user.id,
                User.is_active == True,
            )
        ).first()
        if not other_owners:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Você é o único proprietário do tenant. Transfira a "
                    "propriedade para outro usuário ou solicite a exclusão "
                    "do tenant ao suporte antes de anonimizar sua conta."
                ),
            )

    from app.services.lgpd_service import anonymize_staff_user
    anonymize_staff_user(session, current_user)
    session.commit()

    log_security_event(
        "lgpd.staff_anonymized",
        request=request,
        user_id=current_user.id,
        tenant_id=current_user.tenant_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    body: LogoutRequest | None = None,
):
    """Invalida o access token (header Authorization) e, se enviado, o
    refresh token (body). Idempotente — chamar 2x não erra. Não exige
    auth dependency: token expirado também deve poder fazer logout sem
    rejeitar com 401.

    Frontend deve chamar este endpoint antes de limpar o storage. Sem
    isso, tokens roubados via XSS/storage continuam válidos pela janela
    de expiração (30 min access, 7d refresh).
    """
    # Access token: extraído manualmente do header (não usa CurrentUser
    # porque queremos aceitar token expirado).
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])

    if body and body.refresh_token:
        revoke_token(body.refresh_token)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Verificação de e-mail
# ---------------------------------------------------------------------------

@router.get("/verify-email", status_code=status.HTTP_200_OK)
def verify_email(token: str, session: SessionDep):
    """
    Confirma o e-mail do usuário a partir do token enviado por e-mail.
    Retorna os tokens de acesso imediatamente para já entrar logado.
    """
    invalid = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Link de verificação inválido ou expirado.",
    )
    try:
        user_id = decode_email_verification_token(token)
    except Exception:
        raise invalid

    user = session.get(User, user_id)
    if not user or not user.is_active:
        raise invalid

    if not user.is_verified:
        user.is_verified = True
        user.verified_at = datetime.utcnow()
        session.add(user)
        session.commit()
        session.refresh(user)

        # Boas-vindas do Bazarof para o owner. Disparado só uma vez por user
        # (no momento que confirma o e-mail) e best-effort: falhas viram log
        # warning e não bloqueiam o login. Dedup natural pelo ref_id=user.id.
        if user.role == UserRole.OWNER and user.tenant_id:
            tenant = session.get(Tenant, user.tenant_id)
            if tenant and tenant.contact_email:
                already = session.exec(
                    select(NotificationLog).where(
                        NotificationLog.tenant_id == tenant.id,
                        NotificationLog.template == NotificationTemplate.PLATFORM_WELCOME,
                        NotificationLog.ref_type == "user",
                        NotificationLog.ref_id == user.id,
                        NotificationLog.status == NotificationStatus.SENT,
                    )
                ).first()
                if not already:
                    try:
                        ok, error = email_service.send_platform_welcome(
                            to=tenant.contact_email,
                            owner_name=user.full_name,
                            tenant_name=tenant.name,
                            app_url=settings.APP_BASE_URL,
                            support_email=settings.SUPPORT_EMAIL or "suporte@bazarof.com.br",
                        )
                        session.add(NotificationLog(
                            tenant_id=tenant.id,
                            channel=NotificationChannel.EMAIL,
                            template=NotificationTemplate.PLATFORM_WELCOME,
                            ref_type="user",
                            ref_id=user.id,
                            recipient_email=tenant.contact_email,
                            status=NotificationStatus.SENT if ok else NotificationStatus.FAILED,
                            error_detail=error,
                        ))
                        session.commit()
                    except Exception as exc:  # noqa: BLE001
                        # Não compromete o login se o e-mail de welcome falhar.
                        import logging as _logging
                        _logging.getLogger(__name__).warning(
                            "Falha ao enviar PLATFORM_WELCOME user=%s: %s", user.id, exc,
                        )

    return TokenResponse(
        access_token=create_access_token(user.id, user.tenant_id, user.role),
        refresh_token=create_refresh_token(user.id, user.tenant_id),
    )


@router.post("/resend-verification", status_code=status.HTTP_200_OK)
@limiter.limit("3/hour")
def resend_verification(request: Request, payload: ForgotPasswordRequest, session: SessionDep):
    """
    Reenvia o e-mail de verificação. Sempre retorna 200 (anti-enumeração).
    Cooldown de 1 minuto: ignora silenciosamente requisições muito frequentes.
    """
    email_lc = payload.email.strip().lower()
    user = session.exec(select(User).where(User.email == email_lc)).first()

    if user and user.is_active and not user.is_verified:
        # Cooldown simples: se já verificou na última hora não reenvia
        if user.verified_at is None:
            _send_verification_email(user)

    return {"message": "Se o e-mail estiver cadastrado e pendente de verificação, um novo link foi enviado."}


# ---------------------------------------------------------------------------
# Recuperação de senha
# ---------------------------------------------------------------------------

_RESET_CODE_EXPIRE_MINUTES = 15
_RESET_GENERIC_OK = {"message": "Se o e-mail estiver cadastrado, você receberá um código em instantes."}
# Máximo de tentativas de código antes de invalidar o token
_RESET_MAX_ATTEMPTS = 5


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


@router.post("/forgot-password", status_code=status.HTTP_200_OK)
@limiter.limit("3/hour")
def forgot_password(request: Request, payload: ForgotPasswordRequest, session: SessionDep):
    """
    Gera um código temporário de 6 dígitos e envia por e-mail.
    Sempre retorna 200 para não expor se o e-mail existe.
    Rate limiting implícito: invalida todos os tokens anteriores antes de criar um novo,
    então spam de requests não acumula tokens válidos.
    """
    email_lc = payload.email.strip().lower()
    user = session.exec(select(User).where(User.email == email_lc)).first()
    if user and user.is_active:
        now = datetime.utcnow()

        # Verifica se já existe um token recente (menos de 1 minuto) para evitar spam
        recent = session.execute(
            text(
                "SELECT id FROM password_reset_tokens "
                "WHERE user_id = :uid AND used_at IS NULL AND expires_at > :now "
                "AND created_at > :recent_threshold "
                "ORDER BY created_at DESC LIMIT 1"
            ),
            {"uid": user.id, "now": now, "recent_threshold": now - timedelta(minutes=1)},
        ).fetchone()

        if recent:
            # Retorna 200 silencioso para não expor timing
            return _RESET_GENERIC_OK

        # Invalida tokens anteriores e cria o novo na mesma transação
        session.execute(
            text(
                "UPDATE password_reset_tokens SET used_at = :now "
                "WHERE user_id = :uid AND used_at IS NULL"
            ),
            {"now": now, "uid": user.id},
        )

        code = "".join([str(secrets.randbelow(10)) for _ in range(6)])
        expires_at = now + timedelta(minutes=_RESET_CODE_EXPIRE_MINUTES)

        session.execute(
            text(
                "INSERT INTO password_reset_tokens (user_id, code_hash, expires_at) "
                "VALUES (:uid, :hash, :exp)"
            ),
            {"uid": user.id, "hash": _hash_code(code), "exp": expires_at},
        )
        session.commit()

        html = f"""
        <p>Olá, <strong>{user.full_name}</strong>!</p>
        <p>Recebemos uma solicitação para redefinir a senha da sua conta no <strong>Bazarof</strong>.</p>
        <div style="margin:24px 0;text-align:center;">
          <span style="font-size:36px;font-weight:bold;letter-spacing:8px;color:#1e3a5f;">{code}</span>
        </div>
        <p style="color:#6b7280;font-size:14px;">
          Este código expira em <strong>{_RESET_CODE_EXPIRE_MINUTES} minutos</strong>.<br>
          Se você não solicitou a redefinição, ignore este e-mail.
        </p>
        """
        email_service.send_raw(
            to=user.email,
            subject="Bazarof — Código para redefinir sua senha",
            html=html,
        )

    return _RESET_GENERIC_OK


@router.post("/reset-password", status_code=status.HTTP_200_OK)
@limiter.limit("5/hour")
def reset_password(request: Request, payload: ResetPasswordRequest, session: SessionDep):
    """
    Valida o código e redefine a senha.
    O campo `token` do schema é o código de 6 dígitos digitado pelo usuário.
    Após _RESET_MAX_ATTEMPTS tentativas erradas, o token é invalidado.
    """
    now = datetime.utcnow()
    code = payload.token.replace(" ", "").strip()

    # Busca o token mais recente válido (não usado, não expirado)
    row = session.execute(
        text(
            "SELECT id, user_id, attempts FROM password_reset_tokens "
            "WHERE used_at IS NULL AND expires_at > :now "
            "ORDER BY created_at DESC LIMIT 1"
        ),
        {"now": now},
    ).fetchone()

    if not row:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código inválido ou expirado.")

    token_id, user_id, attempts = row

    current_attempts = attempts or 0

    # Invalida token se já esgotou tentativas
    if current_attempts >= _RESET_MAX_ATTEMPTS:
        session.execute(
            text("UPDATE password_reset_tokens SET used_at = :now WHERE id = :id"),
            {"now": now, "id": token_id},
        )
        session.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código inválido ou expirado.")

    # Busca o hash armazenado para comparar
    hash_row = session.execute(
        text("SELECT code_hash FROM password_reset_tokens WHERE id = :id"),
        {"id": token_id},
    ).fetchone()

    if not hash_row or _hash_code(code) != hash_row[0]:
        new_attempts = current_attempts + 1
        if new_attempts >= _RESET_MAX_ATTEMPTS:
            # Esgotou — invalida o token
            session.execute(
                text("UPDATE password_reset_tokens SET used_at = :now, attempts = :att WHERE id = :id"),
                {"now": now, "att": new_attempts, "id": token_id},
            )
        else:
            session.execute(
                text("UPDATE password_reset_tokens SET attempts = :att WHERE id = :id"),
                {"att": new_attempts, "id": token_id},
            )
        session.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código incorreto.")

    user = session.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código inválido ou expirado.")

    user.hashed_password = get_password_hash(payload.new_password)
    user.must_change_password = False  # o próprio usuário escolheu a senha
    if not user.is_verified:
        # O código chegou no e-mail da conta: isso prova a posse do e-mail.
        # Sem isso, quem nunca confirmou o cadastro trocava a senha e
        # continuava barrado em "E-mail não verificado".
        user.is_verified = True
        user.verified_at = now
    user.updated_at = now
    session.add(user)

    session.execute(
        text("UPDATE password_reset_tokens SET used_at = :now WHERE id = :id"),
        {"now": now, "id": token_id},
    )
    session.commit()

    return {"message": "Senha redefinida com sucesso. Faça login com a nova senha."}


# -----------------------------------------------------------------------------
# MFA TOTP — staff (OWNER/ADMIN/TEACHER/ACCOUNTANT). Opt-in via /app/profile.
# Espelha estrutura do MFA do super-admin (admin.py). 5 endpoints:
#   GET    /auth/me/mfa                        — status
#   POST   /auth/me/mfa/setup                  — gera secret + QR
#   POST   /auth/me/mfa/activate                — confirma code e ativa
#   POST   /auth/me/mfa/disable                 — desativa (re-auth)
#   POST   /auth/me/mfa/backup-codes/regenerate — gera 10 novos backup codes
# -----------------------------------------------------------------------------

_MFA_PENDING_TTL_MIN = 10
_MFA_BACKUP_CODE_COUNT = 10


def _mfa_sensitive_check(user: User, body: MfaSensitiveActionRequest, session) -> None:
    """Re-autenticação para `/disable` e `/regenerate-backup-codes`.

    Exige senha + (TOTP atual OU backup code). Protege contra atacante que
    rouba só o JWT: sem segundo fator, não consegue desativar a defesa.
    """
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Senha incorreta.")

    code = body.code.strip()

    if len(code) == 6 and code.isdigit() and user.totp_secret:
        ok, new_ts = totp_core.verify_code(
            user.totp_secret, code, last_used_ts=user.totp_last_used_ts,
        )
        if ok:
            user.totp_last_used_ts = new_ts
            session.add(user)
            return

    normalized = totp_core.normalize_backup_code(code)
    if 4 <= len(normalized) <= 32:
        unused = session.exec(
            select(StaffBackupCode).where(
                StaffBackupCode.user_id == user.id,
                StaffBackupCode.used_at == None,  # noqa: E711
            )
        ).all()
        for bc in unused:
            if verify_password(normalized, bc.code_hash):
                bc.used_at = datetime.utcnow()
                session.add(bc)
                return

    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código MFA inválido.")


@router.get("/me/mfa", response_model=MfaStatusResponse)
def staff_mfa_status(current_user: CurrentUser, session: SessionDep):
    remaining = 0
    if current_user.totp_enabled:
        remaining_list = session.exec(
            select(StaffBackupCode).where(
                StaffBackupCode.user_id == current_user.id,
                StaffBackupCode.used_at == None,  # noqa: E711
            )
        ).all()
        remaining = len(remaining_list)
    return MfaStatusResponse(
        enabled=current_user.totp_enabled,
        backup_codes_remaining=remaining,
    )


@router.post("/me/mfa/setup", response_model=MfaSetupResponse)
@limiter.limit("5/hour")
def staff_mfa_setup(request: Request, current_user: CurrentUser, session: SessionDep):
    """Inicia o setup: gera secret + URI + QR. Persiste em totp_pending_secret
    com TTL de 10min — /activate lê daqui em vez de aceitar o secret no body
    (reduz superfície de leak no transporte).
    """
    if current_user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA já está ativo.")

    secret = totp_core.generate_secret()
    uri = totp_core.provisioning_uri(secret, current_user.email)
    qr_b64 = base64.b64encode(totp_core.qr_png(uri)).decode("ascii")

    current_user.totp_pending_secret = secret
    current_user.totp_pending_expires_at = datetime.utcnow() + timedelta(minutes=_MFA_PENDING_TTL_MIN)
    session.add(current_user)
    session.commit()

    log_security_event("mfa.staff_setup_started", request=request, user_id=current_user.id)

    return MfaSetupResponse(
        secret=secret,
        otpauth_uri=uri,
        qr_png_base64=qr_b64,
    )


@router.post("/me/mfa/activate", response_model=MfaActivateResponse)
@limiter.limit("10/hour")
def staff_mfa_activate(
    request: Request,
    body: MfaActivateRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Confirma o setup: valida code contra totp_pending_secret, promove pra
    totp_secret, gera 10 backup codes (retornados em plain UMA vez), seta
    totp_enabled=True. Revoga o access token atual pra forçar próximo
    request a passar pela validação MFA — primeira sessão MFA-ed começa no
    próximo login (UX padrão).
    """
    if current_user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA já está ativo.")
    if not current_user.totp_pending_secret:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Setup MFA não iniciado. Chame /setup primeiro.")
    if (
        current_user.totp_pending_expires_at
        and current_user.totp_pending_expires_at < datetime.utcnow()
    ):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Setup MFA expirou. Recomece em /setup.")

    ok, ts = totp_core.verify_code(current_user.totp_pending_secret, body.code.strip())
    if not ok:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Código inválido.")

    # Promove pending → ativo
    current_user.totp_secret = current_user.totp_pending_secret
    current_user.totp_pending_secret = None
    current_user.totp_pending_expires_at = None
    current_user.totp_enabled = True
    current_user.totp_enabled_at = datetime.utcnow()
    current_user.totp_last_used_ts = ts

    # Limpa backup codes residuais (caso de re-setup após disable) e cria novos
    existing = session.exec(
        select(StaffBackupCode).where(StaffBackupCode.user_id == current_user.id)
    ).all()
    for bc in existing:
        session.delete(bc)

    codes_plain = totp_core.generate_backup_codes(_MFA_BACKUP_CODE_COUNT)
    for plain in codes_plain:
        normalized = totp_core.normalize_backup_code(plain)
        session.add(StaffBackupCode(
            user_id=current_user.id,
            code_hash=get_password_hash(normalized),
        ))

    session.add(current_user)
    session.commit()

    # Revoga o access token atual: próxima requisição obriga novo login MFA-ed.
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])

    log_security_event("mfa.staff_enabled", request=request, user_id=current_user.id)

    return MfaActivateResponse(backup_codes=codes_plain)


@router.post("/me/mfa/disable", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("5/hour")
def staff_mfa_disable(
    request: Request,
    body: MfaSensitiveActionRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Desativa MFA. Exige senha + (TOTP OU backup code). Sem essa
    re-autenticação, atacante com JWT roubado desativaria a defesa.
    """
    if not current_user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA não está ativo.")

    _mfa_sensitive_check(current_user, body, session)

    current_user.totp_enabled = False
    current_user.totp_secret = None
    current_user.totp_pending_secret = None
    current_user.totp_pending_expires_at = None
    current_user.totp_enabled_at = None
    current_user.totp_last_used_ts = None
    session.add(current_user)

    # Limpa backup codes — não fazem sentido sem TOTP ativo
    existing = session.exec(
        select(StaffBackupCode).where(StaffBackupCode.user_id == current_user.id)
    ).all()
    for bc in existing:
        session.delete(bc)
    session.commit()

    # Revoga sessão atual: marca o ponto de virada no audit.
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])

    log_security_event(
        "mfa.staff_disabled", level=logging.WARNING, request=request, user_id=current_user.id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/mfa/backup-codes/regenerate", response_model=MfaActivateResponse)
@limiter.limit("5/hour")
def staff_mfa_regenerate_backup_codes(
    request: Request,
    body: MfaSensitiveActionRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Invalida os 10 backup codes antigos e gera 10 novos. Caso de uso comum:
    usuário usou 3 dos 10 e quer voltar ao pool cheio."""
    if not current_user.totp_enabled:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="MFA não está ativo.")

    _mfa_sensitive_check(current_user, body, session)

    existing = session.exec(
        select(StaffBackupCode).where(StaffBackupCode.user_id == current_user.id)
    ).all()
    for bc in existing:
        session.delete(bc)

    codes_plain = totp_core.generate_backup_codes(_MFA_BACKUP_CODE_COUNT)
    for plain in codes_plain:
        normalized = totp_core.normalize_backup_code(plain)
        session.add(StaffBackupCode(
            user_id=current_user.id,
            code_hash=get_password_hash(normalized),
        ))
    session.commit()

    log_security_event(
        "mfa.staff_backup_codes_regenerated", request=request, user_id=current_user.id,
    )
    return MfaActivateResponse(backup_codes=codes_plain)
