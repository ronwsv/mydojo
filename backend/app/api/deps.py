from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError as JWTError
from sqlmodel import Session

from app.core.middleware import blocked_path_allowed, subscription_blocked
from app.core.security import decode_token
from app.core.token_blacklist import is_revoked
from app.core.rls import set_rls_context
from app.database import get_session
from app.models.platform import PlatformAccountant
from app.models.student import Student
from app.models.tenant import Tenant
from app.models.user import User, UserRole

# Esquema Bearer para extração do token do header Authorization
bearer_scheme = HTTPBearer(auto_error=False)

# Tipo anotado para injeção de sessão do banco
SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(
    session: SessionDep,
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    """Extrai e valida o JWT. Retorna o usuário autenticado."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas ou expiradas.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise credentials_exception

    try:
        payload = decode_token(credentials.credentials)
        user_id: str | None = payload.get("sub")
        token_type: str | None = payload.get("type")

        if not user_id or token_type != "access":
            raise credentials_exception
        # Blacklist: token revogado via /auth/logout ou rotacionado em /refresh.
        if is_revoked(payload.get("jti")):
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = session.get(User, int(user_id))
    if not user or not user.is_active:
        raise credentials_exception

    # C3 — exige que o subdomínio do request bate com o tenant do user.
    # SUPERADMIN não tem tenant_id (acessa qualquer tenant via admin panel).
    # Para staff comum, evita que token de tenant A seja usado no subdomínio
    # de B (não vaza dados de B, mas opera em contexto cruzado).
    request_tenant = getattr(request.state, "tenant", None)
    if (
        request_tenant is not None
        and user.tenant_id is not None
        and request_tenant.id != user.tenant_id
    ):
        raise credentials_exception

    # Bloqueio de assinatura (trial vencido / INACTIVE) pelo TOKEN. O
    # TenantMiddleware só bloqueia quando o request traz X-Tenant-Subdomain —
    # header controlado pelo cliente; sem ele o request passava direto, já que
    # os endpoints escopam por current_user.tenant_id. Aqui é o bloqueio de fato.
    if user.tenant_id is not None and not blocked_path_allowed(request.url.path):
        tenant = request_tenant or session.get(Tenant, user.tenant_id)
        if subscription_blocked(tenant):
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail="A assinatura desta escola está inativa.",
            )

    # RLS: daqui em diante a sessão só enxerga a escola do usuário (SUPERADMIN, sem tenant, segue com bypass).
    if user.tenant_id is not None:
        set_rls_context(session, tenant_id=user.tenant_id)

    return user


def get_current_tenant(request: Request) -> Tenant:
    """
    Retorna o tenant resolvido pelo TenantMiddleware.
    Lança 400 se a rota exige tenant mas a requisição veio sem subdomínio.
    """
    tenant = getattr(request.state, "tenant", None)
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant não identificado. Acesse via subdomínio correto.",
        )
    return tenant


def require_role(*roles: UserRole):
    """
    Factory de dependência para exigir um ou mais roles.
    Uso: Depends(require_role(UserRole.OWNER, UserRole.ADMIN))
    """
    def _checker(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permissão insuficiente para esta ação.",
            )
        return current_user
    return _checker


# Atalhos prontos para uso nos endpoints
CurrentUser = Annotated[User, Depends(get_current_user)]
CurrentTenant = Annotated[Tenant, Depends(get_current_tenant)]
OwnerOrAdmin = Annotated[User, Depends(require_role(UserRole.OWNER, UserRole.ADMIN))]
FinancialReader = Annotated[User, Depends(require_role(UserRole.OWNER, UserRole.ADMIN, UserRole.ACCOUNTANT))]
# Equipe pedagógica/gestão da escola: tudo menos ACCOUNTANT (que só lê o financeiro).
StaffUser = Annotated[User, Depends(require_role(UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER))]


# ---------------------------------------------------------------------------
# Dependência da Área do Aluno (Módulo 10)
# ---------------------------------------------------------------------------

def get_current_student(
    session: SessionDep,
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> Student:
    """
    Valida um token do tipo 'student_access' e retorna o Student autenticado.
    Tokens de staff ('access') são rejeitados aqui por design.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais inválidas ou expiradas.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise credentials_exception

    try:
        payload = decode_token(credentials.credentials)
        student_id: str | None = payload.get("sub")
        token_type: str | None = payload.get("type")
        token_tenant_id: int | None = payload.get("tenant_id")

        if not student_id or token_type != "student_access" or token_tenant_id is None:
            raise credentials_exception
        if is_revoked(payload.get("jti")):
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    student = session.get(Student, int(student_id))
    if not student or not student.is_active or not student.hashed_password:
        raise credentials_exception

    # C2 — garante que o token pertence ao mesmo tenant do aluno
    if student.tenant_id != int(token_tenant_id):
        raise credentials_exception

    # C3 — exige que o subdomínio do request bate com o tenant do aluno.
    # Sem isso, aluno do tenant A acessa o portal apresentando seu token A
    # em outro subdomínio (ex: beta.bazarof.com.br) — não vaza dados de B,
    # mas opera em contexto cruzado (pode criar lesson/note no tenant
    # errado dependendo da rota). Defesa em profundidade.
    request_tenant = getattr(request.state, "tenant", None)
    if request_tenant is not None and request_tenant.id != student.tenant_id:
        raise credentials_exception

    set_rls_context(session, tenant_id=student.tenant_id)

    return student


CurrentStudent = Annotated[Student, Depends(get_current_student)]


# ---------------------------------------------------------------------------
# Dependência do Painel Super-Admin (Módulo 16)
# ---------------------------------------------------------------------------

def get_current_superadmin(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> User:
    """
    Valida token do tipo 'superadmin_access' e retorna o User com role=SUPERADMIN.
    Tokens de staff ('access') e de aluno ('student_access') são rejeitados aqui.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais de super-admin inválidas ou expiradas.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise credentials_exception

    try:
        payload = decode_token(credentials.credentials)
        user_id: str | None = payload.get("sub")
        token_type: str | None = payload.get("type")

        if not user_id or token_type != "superadmin_access":
            raise credentials_exception
        if is_revoked(payload.get("jti")):
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = session.get(User, int(user_id))
    if not user or not user.is_active or user.role != UserRole.SUPERADMIN:
        raise credentials_exception

    return user


CurrentSuperadmin = Annotated[User, Depends(get_current_superadmin)]


# ---------------------------------------------------------------------------
# Dependência do Contador Parceiro da Plataforma
# ---------------------------------------------------------------------------

def get_current_accountant_platform(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> PlatformAccountant:
    """Valida token 'accountant_platform_access' e retorna o PlatformAccountant."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Credenciais de contador inválidas ou expiradas.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if not credentials:
        raise credentials_exception

    try:
        payload = decode_token(credentials.credentials)
        accountant_id: str | None = payload.get("sub")
        token_type: str | None = payload.get("type")

        if not accountant_id or token_type != "accountant_platform_access":
            raise credentials_exception
        if is_revoked(payload.get("jti")):
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    accountant = session.get(PlatformAccountant, int(accountant_id))
    if not accountant or not accountant.is_active:
        raise credentials_exception

    return accountant


CurrentAccountantPlatform = Annotated[PlatformAccountant, Depends(get_current_accountant_platform)]
