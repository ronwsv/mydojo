"""
Modelos da plataforma MyDojo (visão cross-tenant dos donos).
"""
from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class PlatformPaymentStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    REFUNDED = "refunded"


class PlatformPayment(SQLModel, table=True):
    """
    Histórico de cobranças da plataforma sobre cada tenant (assinatura mensal).
    Separado das faturas de aluno (Invoice) que são intra-tenant.
    """

    __tablename__ = "platform_payments"

    id: Optional[int] = Field(default=None, primary_key=True)

    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    # Valor e referência
    amount: float                        # Valor cobrado (ex: 79.00)
    plan: str                            # Snapshot do plano (basic/standard/pro)
    reference_month: str                 # "2026-04" — mês de referência

    # Asaas
    asaas_payment_id: Optional[str] = None
    asaas_invoice_url: Optional[str] = None

    # Split entre os 2 donos (calculado no momento do pagamento)
    split_percent_owner1: float = Field(default=50.0)
    split_percent_owner2: float = Field(default=50.0)

    status: PlatformPaymentStatus = Field(default=PlatformPaymentStatus.PENDING)
    paid_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class PlatformExpenseCategory(str, Enum):
    INFRASTRUCTURE = "infrastructure"  # Servidores, domínios, CDN
    SALARY         = "salary"          # Folha de pagamento
    MARKETING      = "marketing"       # Anúncios, materiais
    TAX            = "tax"             # Impostos / contabilidade
    SOFTWARE       = "software"        # Licenças SaaS, ferramentas
    OTHER          = "other"           # Outros


class PlatformExpenseCostType(str, Enum):
    FIXED    = "fixed"
    VARIABLE = "variable"


class PlatformExpense(SQLModel, table=True):
    """Despesa operacional da plataforma (não pertence a nenhum tenant)."""

    __tablename__ = "platform_expenses"

    id:           Optional[int] = Field(default=None, primary_key=True)
    description:  str
    amount:       float
    category:     PlatformExpenseCategory = Field(default=PlatformExpenseCategory.OTHER)
    cost_type:    PlatformExpenseCostType = Field(default=PlatformExpenseCostType.FIXED)
    expense_date: date = Field(index=True)
    notes:        Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class PlatformAccountant(SQLModel, table=True):
    """Contador parceiro da plataforma — acesso multi-escola via AccountantTenantAccess."""

    __tablename__ = "platform_accountants"

    id:              Optional[int] = Field(default=None, primary_key=True)
    email:           str = Field(unique=True, index=True)
    full_name:       str
    hashed_password: str
    is_active:       bool = Field(default=True)
    last_login:      Optional[datetime] = None
    created_at:      datetime = Field(default_factory=datetime.utcnow)


class AccountantTenantAccess(SQLModel, table=True):
    """Vínculo entre um PlatformAccountant e um tenant (escola) específico.

    Um contador pode ter acesso a N escolas. O superadmin controla grant/revoke
    individualmente. is_active=False significa revogado sem apagar o histórico.
    """

    __tablename__ = "accountant_tenant_access"

    id:             Optional[int] = Field(default=None, primary_key=True)
    accountant_id:  int = Field(foreign_key="platform_accountants.id", index=True)
    tenant_id:      int = Field(foreign_key="tenants.id", index=True)
    is_active:      bool = Field(default=True)
    granted_at:     datetime = Field(default_factory=datetime.utcnow)
    revoked_at:     Optional[datetime] = None

