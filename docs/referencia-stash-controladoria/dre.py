"""
Service de cálculo do DRE (Demonstração do Resultado do Exercício).

`compute_dre` aceita `tenant_id=None` no PR5 para a versão da plataforma —
o restante da assinatura é o mesmo. No PR4, sempre exige tenant_id.

Regra contábil simplificada (EBITDA-like):

    receita = sum(Invoice.paid_amount or amount onde status=PAID e paid_at no período)
    custos_fixos = sum(Expense onde cost_type=FIXED e category != tax)
    despesas_variaveis = sum(Expense onde cost_type=VARIABLE e category != tax)
    impostos = sum(Expense onde category=tax)   # independente do cost_type
    lucro_liquido = receita - custos_fixos - despesas_variaveis - impostos
    margem = lucro_liquido / receita   (None se receita == 0)
"""

from datetime import date, datetime, timedelta
from typing import Optional

from sqlmodel import Session, func, select

from app.models.financial import (
    CostType,
    Expense,
    ExpenseCategory,
    Invoice,
    InvoiceStatus,
    InvoiceType,
)
from app.models.platform import PlatformExpense, PlatformPayment, PlatformPaymentStatus
from app.schemas.controllership import (
    CategoryBreakdown,
    CashFlowItem,
    CashFlowResponse,
    CostBlock,
    DREResponse,
    MonthlyDREItem,
    MonthlyDREResponse,
    Period,
    PeriodComparison,
    PlatformCashFlowResponse,
    PlatformDREResponse,
    PlatformMonthlyDREItem,
    PlatformMonthlyDREResponse,
    PlatformRevenueBlock,
    PlatformRevenueByPlan,
    RevenueBlock,
    RevenueByType,
    TaxBlock,
)


# ---------------------------------------------------------------------------
# Internos
# ---------------------------------------------------------------------------

def _period_dt_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    """Converte (start, end) em [start 00:00, end 23:59:59.999999] como datetime."""
    return (
        datetime.combine(start, datetime.min.time()),
        datetime.combine(end, datetime.max.time()),
    )


def _previous_period(start: date, end: date) -> tuple[date, date]:
    """Retorna o período imediatamente anterior, com a mesma duração."""
    span_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span_days - 1)
    return prev_start, prev_end


def _delta_pct(current: float, previous: float) -> Optional[float]:
    if previous == 0:
        return None
    return round((current - previous) / previous, 4)


def _aggregate_revenue(
    session: Session, *, tenant_id: int, start: date, end: date
) -> RevenueBlock:
    start_dt, end_dt = _period_dt_bounds(start, end)

    # Total e contagem
    total_row = session.exec(
        select(
            func.coalesce(func.sum(func.coalesce(Invoice.paid_amount, Invoice.amount)), 0.0),
            func.count(Invoice.id),
        ).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= start_dt,
            Invoice.paid_at <= end_dt,
        )
    ).one()
    gross = float(total_row[0] or 0.0)
    paid_count = int(total_row[1] or 0)

    # Breakdown por tipo
    type_rows = session.exec(
        select(
            Invoice.invoice_type,
            func.coalesce(func.sum(func.coalesce(Invoice.paid_amount, Invoice.amount)), 0.0),
        )
        .where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= start_dt,
            Invoice.paid_at <= end_dt,
        )
        .group_by(Invoice.invoice_type)
    ).all()
    breakdown = [
        RevenueByType(type=InvoiceType(t), amount=round(float(amt or 0.0), 2))
        for t, amt in type_rows
    ]

    return RevenueBlock(
        gross=round(gross, 2),
        paid_count=paid_count,
        breakdown_by_type=breakdown,
    )


