"""
Testes de integração — módulo Financial.

Testa os endpoints HTTP reais:
  GET  /api/v1/financial/invoices/
  POST /api/v1/financial/invoices/
  GET  /api/v1/financial/invoices/{id}
  POST /api/v1/financial/invoices/{id}/mark-paid
  POST /api/v1/financial/invoices/{id}/cancel
  POST /api/v1/financial/webhooks/asaas/{token}

Roda com:
  docker exec mydojo_backend python -m unittest tests.integration.test_financial_integration -v
"""

import unittest
from datetime import date, timedelta
from unittest.mock import patch

from sqlmodel import Session

from app.core.config import settings
from app.models.financial import Invoice, InvoiceStatus
from app.models.tenant import SubscriptionStatus, Tenant
from tests.integration.conftest_helpers import (
    TEST_SUBDOMAIN,
    _make_engine,
    auth_headers,
    make_client,
    patch_tenant,
    seed_student,
    seed_tenant,
    seed_user,
    teardown_client,
)


def _fake_tenant(tenant_id: int, subdomain: str = TEST_SUBDOMAIN) -> Tenant:
    return Tenant(
        id=tenant_id,
        name="t",
        subdomain=subdomain,
        contact_email=f"x@{subdomain}.com",
        is_active=True,
        subscription_status=SubscriptionStatus.ACTIVE,
    )


def _seed_invoice(
    session: Session,
    tenant_id: int,
    student_id: int,
    status: InvoiceStatus = InvoiceStatus.PENDING,
    due_date: date = None,
) -> Invoice:
    invoice = Invoice(
        tenant_id=tenant_id,
        student_id=student_id,
        amount=500.0,
        description="Mensalidade teste",
        invoice_type="monthly",
        billing_type="MANUAL",
        due_date=due_date or date.today(),
        status=status,
    )
    session.add(invoice)
    session.commit()
    session.refresh(invoice)
    return invoice


