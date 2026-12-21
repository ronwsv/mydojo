"""
Testes do fluxo de caixa projetado.

Roda com:
  docker compose -f docker-compose.dev.yml exec backend python -m unittest tests.test_cash_flow -v
"""
import unittest
from datetime import date, datetime

from sqlmodel import Session, SQLModel, create_engine

from app.models import (  # noqa: F401  registra todas as tabelas/relacionamentos
    certificate, contract, notification, platform, schedule, site, support, user,
)
from app.models.financial import (
    Expense, Invoice, InvoiceStatus, RecurringExpense,
)
from app.models.student import Student
from app.models.tenant import Tenant
from app.services.cash_flow_service import build_cash_flow, get_cash_flow

TODAY = date(2026, 3, 15)


def inv(status, due, amount=100.0, paid_at=None, paid_amount=None):
    return Invoice(tenant_id=1, student_id=1, amount=amount, due_date=due,
                   status=status, paid_at=paid_at, paid_amount=paid_amount)


def exp(amount, d, status="paid", paid_at=None, recurring_id=None):
    return Expense(tenant_id=1, description="x", amount=amount, expense_date=d,
                   status=status, paid_at=paid_at, recurring_id=recurring_id)


def rec(day=10, start=date(2026, 1, 1), end=None, amount=500.0, id=1, active=True):
    return RecurringExpense(id=id, tenant_id=1, description="Prof", amount=amount,
                            day_of_month=day, start_date=start, end_date=end, is_active=active)


def by_month(cf):
    return {m.month: m for m in cf.months}


class BuildCashFlowTests(unittest.TestCase):
    def test_empty_months_are_zero_and_window_size(self):
        cf = build_cash_flow([], [], [], TODAY, past=3, future=6)
        self.assertEqual(len(cf.months), 10)
        self.assertEqual(cf.months[0].month, "2025-12")
        self.assertEqual(cf.months[-1].month, "2026-09")
        self.assertTrue(all(m.balance == 0 and m.cumulative_balance == 0 for m in cf.months))
        self.assertFalse(by_month(cf)["2026-03"].is_future)
        self.assertTrue(by_month(cf)["2026-04"].is_future)

    def test_invoice_buckets_and_ignored_statuses(self):
        invoices = [
            inv(InvoiceStatus.PAID, date(2026, 2, 5), 100, paid_at=datetime(2026, 2, 10, 12), paid_amount=95),
            inv(InvoiceStatus.PAID, date(2026, 2, 5), 80, paid_at=datetime(2026, 2, 10, 12)),  # sem paid_amount -> amount
            inv(InvoiceStatus.PAID, date(2026, 2, 5), 70, paid_at=datetime(2026, 2, 10, 12), paid_amount=0),  # pro bono
            inv(InvoiceStatus.PENDING, date(2026, 4, 5), 200),
            inv(InvoiceStatus.OVERDUE, date(2026, 3, 1), 50),
            inv(InvoiceStatus.CANCELLED, date(2026, 4, 5), 999),
            inv(InvoiceStatus.PENDING_CANCEL, date(2026, 4, 5), 999),
        ]
        m = by_month(build_cash_flow(invoices, [], [], TODAY, 3, 6))
        self.assertEqual(m["2026-02"].income_realized, 175)
        self.assertEqual(m["2026-04"].income_expected, 200)
        self.assertEqual(m["2026-03"].income_overdue, 50)
        self.assertEqual(m["2026-04"].balance, 200)

    def test_paid_at_uses_sao_paulo_month(self):
        # 01/04 01:00 UTC = 31/03 22:00 SP -> conta em marco
        i = inv(InvoiceStatus.PAID, date(2026, 3, 31), 100, paid_at=datetime(2026, 4, 1, 1, 0), paid_amount=100)
        m = by_month(build_cash_flow([i], [], [], TODAY, 3, 6))
        self.assertEqual(m["2026-03"].income_realized, 100)
        self.assertEqual(m["2026-04"].income_realized, 0)

    def test_expenses_paid_pending_and_legacy(self):
        expenses = [
            exp(300, date(2026, 2, 5)),                                      # legado: sem paid_at -> expense_date
            exp(100, date(2026, 1, 5), paid_at=datetime(2026, 2, 20, 15)),   # pago em fevereiro
            exp(400, date(2026, 5, 5), status="pending"),
        ]
        m = by_month(build_cash_flow([], expenses, [], TODAY, 3, 6))
        self.assertEqual(m["2026-02"].expense_realized, 400)
        self.assertEqual(m["2026-05"].expense_expected, 400)
        self.assertEqual(m["2026-05"].balance, -400)

    def test_cumulative_balance(self):
        invoices = [inv(InvoiceStatus.PENDING, date(2026, 4, 5), 1000)]
        expenses = [exp(300, date(2026, 4, 5), status="pending"), exp(200, date(2026, 5, 5), status="pending")]
        m = by_month(build_cash_flow(invoices, expenses, [], TODAY, 3, 6))
        self.assertEqual(m["2026-04"].cumulative_balance, 700)
        self.assertEqual(m["2026-05"].cumulative_balance, 500)

    def test_recurring_projects_from_current_month_only(self):
        m = by_month(build_cash_flow([], [], [rec()], TODAY, 3, 6))
        self.assertEqual(m["2026-02"].expense_expected, 0)   # passado nao projeta
        self.assertEqual(m["2026-03"].expense_expected, 500)
        self.assertEqual(m["2026-09"].expense_expected, 500)

    def test_recurring_with_end_date_and_start_date(self):
        r = rec(day=10, start=date(2026, 5, 1), end=date(2026, 7, 9))  # jul/10 passa do fim
        m = by_month(build_cash_flow([], [], [r], TODAY, 3, 6))
        self.assertEqual(m["2026-04"].expense_expected, 0)
        self.assertEqual(m["2026-05"].expense_expected, 500)
        self.assertEqual(m["2026-06"].expense_expected, 500)
        self.assertEqual(m["2026-07"].expense_expected, 0)

    def test_recurring_day_31_clips_to_month_end(self):
        # fev/2026 tem 28 dias; abril tem 30
        r = rec(day=31, start=date(2026, 2, 28), end=date(2026, 4, 30))
        m = by_month(build_cash_flow([], [], [r], date(2026, 2, 10), 0, 3))
        self.assertEqual(m["2026-02"].expense_expected, 500)  # 28/02 >= inicio
        self.assertEqual(m["2026-03"].expense_expected, 500)  # 31/03
        self.assertEqual(m["2026-04"].expense_expected, 500)  # 30/04 <= fim
        self.assertEqual(m["2026-05"].expense_expected, 0)

    def test_recurring_day_31_in_leap_february(self):
        r = rec(day=31, start=date(2028, 2, 29))
        m = by_month(build_cash_flow([], [], [r], date(2028, 2, 1), 0, 1))
        self.assertEqual(m["2028-02"].expense_expected, 500)  # ocorre em 29/02

    def test_launched_recurring_not_counted_twice(self):
        launched = exp(500, date(2026, 4, 10), status="pending", recurring_id=1)
        m = by_month(build_cash_flow([], [launched], [rec()], TODAY, 3, 6))
        self.assertEqual(m["2026-04"].expense_expected, 500)  # so a real, sem a projecao
        self.assertEqual(m["2026-05"].expense_expected, 500)  # outros meses seguem projetados

    def test_inactive_recurring_ignored(self):
        m = by_month(build_cash_flow([], [], [rec(active=False)], TODAY, 3, 6))
        self.assertEqual(m["2026-04"].expense_expected, 0)


