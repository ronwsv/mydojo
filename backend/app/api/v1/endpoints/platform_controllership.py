"""
Módulo Controladoria da Plataforma — acesso cross-tenant para contadores.

Acesso:
  - DRE/despesas da plataforma (financeiro da Bazarof): SUPERADMIN apenas.
  - DRE/financeiro por escola (/controllership/tenant/{id}/*): PlatformAccountant
    restrito às escolas a que tem vínculo ativo, OU SUPERADMIN.

Rotas:
  POST /admin/auth/accountant/login    → login do contador da plataforma
  POST /admin/auth/accountant/refresh  → renova token
  GET  /admin/auth/accountant/me       → dados do contador logado

  GET  /admin/controllership/dre            → DRE da plataforma (mês)
  GET  /admin/controllership/dre/monthly    → DRE comparativo (N meses)

  GET    /admin/platform-expenses           → lista despesas da plataforma
  POST   /admin/platform-expenses           → cria despesa
  PATCH  /admin/platform-expenses/{id}      → edita despesa
  DELETE /admin/platform-expenses/{id}      → remove despesa

  GET    /admin/platform-accountants        → lista contadores (superadmin)
  POST   /admin/platform-accountants        → cria contador (superadmin)
  PATCH  /admin/platform-accountants/{id}   → atualiza contador (superadmin)
  POST   /admin/platform-accountants/{id}/deactivate → desativa (superadmin)
  POST   /admin/platform-accountants/{id}/activate   → reativa (superadmin)
"""
import logging
from calendar import monthrange
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.core.rate_limit import limiter
from app.core.timezone import today_sp
from pydantic import BaseModel
from jwt import PyJWTError as JWTError
from sqlmodel import func, select

from app.api.deps import CurrentAccountantPlatform, CurrentSuperadmin, SessionDep
from app.core.security import (
    create_accountant_platform_refresh_token,
    create_accountant_platform_token,
    decode_token,
    get_password_hash,
    revoke_token,
    verify_password,
)
from app.core.token_blacklist import is_revoked
from app.models.financial import CostType, Expense, Invoice, InvoiceStatus, default_cost_type
from app.models.student import Student, StudentStatus
from app.models.platform import (
    AccountantTenantAccess,
    PlatformAccountant,
    PlatformExpense,
    PlatformExpenseCostType,
    PlatformPayment,
    PlatformPaymentStatus,
)
from app.models.tenant import Tenant
from app.schemas.controllership import (
    AccountantMeWithTenants,
    AccountantPlatformLoginRequest,
    AccountantPlatformRefreshRequest,
    AccountantPlatformTokenResponse,
    AccountantTenantAccessRead,
    DREMonth,
    PlatformAccountantCreate,
    PlatformAccountantRead,
    PlatformAccountantUpdate,
    PlatformDREMonth,
    PlatformDREMonthly,
    PlatformExpenseCreate,
    PlatformExpenseRead,
    TenantDREMonth,
    TenantDREMonthly,
    TenantFinancialSummary,
)

router = APIRouter()
_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Auth do contador da plataforma
# ---------------------------------------------------------------------------

@router.post("/auth/accountant/login", response_model=AccountantPlatformTokenResponse)
@limiter.limit("5/minute")
def accountant_login(request: Request, payload: AccountantPlatformLoginRequest, session: SessionDep):
    # Email case-insensitive
    email_lc = payload.email.strip().lower()
    accountant = session.exec(
        select(PlatformAccountant).where(PlatformAccountant.email == email_lc)
    ).first()

    ok = bool(accountant and accountant.hashed_password and verify_password(payload.password, accountant.hashed_password))

    if not accountant or not ok or not accountant.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="E-mail ou senha incorretos.")

    accountant.last_login = datetime.utcnow()
    session.add(accountant)
    session.commit()

    return AccountantPlatformTokenResponse(
        access_token=create_accountant_platform_token(accountant.id),
        refresh_token=create_accountant_platform_refresh_token(accountant.id),
    )