class TestInvoiceList(unittest.TestCase):
    """GET /api/v1/financial/invoices/"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            student = seed_student(s, tenant.id)
            _seed_invoice(s, tenant.id, student.id)
            _seed_invoice(s, tenant.id, student.id, status=InvoiceStatus.PAID)
            self.tenant_id = tenant.id
            self.user_id = user.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def test_list_requires_auth(self):
        resp = self.client.get(
            "/api/v1/financial/invoices/",
            headers={"X-Tenant-Subdomain": TEST_SUBDOMAIN},
        )
        self.assertEqual(resp.status_code, 401)

    def test_list_returns_own_tenant_invoices(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/financial/invoices/", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["total"], 2)
        self.assertEqual(len(resp.json()["items"]), 2)

    def test_list_does_not_return_other_tenant_invoices(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            other_student = seed_student(s, other.id, email="outro@outro.com")
            other_invoice_id = _seed_invoice(s, other.id, other_student.id).id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/financial/invoices/", headers=headers)
        self.assertEqual(resp.status_code, 200)
        ids = [i["id"] for i in resp.json()["items"]]
        self.assertEqual(len(ids), 2)
        self.assertNotIn(other_invoice_id, ids)

    def test_list_status_filter(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get("/api/v1/financial/invoices/?status=paid", headers=headers)
        self.assertEqual(resp.status_code, 200)
        statuses = [i["status"] for i in resp.json()["items"]]
        self.assertTrue(all(s == "paid" for s in statuses))

    def test_list_student_filter(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get(
            f"/api/v1/financial/invoices/?student_id={self.student_id}",
            headers=headers,
        )
        self.assertEqual(resp.status_code, 200)
        student_ids = [i["student_id"] for i in resp.json()["items"]]
        self.assertTrue(all(sid == self.student_id for sid in student_ids))


class TestInvoiceCRUD(unittest.TestCase):
    """POST/GET /api/v1/financial/invoices/ e mark-paid/cancel"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            student = seed_student(s, tenant.id)
            self.tenant_id = tenant.id
            self.user_id = user.id
            self.student_id = student.id
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def _create_payload(self, student_id=None):
        return {
            "student_id": student_id or self.student_id,
            "amount": 350.0,
            "description": "Mensalidade",
            "invoice_type": "monthly",
            "billing_type": "MANUAL",
            "due_date": str(date.today()),
            "reference_month": date.today().strftime("%Y-%m"),
        }

    def test_create_invoice_success(self):
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            "/api/v1/financial/invoices/",
            json=self._create_payload(),
            headers=headers,
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["student_id"], self.student_id)
        self.assertEqual(body["status"], "pending")

    def test_create_requires_owner_or_admin(self):
        from app.models.user import UserRole
        with Session(self.engine) as s:
            teacher = seed_user(
                s, self.tenant_id, role=UserRole.TEACHER, email="prof@t.com"
            )
            teacher_id = teacher.id
        headers = auth_headers(teacher_id, self.tenant_id, role="teacher")
        resp = self.client.post(
            "/api/v1/financial/invoices/",
            json=self._create_payload(),
            headers=headers,
        )
        self.assertEqual(resp.status_code, 403)

    def test_get_invoice_success(self):
        with Session(self.engine) as s:
            inv = _seed_invoice(s, self.tenant_id, self.student_id)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get(f"/api/v1/financial/invoices/{inv_id}", headers=headers)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["id"], inv_id)

    def test_get_invoice_cross_tenant_denied(self):
        with Session(self.engine) as s:
            other = seed_tenant(s, subdomain="outro")
            other_student = seed_student(s, other.id, email="outro@outro.com")
            inv = _seed_invoice(s, other.id, other_student.id)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.get(f"/api/v1/financial/invoices/{inv_id}", headers=headers)
        self.assertEqual(resp.status_code, 404)

    def test_mark_paid_success(self):
        with Session(self.engine) as s:
            inv = _seed_invoice(s, self.tenant_id, self.student_id)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/financial/invoices/{inv_id}/mark-paid",
            json={},
            headers=headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "paid")

    def test_mark_paid_already_paid_rejected(self):
        with Session(self.engine) as s:
            inv = _seed_invoice(s, self.tenant_id, self.student_id, status=InvoiceStatus.PAID)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/financial/invoices/{inv_id}/mark-paid",
            json={},
            headers=headers,
        )
        self.assertIn(resp.status_code, [400, 409])

    def test_cancel_pending_invoice(self):
        with Session(self.engine) as s:
            inv = _seed_invoice(s, self.tenant_id, self.student_id)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/financial/invoices/{inv_id}/cancel",
            headers=headers,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "cancelled")

    def test_cancel_paid_invoice_rejected(self):
        with Session(self.engine) as s:
            inv = _seed_invoice(s, self.tenant_id, self.student_id, status=InvoiceStatus.PAID)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/financial/invoices/{inv_id}/cancel",
            headers=headers,
        )
        self.assertEqual(resp.status_code, 400)

    def test_cancel_already_cancelled_rejected(self):
        with Session(self.engine) as s:
            inv = _seed_invoice(s, self.tenant_id, self.student_id, status=InvoiceStatus.CANCELLED)
            inv_id = inv.id
        headers = auth_headers(self.user_id, self.tenant_id)
        resp = self.client.post(
            f"/api/v1/financial/invoices/{inv_id}/cancel",
            headers=headers,
        )
        self.assertEqual(resp.status_code, 400)


