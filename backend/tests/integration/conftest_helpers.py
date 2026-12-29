"""
Infraestrutura compartilhada para testes de integração HTTP.

Todos os testes de integração importam daqui:
  - _make_engine()          → SQLite in-memory com todos os modelos
  - make_client(engine)     → TestClient + override de get_session
  - patch_tenant(tc, tenant)→ injeta tenant sem tocar o banco real
  - seed_tenant(session)    → cria Tenant ativo
  - seed_user(session, ...) → cria User com senha "Teste@123"
  - seed_student(session, ...)  → cria Student (com ou sem acesso ao portal)
  - auth_headers(...)       → Bearer token de staff + X-Tenant-Subdomain
  - student_auth_headers(...)   → Bearer token de student_access
"""

from sqlalchemy import text
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine
from fastapi.testclient import TestClient

from app.core.security import (
    create_access_token,
    create_student_access_token,
    create_superadmin_token,
    get_password_hash,
)
from datetime import time

from app.models.schedule import AvailabilitySlot
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import User, UserRole

_TEACHING_ROLES = {UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER}

TEST_PASSWORD = "Teste@123"
TEST_SUBDOMAIN = "escola-teste"


def _make_engine():
    """
    SQLite in-memory com todos os modelos registrados.

    StaticPool garante que todas as conexões (inclusive as abertas pelo TestClient
    em threads separadas) usem a mesma conexão in-memory. Sem isso, cada nova
    Session vê um banco vazio diferente.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # Registra todos os modelos para que SQLModel.metadata os conheça
    import app.models.contract       # noqa: F401
    import app.models.financial      # noqa: F401
    import app.models.lead           # noqa: F401
    import app.models.notification   # noqa: F401
    import app.models.platform       # noqa: F401
    import app.models.schedule       # noqa: F401
    import app.models.site           # noqa: F401
    import app.models.student        # noqa: F401
    import app.models.tenant         # noqa: F401
    import app.models.user           # noqa: F401
    import app.models.contract_modality  # noqa: F401
    import app.models.group_class     # noqa: F401
    import app.models.graduation      # noqa: F401
    SQLModel.metadata.create_all(engine)

    # Replica as tabelas criadas via SQL direto em database.py (não mapeadas pelo SQLModel)
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS student_materials (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id   INTEGER NOT NULL REFERENCES tenants(id),
                student_id  INTEGER NOT NULL REFERENCES students(id),
                created_by  INTEGER NOT NULL REFERENCES users(id),
                title       TEXT NOT NULL,
                url         TEXT NOT NULL,
                description TEXT,
                created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                code_hash   TEXT NOT NULL,
                expires_at  DATETIME NOT NULL,
                used_at     DATETIME,
                attempts    INTEGER NOT NULL DEFAULT 0,
                created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS accountant_tenant_access (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                accountant_id   INTEGER NOT NULL REFERENCES platform_accountants(id),
                tenant_id       INTEGER NOT NULL REFERENCES tenants(id),
                is_active       INTEGER NOT NULL DEFAULT 1,
                granted_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                revoked_at      DATETIME
            )
        """))
        conn.commit()

    return engine


def make_client(engine) -> TestClient:
    """
    Cria um TestClient com get_session apontando para o engine in-memory.
    Entra no contexto do TestClient para garantir que o middleware stack seja
    construído antes de qualquer chamada a patch_tenant().
    Chame patch_tenant() depois para injetar o tenant no middleware.
    """
    from app.main import app
    from app.database import get_session
    from app.core.rate_limit import limiter

    # Os testes fazem dezenas de logins em segundos; sem zerar o limitador (5/min por IP) o resultado
    # dependeria da velocidade e da ordem da execução.
    limiter.reset()

    def _override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = _override
    client = TestClient(app, raise_server_exceptions=False)
    client.__enter__()  # força build do middleware stack (lifespan startup)
    return client


def _find_tenant_middleware(asgi_app, depth: int = 0):
    """Percorre o middleware stack até encontrar a instância de TenantMiddleware."""
    from app.core.middleware import TenantMiddleware
    if depth > 15:
        return None
    if isinstance(asgi_app, TenantMiddleware):
        return asgi_app
    inner = getattr(asgi_app, "app", None)
    if inner is not None:
        return _find_tenant_middleware(inner, depth + 1)
    return None


