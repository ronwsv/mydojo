from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, EmailStr, field_validator


class DREMonth(BaseModel):
    year: int
    month: int
    gross_revenue: float
    fixed_costs: float
    variable_costs: float
    total_expenses: float
    net_profit: float
    margin_percent: float


class DREMonthly(BaseModel):
    months: List[DREMonth]


# Platform DRE (cross-tenant)

class PlatformDREMonth(BaseModel):
    year: int
    month: int
    mrr: float               # Receita da plataforma (PlatformPayment confirmados)
    fixed_costs: float
    variable_costs: float
    total_expenses: float
    net_profit: float
    margin_percent: float


class PlatformDREMonthly(BaseModel):
    months: List[PlatformDREMonth]


# PlatformExpense schemas

class PlatformExpenseCreate(BaseModel):
    description: str
    amount: float
    category: str = "other"
    cost_type: str = "fixed"
    expense_date: str  # ISO date
    notes: Optional[str] = None


class PlatformExpenseRead(BaseModel):
    id: int
    description: str
    amount: float
    category: str
    cost_type: str
    expense_date: str
    notes: Optional[str]
    created_at: str

    class Config:
        from_attributes = True


# PlatformAccountant schemas

class AccountantPlatformLoginRequest(BaseModel):
    email: str
    password: str


class AccountantPlatformTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AccountantPlatformRefreshRequest(BaseModel):
    refresh_token: str


class AccountantPlatformMe(BaseModel):
    id: int
    email: str
    full_name: str
    is_active: bool


# PlatformAccountant management schemas (superadmin CRUD)

class PlatformAccountantCreate(BaseModel):
    email: EmailStr
    full_name: str
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Senha deve ter pelo menos 8 caracteres.")
        return v

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v


class PlatformAccountantUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[EmailStr] = None


class PlatformAccountantRead(BaseModel):
    id: int
    email: str
    full_name: str
    is_active: bool
    last_login: Optional[str]
    created_at: str

    class Config:
        from_attributes = True


# AccountantTenantAccess schemas

class AccountantTenantAccessRead(BaseModel):
    id: int
    accountant_id: int
    tenant_id: int
    tenant_name: str
    is_active: bool
    granted_at: str
    revoked_at: Optional[str]


class AccountantMeWithTenants(BaseModel):
    id: int
    email: str
    full_name: str
    is_active: bool
    tenants: List["AccountantTenantAccessRead"]


# Schemas para DRE intra-tenant acessado pelo contador

class TenantDREMonth(BaseModel):
    tenant_id: int
    tenant_name: str
    year: int
    month: int
    gross_revenue: float
    fixed_costs: float
    variable_costs: float
    total_expenses: float
    net_profit: float
    margin_percent: float


class TenantDREMonthly(BaseModel):
    tenant_id: int
    tenant_name: str
    months: List[DREMonth]


class TenantFinancialSummary(BaseModel):
    tenant_id: int
    tenant_name: str
    invoices_pending: int
    invoices_pending_amount: float
    invoices_paid: int
    invoices_paid_amount: float
    invoices_overdue: int
    invoices_overdue_amount: float
    students_total: int
    students_defaulter: int
    defaulter_rate: float
    platform_payment_status: Optional[str] = None
    platform_payment_amount: Optional[float] = None
    platform_payment_reference: Optional[str] = None
    platform_payment_paid_at: Optional[datetime] = None