class TestAsaasWebhook(unittest.TestCase):
    """POST /api/v1/financial/webhooks/asaas/{token}"""

    def setUp(self):
        self.engine = _make_engine()
        self.client = make_client(self.engine)
        from cryptography.fernet import Fernet
        from unittest.mock import patch
        from app.core.crypto import _crypto, encrypt
        # Chave própria do teste: o ambiente (CI/local) não precisa ter ASAAS_ENCRYPTION_KEY.
        p = patch.multiple(settings, ASAAS_ENCRYPTION_KEY=Fernet.generate_key().decode(), ASAAS_ENCRYPTION_KEYS="")
        p.start()
        self.addCleanup(p.stop)
        _crypto.cache_clear()
        self.addCleanup(_crypto.cache_clear)
        with Session(self.engine) as s:
            tenant = seed_tenant(s)
            user = seed_user(s, tenant.id)
            student = seed_student(s, tenant.id)
            # Configura webhook_token e api_key_enc para o webhook funcionar
            tenant.asaas_webhook_token = "token-teste-webhook-123"
            tenant.asaas_api_key_enc = encrypt("fake_api_key_sandbox")
            s.add(tenant)
            s.commit()
            inv = _seed_invoice(s, tenant.id, student.id)
            # Simula fatura já enviada ao Asaas (tem asaas_payment_id)
            inv.asaas_payment_id = "pay_asaas_abc123"
            s.add(inv)
            s.commit()
            self.tenant_id = tenant.id
            self.user_id = user.id
            self.invoice_id = inv.id
            self.webhook_token = "token-teste-webhook-123"
        # Webhook não passa pelo middleware de tenant da forma normal,
        # mas ainda temos o middleware rodando — injeta tenant para não 500
        patch_tenant(self, _fake_tenant(self.tenant_id))

    def tearDown(self):
        teardown_client(self.engine)

    def _webhook_headers(self) -> dict:
        """Inclui o header de autenticação Asaas se o secret estiver configurado."""
        if settings.ASAAS_WEBHOOK_SECRET:
            return {"asaas-access-token": settings.ASAAS_WEBHOOK_SECRET}
        return {}

    def _webhook_payload(self, event: str = "PAYMENT_RECEIVED", payment_id: str = "pay_asaas_abc123"):
        return {
            "event": event,
            "payment": {
                "id": payment_id,
                "status": "RECEIVED",
            },
        }

    def test_webhook_invalid_token_returns_404(self):
        resp = self.client.post(
            "/api/v1/financial/webhooks/asaas/token-invalido-xyz",
            json=self._webhook_payload(),
            headers=self._webhook_headers(),
        )
        self.assertEqual(resp.status_code, 404)

    def test_webhook_payment_received_marks_invoice_paid(self):
        resp = self.client.post(
            f"/api/v1/financial/webhooks/asaas/{self.webhook_token}",
            json=self._webhook_payload(event="PAYMENT_RECEIVED"),
            headers=self._webhook_headers(),
        )
        self.assertEqual(resp.status_code, 200)
        with Session(self.engine) as s:
            inv = s.get(Invoice, self.invoice_id)
            self.assertEqual(inv.status, InvoiceStatus.PAID)

    def test_webhook_idempotent_double_payment_received(self):
        payload = self._webhook_payload(event="PAYMENT_RECEIVED")
        resp1 = self.client.post(
            f"/api/v1/financial/webhooks/asaas/{self.webhook_token}",
            json=payload,
            headers=self._webhook_headers(),
        )
        resp2 = self.client.post(
            f"/api/v1/financial/webhooks/asaas/{self.webhook_token}",
            json=payload,
            headers=self._webhook_headers(),
        )
        self.assertEqual(resp1.status_code, 200)
        self.assertEqual(resp2.status_code, 200)

    def test_webhook_unknown_payment_id_does_not_crash(self):
        resp = self.client.post(
            f"/api/v1/financial/webhooks/asaas/{self.webhook_token}",
            json=self._webhook_payload(payment_id="pay_nao_existe_999"),
            headers=self._webhook_headers(),
        )
        # Deve retornar 200 (acknowledged) ou 404 — não 500
        self.assertIn(resp.status_code, [200, 404])

    def test_webhook_payment_overdue_marks_invoice_overdue(self):
        resp = self.client.post(
            f"/api/v1/financial/webhooks/asaas/{self.webhook_token}",
            json=self._webhook_payload(event="PAYMENT_OVERDUE"),
            headers=self._webhook_headers(),
        )
        self.assertEqual(resp.status_code, 200)
        with Session(self.engine) as s:
            inv = s.get(Invoice, self.invoice_id)
            self.assertEqual(inv.status, InvoiceStatus.OVERDUE)

    def test_webhook_wrong_secret_returns_401(self):
        if not settings.ASAAS_WEBHOOK_SECRET:
            self.skipTest("ASAAS_WEBHOOK_SECRET not configured")
        resp = self.client.post(
            f"/api/v1/financial/webhooks/asaas/{self.webhook_token}",
            json=self._webhook_payload(),
            headers={"asaas-access-token": "token-errado"},
        )
        self.assertEqual(resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
