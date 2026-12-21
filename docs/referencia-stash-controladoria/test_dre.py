"""
Testes do service de DRE (app/services/dre.py).

Foco: corretude do cálculo, isolamento entre tenants, edge cases (período vazio,
divisão por zero na margem). Usa SQLite em memória para isolar do Postgres real.

Roda com:
  docker exec meuadm_backend python -m unittest tests.test_dre -v
"""

import unittest
from datetime import date, datetime, timedelta

from sqlmodel import Session, SQLModel, create_engine

from app.models.financial import (
    BillingType,
    CostType,
    Expense,
    ExpenseCategory,
    Invoice,
    InvoiceStatus,
    InvoiceType,
)
from app.services.dre import compute_cash_flow, compute_dre, compute_monthly_dre


def _make_engine():
    """Cria engine SQLite em memória com todas as tabelas necessárias."""
    # Importação garantida dos models para que metadata conheça-os
    from app.models import (  # noqa: F401
        contract, contract_modality, financial, notification, platform,
        schedule, site, student, tenant, user,
    )
    engine = create_engine("sqlite:///:memory:", echo=False)
    SQLModel.metadata.create_all(engine)
    return engine


def _make_tenant(session: Session, *, tenant_id: int = 1, subdomain: str = "test"):
    """Cria um tenant mínimo (apenas para satisfazer FK)."""
    from app.models.tenant import PlanType, SubscriptionStatus, Tenant
    tenant = Tenant(
        id=tenant_id,
        name=f"Test {tenant_id}",
        subdomain=f"{subdomain}{tenant_id}",
        contact_email=f"owner{tenant_id}@example.com",
        plan=PlanType.BASIC,
        subscription_status=SubscriptionStatus.ACTIVE,
    )
    session.add(tenant)
    session.commit()
    return tenant


def _make_student(session: Session, *, tenant_id: int, student_id: int):
    """Aluno mínimo para satisfazer FK em Invoice."""
    from app.models.student import ContractType, Language, LanguageLevel, Student, StudentStatus
    s = Student(
        id=student_id,
        tenant_id=tenant_id,
        full_name=f"Aluno {student_id}",
        email=f"aluno{student_id}@example.com",
        language=Language.ENGLISH,
        level=LanguageLevel.B1,
        contract_type=ContractType.MONTHLY,
        status=StudentStatus.ACTIVE,
    )
    session.add(s)
    session.commit()
    return s


def _add_paid_invoice(
    session: Session, *, tenant_id: int, student_id: int,
    amount: float, paid_at: datetime,
    invoice_type: InvoiceType = InvoiceType.MONTHLY,
):
    inv = Invoice(
        tenant_id=tenant_id,
        student_id=student_id,
        amount=amount,
        paid_amount=amount,
        invoice_type=invoice_type,
        billing_type=BillingType.PIX,
        due_date=paid_at.date(),
        paid_at=paid_at,
        status=InvoiceStatus.PAID,
        reference_month=paid_at.strftime("%Y-%m"),
    )
    session.add(inv)
    session.commit()
    return inv


def _add_expense(
    session: Session, *, tenant_id: int,
    amount: float, expense_date: date,
    category: ExpenseCategory, cost_type: CostType,
):
    e = Expense(
        tenant_id=tenant_id,
        description=f"{category.value}-{cost_type.value}",
        amount=amount,
        category=category,
        cost_type=cost_type,
        expense_date=expense_date,
    )
    session.add(e)
    session.commit()
    return e


# ---------------------------------------------------------------------------
# Testes
# ---------------------------------------------------------------------------

