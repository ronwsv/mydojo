"""
Testes do financial_service — state machine de webhook e geração de mensalidades.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_financial_service -v
"""

import unittest
from datetime import date, datetime
from typing import Optional

from sqlmodel import Session, SQLModel, create_engine

from app.models.financial import BillingType, Invoice, InvoiceStatus, InvoiceType
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant
from app.services.financial_service import (
    FinancialError,
    generate_monthly_invoices_local,
    mark_invoice_paid,
    resolve_webhook_status,
    sync_overdue_invoices,
)


# ---------------------------------------------------------------------------
# Fixtures SQLite in-memory
# ---------------------------------------------------------------------------

def _engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    # Importa todos os modelos que possuem FKs entre si para que SQLModel
    # registre as tabelas antes de chamar create_all.
    import app.models.financial  # noqa: F401
    import app.models.student    # noqa: F401
    import app.models.tenant     # noqa: F401
    SQLModel.metadata.create_all(engine)
    return engine


def _seed(session: Session) -> tuple[Tenant, Student]:
    tenant = Tenant(name="Escola Teste", subdomain="teste", contact_email="escola@teste.com")
    session.add(tenant)
    session.flush()

    student = Student(
        tenant_id=tenant.id,
        full_name="Aluno Teste",
        phone="11999999999",
        status=StudentStatus.ACTIVE,
        contract_type=ContractType.MONTHLY,
        monthly_value=500.0,
        billing_day=10,
    )
    session.add(student)
    session.commit()
    session.refresh(tenant)
    session.refresh(student)
    return tenant, student


def _invoice(session: Session, tenant_id: int, student_id: int,
             status: InvoiceStatus = InvoiceStatus.PENDING,
             due_date: Optional[date] = None,
             reference_month: Optional[str] = None) -> Invoice:
    inv = Invoice(
        tenant_id=tenant_id,
        student_id=student_id,
        amount=500.0,
        invoice_type=InvoiceType.MONTHLY,
        billing_type=BillingType.PIX,
        status=status,
        due_date=due_date or date(2025, 1, 10),
        reference_month=reference_month or "2025-01",
    )
    session.add(inv)
    session.commit()
    session.refresh(inv)
    return inv


# ---------------------------------------------------------------------------
# Testes da state machine pura (sem DB)
# ---------------------------------------------------------------------------