def _aggregate_expenses(
    session: Session, *, tenant_id: int, start: date, end: date
) -> tuple[CostBlock, CostBlock, TaxBlock]:
    """
    Retorna (fixed, variable, taxes) em uma única consulta de despesas no período.
    Impostos (category=tax) ficam num bloco separado, fora de fixed/variable.
    """
    rows = session.exec(
        select(Expense.category, Expense.cost_type, func.sum(Expense.amount))
        .where(
            Expense.tenant_id == tenant_id,
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
        .group_by(Expense.category, Expense.cost_type)
    ).all()

    fixed_by_cat: dict[ExpenseCategory, float] = {}
    var_by_cat: dict[ExpenseCategory, float] = {}
    tax_total = 0.0

    for cat, ctype, amt in rows:
        v = float(amt or 0.0)
        if cat == ExpenseCategory.TAX:
            tax_total += v
            continue
        bucket = fixed_by_cat if ctype == CostType.FIXED else var_by_cat
        bucket[cat] = bucket.get(cat, 0.0) + v

    def _to_block(by_cat: dict[ExpenseCategory, float]) -> CostBlock:
        items = [
            CategoryBreakdown(category=c, amount=round(a, 2))
            for c, a in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
        ]
        return CostBlock(total=round(sum(by_cat.values()), 2), breakdown_by_category=items)

    return _to_block(fixed_by_cat), _to_block(var_by_cat), TaxBlock(total=round(tax_total, 2))


def _net_profit(revenue: float, fixed: float, variable: float, taxes: float) -> float:
    return round(revenue - fixed - variable - taxes, 2)


def _margin(net_profit: float, gross: float) -> Optional[float]:
    if gross <= 0:
        return None
    return round(net_profit / gross, 4)


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------

def compute_dre(
    session: Session,
    *,
    tenant_id: int,
    start: date,
    end: date,
    include_comparison: bool = True,
) -> DREResponse:
    """Calcula o DRE de um tenant para um período."""
    revenue = _aggregate_revenue(session, tenant_id=tenant_id, start=start, end=end)
    fixed, variable, taxes = _aggregate_expenses(session, tenant_id=tenant_id, start=start, end=end)
    net_profit = _net_profit(revenue.gross, fixed.total, variable.total, taxes.total)
    margin = _margin(net_profit, revenue.gross)

    comparison: Optional[PeriodComparison] = None
    if include_comparison:
        prev_start, prev_end = _previous_period(start, end)
        prev_rev = _aggregate_revenue(session, tenant_id=tenant_id, start=prev_start, end=prev_end)
        prev_fix, prev_var, prev_tax = _aggregate_expenses(
            session, tenant_id=tenant_id, start=prev_start, end=prev_end
        )
        prev_profit = _net_profit(prev_rev.gross, prev_fix.total, prev_var.total, prev_tax.total)
        comparison = PeriodComparison(
            revenue_delta_pct=_delta_pct(revenue.gross, prev_rev.gross),
            net_profit_delta_pct=_delta_pct(net_profit, prev_profit),
        )

    return DREResponse(
        period=Period(start=start, end=end),
        revenue=revenue,
        fixed_costs=fixed,
        variable_expenses=variable,
        taxes=taxes,
        net_profit=net_profit,
        profit_margin=margin,
        comparison_previous_period=comparison,
    )


def compute_monthly_dre(
    session: Session,
    *,
    tenant_id: int,
    months: int,
) -> MonthlyDREResponse:
    """Calcula o DRE mês a mês dos últimos N meses (incluindo o mês corrente)."""
    from app.services.date_utils import advance_month, month_bounds

    today = datetime.utcnow()
    # Primeiro dia do mês mais antigo do período
    cursor_first = today.replace(day=1).date()
    for _ in range(months - 1):
        cursor_first = (cursor_first - timedelta(days=1)).replace(day=1)

    items: list[MonthlyDREItem] = []
    for _ in range(months):
        m_start, m_end = month_bounds(datetime.combine(cursor_first, datetime.min.time()))
        rev = _aggregate_revenue(session, tenant_id=tenant_id, start=m_start, end=m_end)
        fix, var, tax = _aggregate_expenses(session, tenant_id=tenant_id, start=m_start, end=m_end)
        items.append(MonthlyDREItem(
            month=m_start.strftime("%Y-%m"),
            revenue=rev.gross,
            fixed_costs=fix.total,
            variable_expenses=var.total,
            taxes=tax.total,
            net_profit=_net_profit(rev.gross, fix.total, var.total, tax.total),
        ))
        cursor_first = advance_month(cursor_first)

    return MonthlyDREResponse(months=items)


def compute_cash_flow(
    session: Session,
    *,
    tenant_id: int,
    start: date,
    end: date,
) -> CashFlowResponse:
    """Fluxo de caixa diário: entradas (invoices PAID) vs saídas (Expenses) no período."""
    start_dt, end_dt = _period_dt_bounds(start, end)

    inflow_rows = session.exec(
        select(
            func.date(Invoice.paid_at),
            func.coalesce(func.sum(func.coalesce(Invoice.paid_amount, Invoice.amount)), 0.0),
        )
        .where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= start_dt,
            Invoice.paid_at <= end_dt,
        )
        .group_by(func.date(Invoice.paid_at))
    ).all()

    outflow_rows = session.exec(
        select(Expense.expense_date, func.coalesce(func.sum(Expense.amount), 0.0))
        .where(
            Expense.tenant_id == tenant_id,
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
        .group_by(Expense.expense_date)
    ).all()

    by_date: dict[date, dict[str, float]] = {}
    for d, amt in inflow_rows:
        if d is None:
            continue
        d_key = d if isinstance(d, date) else date.fromisoformat(str(d))
        by_date.setdefault(d_key, {"in": 0.0, "out": 0.0})["in"] = float(amt or 0.0)
    for d, amt in outflow_rows:
        if d is None:
            continue
        by_date.setdefault(d, {"in": 0.0, "out": 0.0})["out"] = float(amt or 0.0)

    items: list[CashFlowItem] = []
    balance = 0.0
    total_in = 0.0
    total_out = 0.0
    for d in sorted(by_date.keys()):
        v = by_date[d]
        balance += v["in"] - v["out"]
        total_in += v["in"]
        total_out += v["out"]
        items.append(CashFlowItem(
            date=d,
            inflow=round(v["in"], 2),
            outflow=round(v["out"], 2),
            balance=round(balance, 2),
        ))

    return CashFlowResponse(
        period=Period(start=start, end=end),
        items=items,
        total_inflow=round(total_in, 2),
        total_outflow=round(total_out, 2),
        net_balance=round(total_in - total_out, 2),
    )


# ---------------------------------------------------------------------------
# Visão plataforma (cross-tenant) — usa PlatformPayment + PlatformExpense.
# Comparte os helpers de matemática (_net_profit, _margin, _delta_pct,
# _previous_period) para garantir que a regra contábil é única.
# ---------------------------------------------------------------------------

def _aggregate_platform_revenue(
    session: Session, *, start: date, end: date
) -> PlatformRevenueBlock:
    """Receita da plataforma: PlatformPayment confirmados no período."""
    start_dt, end_dt = _period_dt_bounds(start, end)

    total_row = session.exec(
        select(
            func.coalesce(func.sum(PlatformPayment.amount), 0.0),
            func.count(PlatformPayment.id),
        ).where(
            PlatformPayment.status == PlatformPaymentStatus.CONFIRMED,
            PlatformPayment.paid_at >= start_dt,
            PlatformPayment.paid_at <= end_dt,
        )
    ).one()
    gross = float(total_row[0] or 0.0)
    paid_count = int(total_row[1] or 0)

    plan_rows = session.exec(
        select(PlatformPayment.plan, func.coalesce(func.sum(PlatformPayment.amount), 0.0))
        .where(
            PlatformPayment.status == PlatformPaymentStatus.CONFIRMED,
            PlatformPayment.paid_at >= start_dt,
            PlatformPayment.paid_at <= end_dt,
        )
        .group_by(PlatformPayment.plan)
    ).all()
    breakdown = [
        PlatformRevenueByPlan(plan=str(plan or "—"), amount=round(float(amt or 0.0), 2))
        for plan, amt in plan_rows
    ]

    return PlatformRevenueBlock(
        gross=round(gross, 2),
        paid_count=paid_count,
        breakdown_by_plan=breakdown,
    )


def _aggregate_platform_expenses(
    session: Session, *, start: date, end: date
) -> tuple[CostBlock, CostBlock, TaxBlock]:
    """Despesas da plataforma agrupadas como no DRE intra-tenant."""
    rows = session.exec(
        select(PlatformExpense.category, PlatformExpense.cost_type, func.sum(PlatformExpense.amount))
        .where(
            PlatformExpense.expense_date >= start,
            PlatformExpense.expense_date <= end,
        )
        .group_by(PlatformExpense.category, PlatformExpense.cost_type)
    ).all()

    fixed_by_cat: dict[ExpenseCategory, float] = {}
    var_by_cat: dict[ExpenseCategory, float] = {}
    tax_total = 0.0

    for cat, ctype, amt in rows:
        v = float(amt or 0.0)
        if cat == ExpenseCategory.TAX:
            tax_total += v
            continue
        bucket = fixed_by_cat if ctype == CostType.FIXED else var_by_cat
        bucket[cat] = bucket.get(cat, 0.0) + v

    def _to_block(by_cat: dict[ExpenseCategory, float]) -> CostBlock:
        items = [
            CategoryBreakdown(category=c, amount=round(a, 2))
            for c, a in sorted(by_cat.items(), key=lambda kv: kv[1], reverse=True)
        ]
        return CostBlock(total=round(sum(by_cat.values()), 2), breakdown_by_category=items)

    return _to_block(fixed_by_cat), _to_block(var_by_cat), TaxBlock(total=round(tax_total, 2))


def compute_platform_dre(
    session: Session,
    *,
    start: date,
    end: date,
    include_comparison: bool = True,
) -> PlatformDREResponse:
    """DRE da plataforma para o período."""
    revenue = _aggregate_platform_revenue(session, start=start, end=end)
    fixed, variable, taxes = _aggregate_platform_expenses(session, start=start, end=end)
    net_profit = _net_profit(revenue.gross, fixed.total, variable.total, taxes.total)
    margin = _margin(net_profit, revenue.gross)

    comparison: Optional[PeriodComparison] = None
    if include_comparison:
        prev_start, prev_end = _previous_period(start, end)
        prev_rev = _aggregate_platform_revenue(session, start=prev_start, end=prev_end)
        prev_fix, prev_var, prev_tax = _aggregate_platform_expenses(
            session, start=prev_start, end=prev_end
        )
        prev_profit = _net_profit(prev_rev.gross, prev_fix.total, prev_var.total, prev_tax.total)
        comparison = PeriodComparison(
            revenue_delta_pct=_delta_pct(revenue.gross, prev_rev.gross),
            net_profit_delta_pct=_delta_pct(net_profit, prev_profit),
        )

    return PlatformDREResponse(
        period=Period(start=start, end=end),
        revenue=revenue,
        fixed_costs=fixed,
        variable_expenses=variable,
        taxes=taxes,
        net_profit=net_profit,
        profit_margin=margin,
        comparison_previous_period=comparison,
    )


def compute_platform_monthly_dre(
    session: Session, *, months: int,
) -> PlatformMonthlyDREResponse:
    """DRE mês a mês da plataforma."""
    from app.services.date_utils import advance_month, month_bounds

    today = datetime.utcnow()
    cursor_first = today.replace(day=1).date()
    for _ in range(months - 1):
        cursor_first = (cursor_first - timedelta(days=1)).replace(day=1)

    items: list[PlatformMonthlyDREItem] = []
    for _ in range(months):
        m_start, m_end = month_bounds(datetime.combine(cursor_first, datetime.min.time()))
        rev = _aggregate_platform_revenue(session, start=m_start, end=m_end)
        fix, var, tax = _aggregate_platform_expenses(session, start=m_start, end=m_end)
        items.append(PlatformMonthlyDREItem(
            month=m_start.strftime("%Y-%m"),
            revenue=rev.gross,
            fixed_costs=fix.total,
            variable_expenses=var.total,
            taxes=tax.total,
            net_profit=_net_profit(rev.gross, fix.total, var.total, tax.total),
        ))
        cursor_first = advance_month(cursor_first)

    return PlatformMonthlyDREResponse(months=items)


def compute_platform_cash_flow(
    session: Session, *, start: date, end: date,
) -> PlatformCashFlowResponse:
    """Fluxo de caixa diário da plataforma."""
    start_dt, end_dt = _period_dt_bounds(start, end)

    inflow_rows = session.exec(
        select(
            func.date(PlatformPayment.paid_at),
            func.coalesce(func.sum(PlatformPayment.amount), 0.0),
        )
        .where(
            PlatformPayment.status == PlatformPaymentStatus.CONFIRMED,
            PlatformPayment.paid_at >= start_dt,
            PlatformPayment.paid_at <= end_dt,
        )
        .group_by(func.date(PlatformPayment.paid_at))
    ).all()

    outflow_rows = session.exec(
        select(PlatformExpense.expense_date, func.coalesce(func.sum(PlatformExpense.amount), 0.0))
        .where(
            PlatformExpense.expense_date >= start,
            PlatformExpense.expense_date <= end,
        )
        .group_by(PlatformExpense.expense_date)
    ).all()

    by_date: dict[date, dict[str, float]] = {}
    for d, amt in inflow_rows:
        if d is None:
            continue
        d_key = d if isinstance(d, date) else date.fromisoformat(str(d))
        by_date.setdefault(d_key, {"in": 0.0, "out": 0.0})["in"] = float(amt or 0.0)
    for d, amt in outflow_rows:
        if d is None:
            continue
        by_date.setdefault(d, {"in": 0.0, "out": 0.0})["out"] = float(amt or 0.0)

    items: list[CashFlowItem] = []
    balance = 0.0
    total_in = 0.0
    total_out = 0.0
    for d in sorted(by_date.keys()):
        v = by_date[d]
        balance += v["in"] - v["out"]
        total_in += v["in"]
        total_out += v["out"]
        items.append(CashFlowItem(
            date=d,
            inflow=round(v["in"], 2),
            outflow=round(v["out"], 2),
            balance=round(balance, 2),
        ))

    return PlatformCashFlowResponse(
        period=Period(start=start, end=end),
        items=items,
        total_inflow=round(total_in, 2),
        total_outflow=round(total_out, 2),
        net_balance=round(total_in - total_out, 2),
    )