@router.post("/auth/accountant/refresh", response_model=AccountantPlatformTokenResponse)
def accountant_refresh(payload: AccountantPlatformRefreshRequest, session: SessionDep):
    exc = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token inválido ou expirado.")
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "accountant_platform_refresh":
            raise exc
        if is_revoked(data.get("jti")):
            raise exc
        accountant_id = int(data["sub"])
    except (JWTError, KeyError, ValueError):
        raise exc

    accountant = session.get(PlatformAccountant, accountant_id)
    if not accountant or not accountant.is_active:
        raise exc

    # Rotation: revoga refresh apresentado antes de emitir o novo par.
    revoke_token(payload.refresh_token)

    return AccountantPlatformTokenResponse(
        access_token=create_accountant_platform_token(accountant.id),
        refresh_token=create_accountant_platform_refresh_token(accountant.id),
    )


@router.post("/auth/accountant/logout", status_code=status.HTTP_204_NO_CONTENT)
def accountant_logout(request: Request, body: AccountantPlatformRefreshRequest | None = None):
    """Invalida access (header) + refresh (body, opcional) do contador."""
    from fastapi import Response
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])
    if body and body.refresh_token:
        revoke_token(body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/auth/accountant/me", response_model=AccountantMeWithTenants)
def accountant_me(current: CurrentAccountantPlatform, session: SessionDep):
    accesses = session.exec(
        select(AccountantTenantAccess).where(
            AccountantTenantAccess.accountant_id == current.id,
            AccountantTenantAccess.is_active == True,  # noqa: E712
        )
    ).all()

    tenants_out = []
    for acc in accesses:
        tenant = session.get(Tenant, acc.tenant_id)
        tenants_out.append(AccountantTenantAccessRead(
            id=acc.id,
            accountant_id=acc.accountant_id,
            tenant_id=acc.tenant_id,
            tenant_name=tenant.name if tenant else f"Escola #{acc.tenant_id}",
            is_active=acc.is_active,
            granted_at=acc.granted_at.isoformat(),
            revoked_at=acc.revoked_at.isoformat() if acc.revoked_at else None,
        ))

    return AccountantMeWithTenants(
        id=current.id,
        email=current.email,
        full_name=current.full_name,
        is_active=current.is_active,
        tenants=tenants_out,
    )


# ---------------------------------------------------------------------------
# DRE da plataforma
# ---------------------------------------------------------------------------

def _platform_dre(year: int, month: int, session) -> PlatformDREMonth:
    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])

    # Receita: PlatformPayments confirmados no período
    mrr_raw = session.exec(
        select(func.coalesce(func.sum(PlatformPayment.amount), 0)).where(
            PlatformPayment.status == PlatformPaymentStatus.CONFIRMED,
            PlatformPayment.paid_at >= start,
            PlatformPayment.paid_at <= end,
        )
    ).one()
    mrr = float(mrr_raw or 0)

    # Despesas
    expenses = session.exec(
        select(PlatformExpense).where(
            PlatformExpense.expense_date >= start,
            PlatformExpense.expense_date <= end,
        )
    ).all()

    fixed = sum(e.amount for e in expenses if e.cost_type == PlatformExpenseCostType.FIXED)
    variable = sum(e.amount for e in expenses if e.cost_type == PlatformExpenseCostType.VARIABLE)
    total = fixed + variable
    profit = mrr - total
    margin = (profit / mrr * 100) if mrr > 0 else 0.0

    return PlatformDREMonth(
        year=year,
        month=month,
        mrr=round(mrr, 2),
        fixed_costs=round(fixed, 2),
        variable_costs=round(variable, 2),
        total_expenses=round(total, 2),
        net_profit=round(profit, 2),
        margin_percent=round(margin, 1),
    )


# O DRE da plataforma (MRR vs. despesas da Bazarof) é financeiro da empresa-mãe
# — exclusivo dos sócios. Contador parceiro NÃO acessa: ele só vê o DRE das
# escolas a que está vinculado, via /controllership/tenant/{id}/dre.
@router.get("/controllership/dre", response_model=PlatformDREMonth)
def platform_dre(
    session: SessionDep,
    _: CurrentSuperadmin,
    year: Optional[int] = Query(default=None),
    month: Optional[int] = Query(default=None),
):
    today = today_sp()
    return _platform_dre(year or today.year, month or today.month, session)