class TestResolveWebhookStatus(unittest.TestCase):

    # PAYMENT_RECEIVED
    def test_received_pending_to_paid(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PENDING, "PAYMENT_RECEIVED")
        self.assertEqual(target, InvoiceStatus.PAID)
        self.assertEqual(reason, "apply")

    def test_received_overdue_to_paid(self):
        target, reason = resolve_webhook_status(InvoiceStatus.OVERDUE, "PAYMENT_RECEIVED")
        self.assertEqual(target, InvoiceStatus.PAID)
        self.assertEqual(reason, "apply")

    def test_received_paid_is_idempotent(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PAID, "PAYMENT_RECEIVED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_received_cancelled_is_invalid(self):
        target, reason = resolve_webhook_status(InvoiceStatus.CANCELLED, "PAYMENT_RECEIVED")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    # PAYMENT_OVERDUE
    def test_overdue_pending_to_overdue(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PENDING, "PAYMENT_OVERDUE")
        self.assertEqual(target, InvoiceStatus.OVERDUE)
        self.assertEqual(reason, "apply")

    def test_overdue_already_overdue_is_idempotent(self):
        target, reason = resolve_webhook_status(InvoiceStatus.OVERDUE, "PAYMENT_OVERDUE")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_overdue_on_paid_is_invalid(self):
        # Vetor de ataque: desfazer pagamento via webhook comprometido
        target, reason = resolve_webhook_status(InvoiceStatus.PAID, "PAYMENT_OVERDUE")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    def test_overdue_on_cancelled_is_invalid(self):
        target, reason = resolve_webhook_status(InvoiceStatus.CANCELLED, "PAYMENT_OVERDUE")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    # PAYMENT_DELETED / PAYMENT_REFUNDED
    def test_deleted_pending_to_cancelled(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PENDING, "PAYMENT_DELETED")
        self.assertEqual(target, InvoiceStatus.CANCELLED)
        self.assertEqual(reason, "apply")

    def test_refunded_paid_to_cancelled(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PAID, "PAYMENT_REFUNDED")
        self.assertEqual(target, InvoiceStatus.CANCELLED)
        self.assertEqual(reason, "apply")

    def test_deleted_paid_stays_paid(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PAID, "PAYMENT_DELETED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_deleted_already_cancelled_is_idempotent(self):
        target, reason = resolve_webhook_status(InvoiceStatus.CANCELLED, "PAYMENT_DELETED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    # Eventos desconhecidos
    def test_unknown_event(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PENDING, "PAYMENT_CREATED")
        self.assertIsNone(target)
        self.assertEqual(reason, "unknown_event")

    def test_empty_event(self):
        target, reason = resolve_webhook_status(InvoiceStatus.PENDING, "")
        self.assertIsNone(target)
        self.assertEqual(reason, "unknown_event")


# ---------------------------------------------------------------------------
# Testes com banco in-memory
# ---------------------------------------------------------------------------

class TestMarkInvoicePaid(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()
        self.session = Session(self.engine)
        self.tenant, self.student = _seed(self.session)

    def tearDown(self):
        self.session.close()

    def test_marks_pending_as_paid(self):
        inv = _invoice(self.session, self.tenant.id, self.student.id)
        result = mark_invoice_paid(inv.id, self.tenant.id, None, None, self.session)
        self.assertEqual(result.status, InvoiceStatus.PAID)
        self.assertIsNotNone(result.paid_at)
        self.assertEqual(result.paid_amount, inv.amount)

    def test_mark_already_paid_raises(self):
        inv = _invoice(self.session, self.tenant.id, self.student.id, InvoiceStatus.PAID)
        with self.assertRaises(FinancialError) as ctx:
            mark_invoice_paid(inv.id, self.tenant.id, None, None, self.session)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_mark_cancelled_raises(self):
        inv = _invoice(self.session, self.tenant.id, self.student.id, InvoiceStatus.CANCELLED)
        with self.assertRaises(FinancialError) as ctx:
            mark_invoice_paid(inv.id, self.tenant.id, None, None, self.session)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_custom_paid_amount(self):
        inv = _invoice(self.session, self.tenant.id, self.student.id)
        result = mark_invoice_paid(inv.id, self.tenant.id, None, 450.0, self.session)
        self.assertEqual(result.paid_amount, 450.0)

    def test_defaulter_cleared_after_paying_last_overdue(self):
        # Aluno inadimplente com uma única fatura vencida
        self.student.status = StudentStatus.DEFAULTER
        self.session.add(self.student)
        self.session.commit()

        inv = _invoice(self.session, self.tenant.id, self.student.id, InvoiceStatus.OVERDUE)
        mark_invoice_paid(inv.id, self.tenant.id, None, None, self.session)

        self.session.refresh(self.student)
        self.assertEqual(self.student.status, StudentStatus.ACTIVE)

    def test_defaulter_stays_when_another_overdue_exists(self):
        self.student.status = StudentStatus.DEFAULTER
        self.session.add(self.student)
        # Segunda fatura vencida que não será paga
        _invoice(self.session, self.tenant.id, self.student.id, InvoiceStatus.OVERDUE,
                 due_date=date(2025, 2, 10), reference_month="2025-02")
        self.session.commit()

        inv = _invoice(self.session, self.tenant.id, self.student.id, InvoiceStatus.OVERDUE,
                       due_date=date(2025, 3, 10), reference_month="2025-03")
        mark_invoice_paid(inv.id, self.tenant.id, None, None, self.session)

        self.session.refresh(self.student)
        self.assertEqual(self.student.status, StudentStatus.DEFAULTER)


class TestSyncOverdueInvoices(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()
        self.session = Session(self.engine)
        self.tenant, self.student = _seed(self.session)

    def tearDown(self):
        self.session.close()

    def test_pending_past_due_becomes_overdue(self):
        inv = _invoice(self.session, self.tenant.id, self.student.id,
                       due_date=date(2020, 1, 10))
        result = sync_overdue_invoices(self.tenant.id, self.session)
        self.session.refresh(inv)
        self.assertEqual(inv.status, InvoiceStatus.OVERDUE)
        self.assertEqual(result["updated_invoices"], 1)

    def test_future_invoice_not_affected(self):
        inv = _invoice(self.session, self.tenant.id, self.student.id,
                       due_date=date(2099, 12, 31))
        sync_overdue_invoices(self.tenant.id, self.session)
        self.session.refresh(inv)
        self.assertEqual(inv.status, InvoiceStatus.PENDING)

    def test_active_student_becomes_defaulter(self):
        _invoice(self.session, self.tenant.id, self.student.id,
                 due_date=date(2020, 1, 10))
        sync_overdue_invoices(self.tenant.id, self.session)
        self.session.refresh(self.student)
        self.assertEqual(self.student.status, StudentStatus.DEFAULTER)

    def test_no_invoices_returns_zero(self):
        result = sync_overdue_invoices(self.tenant.id, self.session)
        self.assertEqual(result["updated_invoices"], 0)
        self.assertEqual(result["updated_students"], 0)


class TestGenerateMonthlyInvoices(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()
        self.session = Session(self.engine)
        self.tenant, self.student = _seed(self.session)

    def tearDown(self):
        self.session.close()

    def test_creates_invoice_for_active_monthly_student(self):
        created, skipped, errors = generate_monthly_invoices_local(
            self.tenant.id, "2025-06", BillingType.PIX, None, self.session
        )
        self.assertEqual(len(created), 1)
        self.assertEqual(skipped, 0)
        self.assertEqual(errors, 0)

    def test_skips_when_invoice_already_exists(self):
        _invoice(self.session, self.tenant.id, self.student.id,
                 reference_month="2025-06")
        created, skipped, errors = generate_monthly_invoices_local(
            self.tenant.id, "2025-06", BillingType.PIX, None, self.session
        )
        self.assertEqual(len(created), 0)
        self.assertEqual(skipped, 1)

    def test_counts_error_when_no_monthly_value(self):
        self.student.monthly_value = None
        self.session.add(self.student)
        self.session.commit()
        created, skipped, errors = generate_monthly_invoices_local(
            self.tenant.id, "2025-06", BillingType.PIX, None, self.session
        )
        self.assertEqual(len(created), 0)
        self.assertEqual(errors, 1)

    def test_empty_when_no_active_students(self):
        self.student.status = StudentStatus.INACTIVE
        self.session.add(self.student)
        self.session.commit()
        created, skipped, errors = generate_monthly_invoices_local(
            self.tenant.id, "2025-06", BillingType.PIX, None, self.session
        )
        self.assertEqual(len(created), 0)
        self.assertEqual(skipped, 0)
        self.assertEqual(errors, 0)

    def test_due_date_respects_billing_day(self):
        # billing_day = 10 (do _seed)
        created, _, _ = generate_monthly_invoices_local(
            self.tenant.id, "2025-06", BillingType.PIX, None, self.session
        )
        inv = self.session.get(Invoice, created[0])
        self.assertEqual(inv.due_date.day, 10)

    def test_due_date_clamped_to_last_day_of_month(self):
        # billing_day = 31, mas fevereiro tem 28 dias
        self.student.billing_day = 31
        self.session.add(self.student)
        self.session.commit()
        created, _, _ = generate_monthly_invoices_local(
            self.tenant.id, "2025-02", BillingType.PIX, None, self.session
        )
        inv = self.session.get(Invoice, created[0])
        self.assertEqual(inv.due_date.day, 28)

    def test_override_billing_day(self):
        created, _, _ = generate_monthly_invoices_local(
            self.tenant.id, "2025-06", BillingType.PIX, 5, self.session
        )
        inv = self.session.get(Invoice, created[0])
        self.assertEqual(inv.due_date.day, 5)


if __name__ == "__main__":
    unittest.main()