class TestComputeDRE(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.session = Session(self.engine)
        _make_tenant(self.session, tenant_id=1)
        _make_student(self.session, tenant_id=1, student_id=10)

    def tearDown(self):
        self.session.close()

    def test_empty_period_returns_zeros_and_null_margin(self):
        """Período sem dados → tudo zero e margem é None (evita divisão por zero)."""
        dre = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 1, 1), end=date(2026, 1, 31),
            include_comparison=False,
        )
        self.assertEqual(dre.revenue.gross, 0.0)
        self.assertEqual(dre.revenue.paid_count, 0)
        self.assertEqual(dre.fixed_costs.total, 0.0)
        self.assertEqual(dre.variable_expenses.total, 0.0)
        self.assertEqual(dre.taxes.total, 0.0)
        self.assertEqual(dre.net_profit, 0.0)
        self.assertIsNone(dre.profit_margin)

    def test_full_dre_math(self):
        """Caminho feliz: receita - fixos - variáveis - impostos = lucro líquido."""
        ref = datetime(2026, 4, 15, 10, 0)
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=1000.0, paid_at=ref)
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=500.0,
                          paid_at=ref + timedelta(days=2), invoice_type=InvoiceType.SINGLE)
        _add_expense(self.session, tenant_id=1, amount=200.0, expense_date=date(2026, 4, 5),
                     category=ExpenseCategory.RENT, cost_type=CostType.FIXED)
        _add_expense(self.session, tenant_id=1, amount=80.0, expense_date=date(2026, 4, 10),
                     category=ExpenseCategory.MARKETING, cost_type=CostType.VARIABLE)
        _add_expense(self.session, tenant_id=1, amount=120.0, expense_date=date(2026, 4, 20),
                     category=ExpenseCategory.TAX, cost_type=CostType.VARIABLE)

        dre = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=False,
        )
        self.assertEqual(dre.revenue.gross, 1500.0)
        self.assertEqual(dre.revenue.paid_count, 2)
        self.assertEqual(dre.fixed_costs.total, 200.0)
        self.assertEqual(dre.variable_expenses.total, 80.0)
        self.assertEqual(dre.taxes.total, 120.0)
        self.assertEqual(dre.net_profit, 1500.0 - 200.0 - 80.0 - 120.0)  # 1100
        # margin = 1100/1500 = 0.7333...
        self.assertAlmostEqual(dre.profit_margin, 0.7333, places=4)

        # breakdown_by_type contém ambos os tipos
        types = {t.type for t in dre.revenue.breakdown_by_type}
        self.assertIn(InvoiceType.MONTHLY, types)
        self.assertIn(InvoiceType.SINGLE, types)

    def test_tax_category_excluded_from_fixed_or_variable(self):
        """Despesa categoria=TAX nunca conta como custo fixo nem variável, mesmo
        que cost_type seja FIXED — vai apenas para `taxes`."""
        _add_expense(self.session, tenant_id=1, amount=300.0, expense_date=date(2026, 4, 10),
                     category=ExpenseCategory.TAX, cost_type=CostType.FIXED)
        dre = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=False,
        )
        self.assertEqual(dre.fixed_costs.total, 0.0)
        self.assertEqual(dre.variable_expenses.total, 0.0)
        self.assertEqual(dre.taxes.total, 300.0)

    def test_tenant_isolation(self):
        """Despesa/invoice de outro tenant nunca aparece no DRE deste tenant."""
        _make_tenant(self.session, tenant_id=2, subdomain="other")
        _make_student(self.session, tenant_id=2, student_id=20)

        # Tenant 1: receita 100
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=100.0,
                          paid_at=datetime(2026, 4, 15))
        # Tenant 2: receita 9999 e despesa enorme — não deve aparecer no DRE do tenant 1
        _add_paid_invoice(self.session, tenant_id=2, student_id=20, amount=9999.0,
                          paid_at=datetime(2026, 4, 15))
        _add_expense(self.session, tenant_id=2, amount=5000.0, expense_date=date(2026, 4, 10),
                     category=ExpenseCategory.RENT, cost_type=CostType.FIXED)

        dre1 = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=False,
        )
        self.assertEqual(dre1.revenue.gross, 100.0)
        self.assertEqual(dre1.fixed_costs.total, 0.0)

        dre2 = compute_dre(
            self.session, tenant_id=2,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=False,
        )
        self.assertEqual(dre2.revenue.gross, 9999.0)
        self.assertEqual(dre2.fixed_costs.total, 5000.0)

    def test_only_paid_invoices_count_in_revenue(self):
        """Invoices PENDING/OVERDUE/CANCELLED não entram em receita."""
        # Tipos diferentes para não bater na unique constraint (student, month, type)
        type_for = {
            InvoiceStatus.PENDING:   InvoiceType.MONTHLY,
            InvoiceStatus.OVERDUE:   InvoiceType.PACKAGE,
            InvoiceStatus.CANCELLED: InvoiceType.SINGLE,
        }
        for status, itype in type_for.items():
            inv = Invoice(
                tenant_id=1, student_id=10, amount=999.0,
                invoice_type=itype, billing_type=BillingType.PIX,
                due_date=date(2026, 4, 15),
                status=status,
                reference_month="2026-04",
            )
            self.session.add(inv)
        self.session.commit()

        dre = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=False,
        )
        self.assertEqual(dre.revenue.gross, 0.0)
        self.assertEqual(dre.revenue.paid_count, 0)

    def test_paid_amount_overrides_amount_when_present(self):
        """Receita usa paid_amount quando preenchido (desconto/multa)."""
        inv = Invoice(
            tenant_id=1, student_id=10, amount=1000.0, paid_amount=950.0,
            invoice_type=InvoiceType.MONTHLY, billing_type=BillingType.PIX,
            due_date=date(2026, 4, 15),
            paid_at=datetime(2026, 4, 16),
            status=InvoiceStatus.PAID,
            reference_month="2026-04",
        )
        self.session.add(inv)
        self.session.commit()

        dre = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=False,
        )
        self.assertEqual(dre.revenue.gross, 950.0)

    def test_comparison_previous_period(self):
        """Comparativo é calculado vs período de mesma duração imediatamente anterior."""
        # Período atual abr/2026: 100
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=100.0,
                          paid_at=datetime(2026, 4, 15))
        # Período anterior mar/2026: 50
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=50.0,
                          paid_at=datetime(2026, 3, 15))

        dre = compute_dre(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
            include_comparison=True,
        )
        self.assertIsNotNone(dre.comparison_previous_period)
        # delta = (100 - 50) / 50 = 1.0 (100% de crescimento)
        self.assertEqual(dre.comparison_previous_period.revenue_delta_pct, 1.0)


