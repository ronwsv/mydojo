"""
Testes da state machine do webhook Asaas (_resolve_target_status).

A state machine garante que o webhook não permite transições inválidas — o
vetor de ataque mais perigoso é alguém com o webhook_token mandando
PAYMENT_OVERDUE numa invoice PAID, "desfazendo" o pagamento.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_webhook_state_machine -v
"""

import unittest

from app.services.financial_service import resolve_webhook_status as _resolve_target_status
from app.models.financial import InvoiceStatus


class TestWebhookStateMachine(unittest.TestCase):
    # ------------------------------------------------------------------ #
    # PAYMENT_RECEIVED                                                    #
    # ------------------------------------------------------------------ #

    def test_received_pending_to_paid(self):
        target, reason = _resolve_target_status(InvoiceStatus.PENDING, "PAYMENT_RECEIVED")
        self.assertEqual(target, InvoiceStatus.PAID)
        self.assertEqual(reason, "apply")

    def test_received_overdue_to_paid(self):
        target, reason = _resolve_target_status(InvoiceStatus.OVERDUE, "PAYMENT_RECEIVED")
        self.assertEqual(target, InvoiceStatus.PAID)
        self.assertEqual(reason, "apply")

    def test_received_paid_is_idempotent(self):
        """Mesmo evento chegando 2x não deve re-aplicar nem rejeitar."""
        target, reason = _resolve_target_status(InvoiceStatus.PAID, "PAYMENT_RECEIVED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_received_cancelled_is_invalid(self):
        """Reativar invoice cancelada via webhook é suspeito → bloqueia."""
        target, reason = _resolve_target_status(InvoiceStatus.CANCELLED, "PAYMENT_RECEIVED")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    # ------------------------------------------------------------------ #
    # PAYMENT_CONFIRMED — cartão/boleto pago, ainda não compensado         #
    # ------------------------------------------------------------------ #

    def test_confirmed_pending_to_paid(self):
        """Cartão: CONFIRMED chega ~30 dias antes do RECEIVED — já é pago."""
        target, reason = _resolve_target_status(InvoiceStatus.PENDING, "PAYMENT_CONFIRMED")
        self.assertEqual(target, InvoiceStatus.PAID)
        self.assertEqual(reason, "apply")

    def test_confirmed_overdue_to_paid(self):
        target, reason = _resolve_target_status(InvoiceStatus.OVERDUE, "PAYMENT_CONFIRMED")
        self.assertEqual(target, InvoiceStatus.PAID)
        self.assertEqual(reason, "apply")

    def test_received_after_confirmed_is_idempotent(self):
        """O RECEIVED da compensação não re-aplica o pagamento."""
        target, _ = _resolve_target_status(InvoiceStatus.PENDING, "PAYMENT_CONFIRMED")
        target, reason = _resolve_target_status(target, "PAYMENT_RECEIVED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_confirmed_cancelled_is_invalid(self):
        target, reason = _resolve_target_status(InvoiceStatus.CANCELLED, "PAYMENT_CONFIRMED")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    def test_overdue_after_confirmed_is_invalid(self):
        """Fatura paga no cartão não pode voltar a OVERDUE."""
        target, reason = _resolve_target_status(InvoiceStatus.PAID, "PAYMENT_OVERDUE")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    # ------------------------------------------------------------------ #
    # PAYMENT_OVERDUE — vetor de ataque principal                          #
    # ------------------------------------------------------------------ #

    def test_overdue_pending_to_overdue(self):
        target, reason = _resolve_target_status(InvoiceStatus.PENDING, "PAYMENT_OVERDUE")
        self.assertEqual(target, InvoiceStatus.OVERDUE)
        self.assertEqual(reason, "apply")

    def test_overdue_already_overdue_is_idempotent(self):
        target, reason = _resolve_target_status(InvoiceStatus.OVERDUE, "PAYMENT_OVERDUE")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_overdue_on_paid_is_invalid(self):
        """ATAQUE BLOQUEADO: alguém com o token tentando 'desfazer' pagamento."""
        target, reason = _resolve_target_status(InvoiceStatus.PAID, "PAYMENT_OVERDUE")
        self.assertIsNone(target, "PAID nunca deve voltar pra OVERDUE via webhook")
        self.assertEqual(reason, "invalid")

    def test_overdue_on_cancelled_is_invalid(self):
        target, reason = _resolve_target_status(InvoiceStatus.CANCELLED, "PAYMENT_OVERDUE")
        self.assertIsNone(target)
        self.assertEqual(reason, "invalid")

    # ------------------------------------------------------------------ #
    # PAYMENT_DELETED / PAYMENT_REFUNDED                                  #
    # ------------------------------------------------------------------ #

    def test_deleted_from_pending(self):
        target, reason = _resolve_target_status(InvoiceStatus.PENDING, "PAYMENT_DELETED")
        self.assertEqual(target, InvoiceStatus.CANCELLED)
        self.assertEqual(reason, "apply")

    def test_refunded_from_paid(self):
        """Refund é caso legítimo: PAID → CANCELLED."""
        target, reason = _resolve_target_status(InvoiceStatus.PAID, "PAYMENT_REFUNDED")
        self.assertEqual(target, InvoiceStatus.CANCELLED)
        self.assertEqual(reason, "apply")

    def test_deleted_from_paid_keeps_paid(self):
        """Ticket #23: pago por fora + cobrança excluída no Asaas não pode cancelar."""
        target, reason = _resolve_target_status(InvoiceStatus.PAID, "PAYMENT_DELETED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    def test_deleted_from_overdue(self):
        target, reason = _resolve_target_status(InvoiceStatus.OVERDUE, "PAYMENT_DELETED")
        self.assertEqual(target, InvoiceStatus.CANCELLED)
        self.assertEqual(reason, "apply")

    def test_deleted_already_cancelled_is_idempotent(self):
        target, reason = _resolve_target_status(InvoiceStatus.CANCELLED, "PAYMENT_DELETED")
        self.assertIsNone(target)
        self.assertEqual(reason, "idempotent")

    # ------------------------------------------------------------------ #
    # Eventos desconhecidos                                                #
    # ------------------------------------------------------------------ #

    def test_unknown_event(self):
        target, reason = _resolve_target_status(InvoiceStatus.PENDING, "PAYMENT_AUTHORIZED")
        self.assertIsNone(target)
        self.assertEqual(reason, "unknown_event")

    def test_empty_event(self):
        target, reason = _resolve_target_status(InvoiceStatus.PENDING, "")
        self.assertIsNone(target)
        self.assertEqual(reason, "unknown_event")


if __name__ == "__main__":
    unittest.main()