@router.get("/controllership/dre/monthly", response_model=PlatformDREMonthly)
def platform_dre_monthly(
    session: SessionDep,
    _: CurrentSuperadmin,
    months: int = Query(default=6, ge=1, le=24),
):
    today = today_sp()
    result = []
    y, m = today.year, today.month
    for _ in range(months):
        result.append(_platform_dre(y, m, session))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    result.reverse()
    return PlatformDREMonthly(months=result)


# ---------------------------------------------------------------------------
# CRUD de despesas da plataforma
# ---------------------------------------------------------------------------

def _get_expense_or_404(expense_id: int, session) -> PlatformExpense:
    exp = session.get(PlatformExpense, expense_id)
    if not exp:
        raise HTTPException(status_code=404, detail="Despesa não encontrada.")
    return exp


def _to_read(exp: PlatformExpense) -> PlatformExpenseRead:
    return PlatformExpenseRead(
        id=exp.id,
        description=exp.description,
        amount=exp.amount,
        category=exp.category.value,
        cost_type=exp.cost_type.value,
        expense_date=str(exp.expense_date),
        notes=exp.notes,
        created_at=exp.created_at.isoformat(),
    )


@router.get("/platform-expenses", response_model=list[PlatformExpenseRead])
def list_platform_expenses(
    session: SessionDep,
    _: CurrentSuperadmin,
    year: Optional[int] = Query(default=None),
    month: Optional[int] = Query(default=None),
):
    stmt = select(PlatformExpense).order_by(PlatformExpense.expense_date.desc())
    if year:
        stmt = stmt.where(
            PlatformExpense.expense_date >= date(year, month or 1, 1),
            PlatformExpense.expense_date <= date(year, month or 12, monthrange(year, month or 12)[1]),
        )
    return [_to_read(e) for e in session.exec(stmt).all()]


