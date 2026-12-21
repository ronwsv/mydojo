"""
Fixtures compartilhadas pelos testes de segurança.

Estratégia:
  - SQLite in-memory por teste (isolamento total entre cases)
  - Override do dep `get_session` do FastAPI para apontar pra essa engine
  - Override do `TenantMiddleware` via header X-Tenant-Subdomain pra resolver
    tenant em test client sem precisar de DNS

Decisão: NÃO subimos Redis nem Celery. Endpoints que dependem deles (rate
limit, blacklist) testados com mock ou pulados explicitamente — testes de
segurança são unidade do contrato Python/SQL, não E2E.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Iterator

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.api.deps import get_session
from app.core.security import create_access_token, create_student_access_token, get_password_hash
from app.main import app as fastapi_app

# Importar todos os models pra metadata pegar todas as tabelas
import app.models.contract       # noqa: F401
import app.models.financial      # noqa: F401
import app.models.lead           # noqa: F401
import app.models.notification   # noqa: F401
import app.models.schedule       # noqa: F401
import app.models.site           # noqa: F401
import app.models.student        # noqa: F401
import app.models.support        # noqa: F401
import app.models.tenant         # noqa: F401
import app.models.user           # noqa: F401

from app.models.student import Student, StudentStatus
from app.models.tenant import PlanType, SubscriptionStatus, Tenant
from app.models.user import User, UserRole


def make_engine():
    """Cria engine SQLite in-memory + cria todas as tabelas.

    Monkeypatch `app.database.engine` — necessário porque o TenantMiddleware
    abre `Session(engine)` direto do módulo (sem injection). Sem isso, o
    middleware aponta pro Postgres real e não acha o tenant criado em sqlite.
    """
    # StaticPool = uma única conexão reutilizada — necessário em sqlite
    # in-memory porque cada conexão nova vira uma DB vazia. Sem StaticPool,
    # o TenantMiddleware abre Session(engine) e cai numa DB sem tabelas.
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    # _ADD_TABLES = tabelas declaradas em SQL raw (password_reset_tokens,
    # student_materials, etc.) que não passam por SQLModel.metadata. Sem
    # criá-las aqui, endpoints como /forgot-password quebram com "no such
    # table". Filtramos a sintaxe que sqlite não aceita (PG-specific).
    import re

    from sqlalchemy import text
    from app.database import _ADD_TABLES
    with engine.connect() as conn:
        for stmt in _ADD_TABLES:
            # Remove WHERE clause em CREATE INDEX (Postgres partial index não
            # existe em sqlite com sintaxe igual — pulamos esses).
            if "CREATE INDEX" in stmt.upper() and "WHERE" in stmt.upper():
                continue
            try:
                conn.execute(text(stmt))
                conn.commit()
            except Exception:
                conn.rollback()

    # Aponta o engine do módulo pra essa sqlite — afeta TenantMiddleware
    import app.database as _db
    _db.engine = engine
    return engine


def make_client(engine) -> TestClient:
    """TestClient com override do get_session pra usar engine fornecida."""
    from app.core.rate_limit import limiter
    limiter.reset()  # isolamento entre testes: o limite de login (5/min) é por IP, igual para todos

    def _get_session():
        with Session(engine) as s:
            yield s

    fastapi_app.dependency_overrides[get_session] = _get_session
    client = TestClient(fastapi_app)
    return client


def make_tenant(session: Session, subdomain: str = "test", name: str = "Test Tenant") -> Tenant:
    """Cria tenant ACTIVE pra TenantMiddleware não bloquear.

    Faz session.expunge_all() depois do commit pra desanexar objeto — assim
    o caller pode acessar campos depois que a session terminar (fixtures
    são reaproveitados em setUp do unittest).
    """
    t = Tenant(
        name=name,
        subdomain=subdomain,
        contact_email=f"{subdomain}@example.com",
        plan=PlanType.BASIC,
        subscription_status=SubscriptionStatus.ACTIVE,
        is_active=True,
        max_students=100,
        max_users=10,
    )
    session.add(t)
    session.commit()
    session.refresh(t)
    # Força carregamento de TODOS os campos antes de detach
    _ = (t.id, t.subdomain, t.name, t.is_active)
    session.expunge(t)
    return t


def make_user(
    session: Session,
    tenant_id: int,
    email: str = "owner@example.com",
    role: UserRole = UserRole.OWNER,
    password: str = "test1234",
) -> User:
    u = User(
        email=email,
        full_name=f"User {email}",
        hashed_password=get_password_hash(password),
        role=role,
        tenant_id=tenant_id,
        is_active=True,
        email_verified=True,
    )
    session.add(u)
    session.commit()
    session.refresh(u)
    _ = (u.id, u.email, u.role, u.tenant_id)
    session.expunge(u)
    return u


def make_student(
    session: Session,
    tenant_id: int,
    email: str = "aluno@example.com",
    full_name: str = "Aluno Teste",
    portal_password: str | None = None,
) -> Student:
    s = Student(
        tenant_id=tenant_id,
        full_name=full_name,
        email=email,
        status=StudentStatus.ACTIVE,
        is_active=True,
    )
    if portal_password:
        s.hashed_password = get_password_hash(portal_password)
    session.add(s)
    session.commit()
    session.refresh(s)
    _ = (s.id, s.email, s.full_name, s.tenant_id)
    session.expunge(s)
    return s


def auth_headers_staff(user: User, subdomain: str = "test") -> dict[str, str]:
    """Headers de autenticação staff (JWT + tenant subdomain)."""
    token = create_access_token(user.id, user.tenant_id, user.role)
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-Subdomain": subdomain,
    }


def auth_headers_student(student: Student, subdomain: str = "test") -> dict[str, str]:
    token = create_student_access_token(student.id, student.tenant_id)
    return {
        "Authorization": f"Bearer {token}",
        "X-Tenant-Subdomain": subdomain,
    }
