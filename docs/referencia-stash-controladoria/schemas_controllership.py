"""
Schemas do módulo de Controladoria — DRE, monthly DRE, fluxo de caixa.

Estrutura do DRE (formato simplificado, EBITDA-like):

    (+) Receita Bruta             [Invoice.paid_amount onde status=PAID e paid_at no período]
    (-) Custos Fixos              [Expense.cost_type=FIXED, exceto categoria=tax]
    (-) Despesas Variáveis        [Expense.cost_type=VARIABLE, exceto categoria=tax]
    (-) Impostos                  [Expense.category=TAX]
    = Lucro Líquido

`gross_revenue_taxes` é reservado para futura migração ao formato contábil pleno
(Receita Bruta -> Deduções de receita -> Receita Líquida -> ...) sem quebrar a API.
"""

from datetime import date
from typing import Optional

from pydantic import BaseModel

from app.models.financial import ExpenseCategory, InvoiceType


class Period(BaseModel):
    start: date
    end: date


class RevenueByType(BaseModel):
    type: InvoiceType
    amount: float


class RevenueBlock(BaseModel):
    gross: float
    paid_count: int
    breakdown_by_type: list[RevenueByType]


class CategoryBreakdown(BaseModel):
    category: ExpenseCategory
    amount: float


class CostBlock(BaseModel):
    total: float
    breakdown_by_category: list[CategoryBreakdown]


class TaxBlock(BaseModel):
    total: float
    # Reservado para futura separação de impostos sobre receita (PIS/COFINS/ISS) vs operacionais.
    gross_revenue_taxes: float = 0.0


class PeriodComparison(BaseModel):
    revenue_delta_pct: Optional[float] = None
    net_profit_delta_pct: Optional[float] = None


class DREResponse(BaseModel):
    period: Period
    revenue: RevenueBlock
    fixed_costs: CostBlock
    variable_expenses: CostBlock
    taxes: TaxBlock
    net_profit: float
    profit_margin: Optional[float]  # null quando revenue.gross == 0
    comparison_previous_period: Optional[PeriodComparison] = None


class MonthlyDREItem(BaseModel):
    month: str  # "YYYY-MM"
    revenue: float
    fixed_costs: float
    variable_expenses: float
    taxes: float
    net_profit: float


class MonthlyDREResponse(BaseModel):
    months: list[MonthlyDREItem]


class CashFlowItem(BaseModel):
    date: date
    inflow: float
    outflow: float
    balance: float  # acumulado no período


class CashFlowResponse(BaseModel):
    period: Period
    items: list[CashFlowItem]
    total_inflow: float
    total_outflow: float
    net_balance: float


# ---------------------------------------------------------------------------
# Visão plataforma (cross-tenant)
# Receita = PlatformPayment (assinatura SaaS escola->plataforma).
# Despesas = PlatformExpense (operação da plataforma).
# Schemas espelham os de tenant; mudam só onde a dimensão difere (plano vs tipo).
# ---------------------------------------------------------------------------

class PlatformRevenueByPlan(BaseModel):
    plan: str          # basic | standard | pro
    amount: float


class PlatformRevenueBlock(BaseModel):
    gross: float
    paid_count: int
    breakdown_by_plan: list[PlatformRevenueByPlan]


class PlatformDREResponse(BaseModel):
    period: Period
    revenue: PlatformRevenueBlock
    fixed_costs: CostBlock
    variable_expenses: CostBlock
    taxes: TaxBlock
    net_profit: float
    profit_margin: Optional[float]
    comparison_previous_period: Optional[PeriodComparison] = None


class PlatformMonthlyDREItem(BaseModel):
    month: str
    revenue: float
    fixed_costs: float
    variable_expenses: float
    taxes: float
    net_profit: float


class PlatformMonthlyDREResponse(BaseModel):
    months: list[PlatformMonthlyDREItem]


class PlatformCashFlowResponse(BaseModel):
    period: Period
    items: list[CashFlowItem]
    total_inflow: float
    total_outflow: float
    net_balance: float