@router.post("/platform-expenses", response_model=PlatformExpenseRead, status_code=201)
def create_platform_expense(
    payload: PlatformExpenseCreate,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    from app.models.platform import PlatformExpenseCategory
    exp = PlatformExpense(
        description=payload.description,
        amount=payload.amount,
        category=PlatformExpenseCategory(payload.category),
        cost_type=PlatformExpenseCostType(payload.cost_type),
        expense_date=date.fromisoformat(payload.expense_date),
        notes=payload.notes,
    )
    session.add(exp)
    session.commit()
    session.refresh(exp)
    return _to_read(exp)


@router.patch("/platform-expenses/{expense_id}", response_model=PlatformExpenseRead)
def update_platform_expense(
    expense_id: int,
    payload: PlatformExpenseCreate,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    from app.models.platform import PlatformExpenseCategory
    exp = _get_expense_or_404(expense_id, session)
    exp.description = payload.description
    exp.amount = payload.amount
    exp.category = PlatformExpenseCategory(payload.category)
    exp.cost_type = PlatformExpenseCostType(payload.cost_type)
    exp.expense_date = date.fromisoformat(payload.expense_date)
    exp.notes = payload.notes
    exp.updated_at = datetime.utcnow()
    session.add(exp)
    session.commit()
    session.refresh(exp)
    return _to_read(exp)


@router.delete("/platform-expenses/{expense_id}", status_code=204)
def delete_platform_expense(
    expense_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    exp = _get_expense_or_404(expense_id, session)
    session.delete(exp)
    session.commit()


# ---------------------------------------------------------------------------
# Gerenciamento de contadores da plataforma (apenas SUPERADMIN)
# ---------------------------------------------------------------------------

def _accountant_to_read(acc: PlatformAccountant) -> PlatformAccountantRead:
    return PlatformAccountantRead(
        id=acc.id,
        email=acc.email,
        full_name=acc.full_name,
        is_active=acc.is_active,
        last_login=acc.last_login.isoformat() if acc.last_login else None,
        created_at=acc.created_at.isoformat(),
    )


@router.get("/platform-accountants", response_model=list[PlatformAccountantRead])
def list_platform_accountants(
    session: SessionDep,
    _: CurrentSuperadmin,
):
    accs = session.exec(select(PlatformAccountant).order_by(PlatformAccountant.full_name)).all()
    return [_accountant_to_read(a) for a in accs]


@router.post("/platform-accountants", response_model=PlatformAccountantRead, status_code=201)
def create_platform_accountant(
    payload: PlatformAccountantCreate,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    email_lc = payload.email.strip().lower()
    existing = session.exec(
        select(PlatformAccountant).where(PlatformAccountant.email == email_lc)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="E-mail já cadastrado.")

    acc = PlatformAccountant(
        email=email_lc,
        full_name=payload.full_name,
        hashed_password=get_password_hash(payload.password),
    )
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _accountant_to_read(acc)


@router.patch("/platform-accountants/{accountant_id}", response_model=PlatformAccountantRead)
def update_platform_accountant(
    accountant_id: int,
    payload: PlatformAccountantUpdate,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")

    if payload.full_name is not None:
        acc.full_name = payload.full_name
    if payload.email is not None:
        email_lc = payload.email.strip().lower()
        existing = session.exec(
            select(PlatformAccountant).where(
                PlatformAccountant.email == email_lc,
                PlatformAccountant.id != accountant_id,
            )
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail="E-mail já está em uso por outro contador.")
        acc.email = email_lc

    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _accountant_to_read(acc)


@router.post("/platform-accountants/{accountant_id}/deactivate", response_model=PlatformAccountantRead)
def deactivate_platform_accountant(
    accountant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")
    if not acc.is_active:
        raise HTTPException(status_code=400, detail="Contador já está inativo.")
    acc.is_active = False
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _accountant_to_read(acc)


@router.post("/platform-accountants/{accountant_id}/activate", response_model=PlatformAccountantRead)
def activate_platform_accountant(
    accountant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")
    if acc.is_active:
        raise HTTPException(status_code=400, detail="Contador já está ativo.")
    acc.is_active = True
    session.add(acc)
    session.commit()
    session.refresh(acc)
    return _accountant_to_read(acc)


class _PasswordResetResponse(BaseModel):
    new_password: str


@router.post("/platform-accountants/{accountant_id}/reset-password", response_model=_PasswordResetResponse)
def reset_platform_accountant_password(
    accountant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    import secrets
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")
    new_password = secrets.token_urlsafe(12)
    acc.hashed_password = get_password_hash(new_password)
    session.add(acc)
    session.commit()
    return _PasswordResetResponse(new_password=new_password)


@router.delete("/platform-accountants/{accountant_id}", status_code=204)
def delete_platform_accountant(
    accountant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")

    accesses = session.exec(
        select(AccountantTenantAccess).where(
            AccountantTenantAccess.accountant_id == accountant_id
        )
    ).all()
    for a in accesses:
        session.delete(a)

    session.delete(acc)
    session.commit()


# ---------------------------------------------------------------------------
# Vínculos contador ↔ escola (superadmin gerencia, contador consulta)
# ---------------------------------------------------------------------------

def _access_to_read(acc: AccountantTenantAccess, session) -> AccountantTenantAccessRead:
    tenant = session.get(Tenant, acc.tenant_id)
    return AccountantTenantAccessRead(
        id=acc.id,
        accountant_id=acc.accountant_id,
        tenant_id=acc.tenant_id,
        tenant_name=tenant.name if tenant else f"Escola #{acc.tenant_id}",
        is_active=acc.is_active,
        granted_at=acc.granted_at.isoformat(),
        revoked_at=acc.revoked_at.isoformat() if acc.revoked_at else None,
    )


@router.get(
    "/platform-accountants/{accountant_id}/tenants",
    response_model=list[AccountantTenantAccessRead],
)
def list_accountant_tenants(
    accountant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")
    accesses = session.exec(
        select(AccountantTenantAccess).where(
            AccountantTenantAccess.accountant_id == accountant_id
        )
    ).all()
    return [_access_to_read(a, session) for a in accesses]


@router.post(
    "/platform-accountants/{accountant_id}/tenants/{tenant_id}",
    response_model=AccountantTenantAccessRead,
    status_code=201,
)
def grant_accountant_tenant(
    accountant_id: int,
    tenant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    acc = session.get(PlatformAccountant, accountant_id)
    if not acc:
        raise HTTPException(status_code=404, detail="Contador não encontrado.")
    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Escola não encontrada.")

    existing = session.exec(
        select(AccountantTenantAccess).where(
            AccountantTenantAccess.accountant_id == accountant_id,
            AccountantTenantAccess.tenant_id == tenant_id,
        )
    ).first()

    if existing:
        if existing.is_active:
            raise HTTPException(status_code=409, detail="Contador já tem acesso a esta escola.")
        # Reativa acesso revogado
        existing.is_active = True
        existing.revoked_at = None
        existing.granted_at = datetime.utcnow()
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return _access_to_read(existing, session)

    link = AccountantTenantAccess(
        accountant_id=accountant_id,
        tenant_id=tenant_id,
    )
    session.add(link)
    session.commit()
    session.refresh(link)
    return _access_to_read(link, session)


@router.delete(
    "/platform-accountants/{accountant_id}/tenants/{tenant_id}",
    status_code=204,
)
def revoke_accountant_tenant(
    accountant_id: int,
    tenant_id: int,
    session: SessionDep,
    _: CurrentSuperadmin,
):
    link = session.exec(
        select(AccountantTenantAccess).where(
            AccountantTenantAccess.accountant_id == accountant_id,
            AccountantTenantAccess.tenant_id == tenant_id,
            AccountantTenantAccess.is_active == True,  # noqa: E712
        )
    ).first()
    if not link:
        raise HTTPException(status_code=404, detail="Vínculo não encontrado ou já revogado.")
    link.is_active = False
    link.revoked_at = datetime.utcnow()
    session.add(link)
    session.commit()


# ---------------------------------------------------------------------------
# DRE por escola acessível ao contador (requer vínculo ativo)
# ---------------------------------------------------------------------------

def _require_tenant_access(accountant_id: int, tenant_id: int, session) -> None:
    link = session.exec(
        select(AccountantTenantAccess).where(
            AccountantTenantAccess.accountant_id == accountant_id,
            AccountantTenantAccess.tenant_id == tenant_id,
            AccountantTenantAccess.is_active == True,  # noqa: E712
        )
    ).first()
    if not link:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sem acesso a esta escola.",
        )


def _compute_tenant_dre(tenant_id: int, year: int, month: int, session) -> DREMonth:
    from calendar import monthrange as _mr
    start = date(year, month, 1)
    end = date(year, month, _mr(year, month)[1])

    gross_raw = session.exec(
        select(func.coalesce(func.sum(Invoice.paid_amount), 0)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= start,
            Invoice.paid_at <= end,
        )
    ).one()
    gross = float(gross_raw or 0)

    expenses = session.exec(
        select(Expense).where(
            Expense.tenant_id == tenant_id,
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
    ).all()

    fixed = sum(e.amount for e in expenses if (e.cost_type or default_cost_type(e.category)) == CostType.FIXED)
    variable = sum(e.amount for e in expenses if (e.cost_type or default_cost_type(e.category)) == CostType.VARIABLE)
    total = fixed + variable
    profit = gross - total
    margin = (profit / gross * 100) if gross > 0 else 0.0

    return DREMonth(
        year=year,
        month=month,
        gross_revenue=round(gross, 2),
        fixed_costs=round(fixed, 2),
        variable_costs=round(variable, 2),
        total_expenses=round(total, 2),
        net_profit=round(profit, 2),
        margin_percent=round(margin, 1),
    )


@router.get("/controllership/tenant/{tenant_id}/dre", response_model=TenantDREMonth)
def tenant_dre_for_accountant(
    tenant_id: int,
    current: CurrentAccountantPlatform,
    session: SessionDep,
    year: Optional[int] = Query(default=None),
    month: Optional[int] = Query(default=None),
):
    _require_tenant_access(current.id, tenant_id, session)
    tenant = session.get(Tenant, tenant_id)
    today = today_sp()
    dre = _compute_tenant_dre(tenant_id, year or today.year, month or today.month, session)
    return TenantDREMonth(
        tenant_id=tenant_id,
        tenant_name=tenant.name if tenant else f"Escola #{tenant_id}",
        **dre.model_dump(),
    )


@router.get("/controllership/tenant/{tenant_id}/dre/monthly", response_model=TenantDREMonthly)
def tenant_dre_monthly_for_accountant(
    tenant_id: int,
    current: CurrentAccountantPlatform,
    session: SessionDep,
    months: int = Query(default=6, ge=1, le=24),
):
    _require_tenant_access(current.id, tenant_id, session)
    tenant = session.get(Tenant, tenant_id)
    today = today_sp()
    result = []
    y, m = today.year, today.month
    for _ in range(months):
        result.append(_compute_tenant_dre(tenant_id, y, m, session))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    result.reverse()
    return TenantDREMonthly(
        tenant_id=tenant_id,
        tenant_name=tenant.name if tenant else f"Escola #{tenant_id}",
        months=result,
    )


@router.get("/controllership/tenant/{tenant_id}/financeiro", response_model=TenantFinancialSummary)
def tenant_financial_summary(
    tenant_id: int,
    current: CurrentAccountantPlatform,
    session: SessionDep,
):
    """Resumo financeiro cross-tenant: status de faturas, inadimplência e última cobrança da plataforma."""
    _require_tenant_access(current.id, tenant_id, session)
    tenant = session.get(Tenant, tenant_id)
    tenant_name = tenant.name if tenant else f"Escola #{tenant_id}"

    def _count_and_sum(status_val, amount_col=Invoice.amount):
        count = session.exec(
            select(func.count(Invoice.id)).where(
                Invoice.tenant_id == tenant_id, Invoice.status == status_val
            )
        ).one()
        total = session.exec(
            select(func.coalesce(func.sum(amount_col), 0)).where(
                Invoice.tenant_id == tenant_id, Invoice.status == status_val
            )
        ).one()
        return int(count), round(float(total), 2)

    pending_count, pending_amount = _count_and_sum(InvoiceStatus.PENDING)
    # Faturas pagas: soma paid_amount (valor real recebido, pode diferir de amount por descontos/multas)
    paid_count, paid_amount = _count_and_sum(InvoiceStatus.PAID, Invoice.paid_amount)
    overdue_count, overdue_amount = _count_and_sum(InvoiceStatus.OVERDUE)

    students_total = int(session.exec(
        select(func.count(Student.id)).where(Student.tenant_id == tenant_id, Student.is_active == True)
    ).one())
    students_defaulter = int(session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.DEFAULTER,
        )
    ).one())
    defaulter_rate = round((students_defaulter / students_total * 100) if students_total > 0 else 0.0, 1)

    last_pp = session.exec(
        select(PlatformPayment)
        .where(PlatformPayment.tenant_id == tenant_id)
        .order_by(PlatformPayment.created_at.desc())
    ).first()

    return TenantFinancialSummary(
        tenant_id=tenant_id,
        tenant_name=tenant_name,
        invoices_pending=pending_count,
        invoices_pending_amount=pending_amount,
        invoices_paid=paid_count,
        invoices_paid_amount=paid_amount,
        invoices_overdue=overdue_count,
        invoices_overdue_amount=overdue_amount,
        students_total=students_total,
        students_defaulter=students_defaulter,
        defaulter_rate=defaulter_rate,
        platform_payment_status=last_pp.status.value if last_pp else None,
        platform_payment_amount=last_pp.amount if last_pp else None,
        platform_payment_reference=last_pp.reference_month if last_pp else None,
        platform_payment_paid_at=last_pp.paid_at if last_pp else None,
    )