class WebhookPaidAtTests(unittest.TestCase):
    def test_payment_on_day_1_counts_in_that_month(self):
        """Regressão: clientPaymentDate=01/04 virava 31/03 21h SP e caía em março."""
        from app.services.financial_service import apply_webhook_payment
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        SQLModel.metadata.create_all(engine)
        with Session(engine) as s:
            i = Invoice(tenant_id=1, student_id=1, amount=100, due_date=date(2026, 4, 1),
                        status=InvoiceStatus.PENDING)
            apply_webhook_payment(i, InvoiceStatus.PAID,
                                  {"value": 100, "netValue": 98, "clientPaymentDate": "2026-04-01"}, s)
            m = by_month(build_cash_flow([i], [], [], date(2026, 4, 15), 1, 1))
            self.assertEqual(m["2026-04"].income_realized, 98)
            self.assertEqual(m["2026-03"].income_realized, 0)


class TenantIsolationTests(unittest.TestCase):
    def test_other_tenant_data_is_ignored(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        SQLModel.metadata.create_all(engine)
        from app.core.timezone import today_sp
        today = today_sp()
        with Session(engine) as s:
            for tid in (1, 2):
                s.add(Tenant(id=tid, name=f"T{tid}", subdomain=f"t{tid}", contact_email=f"t{tid}@x.com"))
            s.commit()
            for tid in (1, 2):
                s.add(Student(id=tid, tenant_id=tid, full_name=f"A{tid}", email=f"a{tid}@x.com"))
            s.commit()
            s.add(Invoice(tenant_id=1, student_id=1, amount=100, due_date=today, status=InvoiceStatus.PENDING))
            s.add(Invoice(tenant_id=2, student_id=2, amount=999, due_date=today, status=InvoiceStatus.PENDING))
            s.add(Expense(tenant_id=2, description="x", amount=777, expense_date=today))
            s.add(RecurringExpense(tenant_id=2, description="r", amount=555, day_of_month=1,
                                   start_date=date(2020, 1, 1)))
            s.commit()
            cur = by_month(get_cash_flow(1, s, 0, 1))[today.strftime("%Y-%m")]
            self.assertEqual(cur.income_expected, 100)
            self.assertEqual(cur.expense_realized + cur.expense_expected, 0)


if __name__ == "__main__":
    unittest.main()