class TestCashFlow(unittest.TestCase):
    def setUp(self):
        self.engine = _make_engine()
        self.session = Session(self.engine)
        _make_tenant(self.session, tenant_id=1)
        _make_student(self.session, tenant_id=1, student_id=10)

    def tearDown(self):
        self.session.close()

    def test_cash_flow_aggregates_per_day(self):
        # invoice_type diferente para não bater na unique constraint do mesmo mês
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=200.0,
                          paid_at=datetime(2026, 4, 1, 10, 0),
                          invoice_type=InvoiceType.MONTHLY)
        _add_paid_invoice(self.session, tenant_id=1, student_id=10, amount=300.0,
                          paid_at=datetime(2026, 4, 1, 14, 0),
                          invoice_type=InvoiceType.SINGLE)
        _add_expense(self.session, tenant_id=1, amount=100.0, expense_date=date(2026, 4, 2),
                     category=ExpenseCategory.RENT, cost_type=CostType.FIXED)

        cf = compute_cash_flow(
            self.session, tenant_id=1,
            start=date(2026, 4, 1), end=date(2026, 4, 30),
        )
        self.assertEqual(cf.total_inflow, 500.0)
        self.assertEqual(cf.total_outflow, 100.0)
        self.assertEqual(cf.net_balance, 400.0)
        # Saldo acumulado no último item deve bater com net_balance
        self.assertEqual(cf.items[-1].balance, 400.0)


if __name__ == "__main__":
    unittest.main()