def patch_tenant(test_case, tenant):
    """
    Patcha dispatch_func na instância do TenantMiddleware para injetar o tenant
    diretamente em request.state sem consultar o banco de dados real.

    Starlette 0.37+ captura self.dispatch em dispatch_func no __init__; precisamos
    patchar a instância, não a classe. O make_client() garante que o middleware
    stack esteja construído antes desta função ser chamada.

    Registra cleanup automático via addCleanup para restaurar o original.
    """
    from app.main import app

    mw_instance = _find_tenant_middleware(app.middleware_stack)
    if mw_instance is None:
        raise RuntimeError(
            "TenantMiddleware não encontrado. Chame make_client() antes de patch_tenant()."
        )

    original_dispatch_func = mw_instance.dispatch_func

    async def fake_dispatch(request, call_next):
        request.state.tenant = tenant
        request.state.subdomain = tenant.subdomain if tenant else None
        return await call_next(request)

    mw_instance.dispatch_func = fake_dispatch
    test_case.addCleanup(setattr, mw_instance, "dispatch_func", original_dispatch_func)


def teardown_client(engine):
    """Remove o override de get_session e encerra o TestClient após cada teste."""
    from app.main import app
    from app.database import get_session
    app.dependency_overrides.pop(get_session, None)


# ---------------------------------------------------------------------------
# Helpers de seed
# ---------------------------------------------------------------------------

def seed_tenant(session: Session, subdomain: str = TEST_SUBDOMAIN) -> Tenant:
    tenant = Tenant(
        name="Escola Integração",
        subdomain=subdomain,
        contact_email=f"contato@{subdomain}.com",
        subscription_status=SubscriptionStatus.ACTIVE,
        is_active=True,
    )
    session.add(tenant)
    session.commit()
    session.refresh(tenant)
    return tenant


def seed_user(
    session: Session,
    tenant_id: int,
    role: UserRole = UserRole.OWNER,
    email: str = "owner@escola-teste.com",
    verified: bool = True,
    is_active: bool = True,
    with_availability: bool = True,
) -> User:
    """Cria User. Se for role de professor (OWNER/ADMIN/TEACHER), seed slots
    de disponibilidade 00-23h em todos os dias para não bater no gate novo
    em testes que criam aulas direto sem pensar em slot. Pra testar
    explicitamente o gate, passe with_availability=False."""
    user = User(
        tenant_id=tenant_id,
        email=email,
        full_name="Usuário Teste",
        hashed_password=get_password_hash(TEST_PASSWORD),
        role=role,
        is_active=is_active,
        is_verified=verified,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    if with_availability and role in _TEACHING_ROLES:
        for wd in range(7):
            session.add(AvailabilitySlot(
                tenant_id=tenant_id,
                teacher_id=user.id,
                weekday=wd,
                start_time=time(0, 0),
                end_time=time(23, 59),
                is_active=True,
            ))
        session.commit()
    return user


def seed_student(
    session: Session,
    tenant_id: int,
    email: str = "aluno@escola-teste.com",
    with_portal: bool = False,
) -> Student:
    student = Student(
        tenant_id=tenant_id,
        full_name="Aluno Teste",
        email=email,
        status=StudentStatus.ACTIVE,
        contract_type=ContractType.MONTHLY,
        monthly_value=500.0,
        billing_day=10,
        hashed_password=get_password_hash(TEST_PASSWORD) if with_portal else None,
    )
    session.add(student)
    session.commit()
    session.refresh(student)
    return student


# ---------------------------------------------------------------------------
# Helpers de autenticação
# ---------------------------------------------------------------------------

def auth_headers(
    user_id: int,
    tenant_id: int,
    role: str = "owner",
    subdomain: str = TEST_SUBDOMAIN,
) -> dict:
    token = create_access_token(user_id, tenant_id, role)
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-Subdomain": subdomain,
    }


def student_auth_headers(
    student_id: int,
    tenant_id: int,
    subdomain: str = TEST_SUBDOMAIN,
) -> dict:
    token = create_student_access_token(student_id, tenant_id)
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-Subdomain": subdomain,
    }


def superadmin_auth_headers(user_id: int) -> dict:
    token = create_superadmin_token(user_id)
    return {"Authorization": f"Bearer {token}"}
