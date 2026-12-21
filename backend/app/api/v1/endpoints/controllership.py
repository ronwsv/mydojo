"""
Módulo Controladoria — DRE intra-tenant (escola).

Acesso: OWNER, ADMIN, ACCOUNTANT (FinancialReader).
Isolamento multi-tenant garantido por tenant_id em todas as queries.

Rotas:
  GET /financial/controllership/dre          → DRE do mês atual ou mês informado
  GET /financial/controllership/dre/monthly  → DRE dos últimos N meses (comparativo)
"""
from calendar import monthrange
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Query
from sqlmodel import func, select

from app.core.timezone import day_start_utc, today_sp

from app.api.deps import CurrentTenant, FinancialReader, SessionDep
from app.models.financial import CostType, Expense, Invoice, InvoiceStatus, default_cost_type
from app.schemas.controllership import DREMonth, DREMonthly

router = APIRouter()


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _compute_dre(tenant_id: int, year: int, month: int, session) -> DREMonth:
    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])

    # Receita bruta (faturas pagas no período). paid_at é datetime UTC naive:
    # comparar com `date` cortava os pagamentos do último dia do mês e ignorava
    # o fuso de SP. Janela = [início do 1º dia SP, início do dia seguinte ao último).
    gross = session.exec(
        select(func.coalesce(func.sum(func.coalesce(Invoice.paid_amount, Invoice.amount)), 0)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= day_start_utc(start),
            Invoice.paid_at < day_start_utc(end + timedelta(days=1)),
        )
    ).one()
    gross_revenue = float(gross or 0)

    # Despesas do período
    expenses = session.exec(
        select(Expense).where(
            Expense.tenant_id == tenant_id,
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
    ).all()

    fixed_costs = 0.0
    variable_costs = 0.0
    for exp in expenses:
        ct = exp.cost_type or default_cost_type(exp.category)
        if ct == CostType.FIXED:
            fixed_costs += exp.amount
        else:
            variable_costs += exp.amount

    total_expenses = fixed_costs + variable_costs
    net_profit = gross_revenue - total_expenses
    margin = (net_profit / gross_revenue * 100) if gross_revenue > 0 else 0.0

    return DREMonth(
        year=year,
        month=month,
        gross_revenue=round(gross_revenue, 2),
        fixed_costs=round(fixed_costs, 2),
        variable_costs=round(variable_costs, 2),
        total_expenses=round(total_expenses, 2),
        net_profit=round(net_profit, 2),
        margin_percent=round(margin, 1),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/dre", response_model=DREMonth)
def get_dre(
    current_user: FinancialReader,
    tenant: CurrentTenant,
    session: SessionDep,
    year: Optional[int] = Query(default=None),
    month: Optional[int] = Query(default=None),
):
    """DRE do mês informado (padrão: mês atual)."""
    today = today_sp()
    y = year or today.year
    m = month or today.month
    return _compute_dre(tenant.id, y, m, session)


@router.get("/dre/monthly", response_model=DREMonthly)
def get_dre_monthly(
    current_user: FinancialReader,
    tenant: CurrentTenant,
    session: SessionDep,
    months: int = Query(default=6, ge=1, le=24),
):
    """DRE dos últimos N meses (para gráfico comparativo)."""
    today = today_sp()
    result = []
    y, m = today.year, today.month
    for _ in range(months):
        result.append(_compute_dre(tenant.id, y, m, session))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    result.reverse()
    return DREMonthly(months=result)
