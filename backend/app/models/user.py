from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.tenant import Tenant


class UserRole(str, Enum):
    OWNER = "owner"           # Dono do tenant - acesso total
    ADMIN = "admin"           # Administrador - acesso total exceto billing
    TEACHER = "teacher"       # Professor - acesso a seus alunos/agenda
    STUDENT = "student"       # Aluno - acesso à área do aluno
    SUPERADMIN = "superadmin" # Dono da plataforma - acesso cross-tenant (tenant_id = NULL)
    ACCOUNTANT = "accountant" # Contador parceiro - leitura financeira do tenant (não conta no limite do plano)


class User(SQLModel, table=True):
    """
    Usuário da plataforma My Business.
    Vinculado a um tenant (escola/professor). Um usuário pertence a um único tenant.
    Exceção: role=SUPERADMIN tem tenant_id=None (dono da plataforma).
    """

    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Identificação
    email: str = Field(unique=True, index=True)
    full_name: str
    phone: Optional[str] = None
    avatar_url: Optional[str] = None

    # Autenticação
    hashed_password: str
    role: UserRole = Field(default=UserRole.TEACHER)

    # Multi-tenant (NULL para SUPERADMIN)
    tenant_id: Optional[int] = Field(default=None, foreign_key="tenants.id", index=True)

    # Split de receita (apenas para SUPERADMIN — ignorado para outros roles)
    split_percent: float = Field(default=50.0)

    # Controle
    is_active: bool = Field(default=True)
    is_verified: bool = Field(default=False)
    # True quando a senha foi definida por outra pessoa (criação ou reset pelo dono/admin):
    # o front leva o usuário a trocá-la no primeiro acesso. Limpa ao trocar/redefinir a senha.
    must_change_password: bool = Field(default=False)
    verified_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # MFA TOTP (apenas SUPERADMIN nesta fase, mas campo vive aqui pra reuso
    # futuro em owner/admin se a postura mudar). Opt-in: totp_enabled=False
    # → login só com e-mail+senha (fast path).
    totp_secret: Optional[str] = None            # base32 ativo
    totp_pending_secret: Optional[str] = None    # setup em curso (TTL 10min)
    totp_pending_expires_at: Optional[datetime] = None
    totp_enabled: bool = Field(default=False)
    totp_enabled_at: Optional[datetime] = None
    # Anti-replay: epoch seconds do último code aceito. Code com mesmo ts
    # é rejeitado (sniff dentro da janela ±30s não funciona 2x).
    totp_last_used_ts: Optional[int] = None

    # Relacionamentos
    tenant: Optional["Tenant"] = Relationship(back_populates="users")


class SuperadminBackupCode(SQLModel, table=True):
    """
    Códigos de recuperação MFA do super-admin.

    Cada código (formato `abcd-1234`) é hash via bcrypt e armazenado uma vez.
    Consumido → marca `used_at`. Regenerar = DELETE todos os antigos + INSERT 10
    novos. Race condition resolvida via `UPDATE ... WHERE used_at IS NULL`
    (atômico no Postgres).
    """

    __tablename__ = "superadmin_backup_codes"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    code_hash: str  # bcrypt
    used_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class StaffBackupCode(SQLModel, table=True):
    """
    Códigos de recuperação MFA para usuários staff (OWNER/ADMIN/TEACHER/ACCOUNTANT).

    Tabela paralela a superadmin_backup_codes — separadas por simplicidade
    (regenerate e cleanup operam por user_id sem filtrar role). Mesmo formato
    e semântica.
    """

    __tablename__ = "staff_backup_codes"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    code_hash: str  # bcrypt
    used_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UserCreate(SQLModel):
    email: str
    full_name: str
    password: str
    phone: Optional[str] = None
    role: UserRole = UserRole.TEACHER


class UserRead(SQLModel):
    id: int
    email: str
    full_name: str
    phone: Optional[str]
    avatar_url: Optional[str]
    role: UserRole
    tenant_id: Optional[int]  # None para SUPERADMIN
    is_active: bool
    is_verified: bool
    must_change_password: bool = False
    last_login: Optional[datetime]
    created_at: datetime


class UserUpdate(SQLModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    password: Optional[str] = None
