"""
Testes do notification_service — toda chamada externa (email_service, waha_service)
é substituída por unittest.mock.patch, sem depender de SendGrid nem WAHA.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_notification_service -v
"""

import unittest
from datetime import date, datetime, timedelta
from unittest.mock import MagicMock, patch

from sqlmodel import Session, SQLModel, create_engine

from app.models.contract import Contract, ContractStatus
from app.models.financial import BillingType, Invoice, InvoiceStatus, InvoiceType
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
    NotificationTemplate,
    TenantNotificationConfig,
)
from app.models.schedule import Lesson, LessonStatus, LessonType
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant
from app.models.user import User, UserRole
from app.services.notification_service import (
    NotificationError,
    _already_reminded,
    _substitute_vars,
    get_or_create_config,
    send_bulk_lesson_reminders_email,
    send_bulk_lesson_reminders_whatsapp,
    send_contract_renewal_email,
    send_invoice_email,
    send_invoice_reminder_email,
    send_invoice_reminder_whatsapp,
    send_invoice_whatsapp,
    send_lesson_reminder_email,
    send_lesson_reminder_whatsapp,
    send_payment_confirmation_email,
    send_payment_confirmation_whatsapp,
    send_contract_renewal_whatsapp,
    send_test_email,
    send_test_whatsapp,
    send_welcome_email,
    send_welcome_whatsapp,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    import app.models.contract      # noqa: F401
    import app.models.financial     # noqa: F401
    import app.models.notification  # noqa: F401
    import app.models.schedule      # noqa: F401
    import app.models.student       # noqa: F401
    import app.models.tenant        # noqa: F401
    import app.models.user          # noqa: F401
    SQLModel.metadata.create_all(engine)
    return engine


def _seed(session: Session):
    tenant = Tenant(name="Escola Teste", subdomain="teste", contact_email="escola@teste.com")
    session.add(tenant)
    session.flush()

    user = User(
        tenant_id=tenant.id,
        full_name="Prof Teste",
        email="prof@teste.com",
        hashed_password="hash",
        role=UserRole.OWNER,
    )
    session.add(user)
    session.flush()

    student = Student(
        tenant_id=tenant.id,
        full_name="Aluno Teste",
        email="aluno@teste.com",
        phone="11999999999",
        status=StudentStatus.ACTIVE,
        contract_type=ContractType.MONTHLY,
        monthly_value=500.0,
        billing_day=10,
    )
    session.add(student)
    session.commit()
    session.refresh(tenant)
    session.refresh(user)
    session.refresh(student)
    return tenant, user, student


def _lesson(session: Session, tenant_id: int, student_id: int,
            teacher_id: int = None,
            status: LessonStatus = LessonStatus.SCHEDULED,
            scheduled_at: datetime = None) -> Lesson:
    lesson = Lesson(
        tenant_id=tenant_id,
        student_id=student_id,
        teacher_id=teacher_id or student_id,  # usa student_id como placeholder se não fornecido
        scheduled_at=scheduled_at or (datetime.utcnow() + timedelta(hours=2)),
        duration_minutes=60,
        lesson_type=LessonType.ONLINE,
        status=status,
    )
    session.add(lesson)
    session.commit()
    session.refresh(lesson)
    return lesson


def _invoice(session: Session, tenant_id: int, student_id: int,
             status: InvoiceStatus = InvoiceStatus.PENDING,
             due_date: date = None) -> Invoice:
    inv = Invoice(
        tenant_id=tenant_id,
        student_id=student_id,
        amount=500.0,
        invoice_type=InvoiceType.MONTHLY,
        billing_type=BillingType.PIX,
        status=status,
        due_date=due_date or date(2025, 1, 10),
        reference_month="2025-01",
    )
    session.add(inv)
    session.commit()
    session.refresh(inv)
    return inv


def _contract(session: Session, tenant_id: int, student_id: int, created_by: int,
              valid_until: date = None) -> Contract:
    c = Contract(
        tenant_id=tenant_id,
        student_id=student_id,
        created_by=created_by,
        title="Contrato Teste",
        status=ContractStatus.ACTIVE,
        contract_type="monthly",
        monthly_value=500.0,
        valid_from=date.today(),
        valid_until=valid_until or (date.today() + timedelta(days=15)),
    )
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


# ---------------------------------------------------------------------------
# _substitute_vars
# ---------------------------------------------------------------------------

class TestSubstituteVars(unittest.TestCase):

    def test_substitutes_known_keys(self):
        result = _substitute_vars("Olá {nome_aluno}!", {"nome_aluno": "João"})
        self.assertEqual(result, "Olá João!")

    def test_missing_key_returns_template(self):
        result = _substitute_vars("Olá {nome_aluno}!", {})
        self.assertEqual(result, "Olá {nome_aluno}!")

    def test_multiple_vars(self):
        result = _substitute_vars("{a} e {b}", {"a": "X", "b": "Y"})
        self.assertEqual(result, "X e Y")


# ---------------------------------------------------------------------------
# get_or_create_config
# ---------------------------------------------------------------------------

class TestGetOrCreateConfig(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_creates_default_when_missing(self):
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            cfg = get_or_create_config(tenant.id, NotificationTemplate.WELCOME, s)
            self.assertEqual(cfg.event_type, NotificationTemplate.WELCOME)
            self.assertTrue(cfg.email_enabled)

    def test_returns_existing(self):
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            get_or_create_config(tenant.id, NotificationTemplate.WELCOME, s)
            cfg2 = get_or_create_config(tenant.id, NotificationTemplate.WELCOME, s)
            all_cfgs = s.exec(
                __import__("sqlmodel").select(TenantNotificationConfig).where(
                    TenantNotificationConfig.tenant_id == tenant.id,
                    TenantNotificationConfig.event_type == NotificationTemplate.WELCOME,
                )
            ).all()
            self.assertEqual(len(all_cfgs), 1)


# ---------------------------------------------------------------------------
# _already_reminded
# ---------------------------------------------------------------------------

class TestAlreadyReminded(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    def test_not_reminded(self):
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            self.assertFalse(_already_reminded(999, tenant.id, s))

    def test_reminded_recently(self):
        with Session(self.engine) as s:
            tenant, _, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id)
            log = NotificationLog(
                tenant_id=tenant.id,
                channel=NotificationChannel.EMAIL,
                template=NotificationTemplate.LESSON_REMINDER,
                ref_type="lesson",
                ref_id=lesson.id,
                status=NotificationStatus.SENT,
                sent_at=datetime.utcnow(),
            )
            s.add(log)
            s.commit()
            self.assertTrue(_already_reminded(lesson.id, tenant.id, s))

    def test_reminded_long_ago_not_counted(self):
        with Session(self.engine) as s:
            tenant, _, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id)
            old_time = datetime.utcnow() - timedelta(hours=10)
            log = NotificationLog(
                tenant_id=tenant.id,
                channel=NotificationChannel.EMAIL,
                template=NotificationTemplate.LESSON_REMINDER,
                ref_type="lesson",
                ref_id=lesson.id,
                status=NotificationStatus.SENT,
                sent_at=old_time,
            )
            s.add(log)
            s.commit()
            self.assertFalse(_already_reminded(lesson.id, tenant.id, s))


# ---------------------------------------------------------------------------
# Lembretes de aula — Email
# ---------------------------------------------------------------------------

class TestLessonReminderEmail(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_send_success(self, mock_email):
        mock_email.send_lesson_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id)
            result = send_lesson_reminder_email(lesson.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            self.assertEqual(result.channel, NotificationChannel.EMAIL)
            mock_email.send_lesson_reminder.assert_called_once()

    @patch("app.services.notification_service.email_service")
    def test_send_logs_failure(self, mock_email):
        mock_email.send_lesson_reminder.return_value = (False, "SMTP error")
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id)
            result = send_lesson_reminder_email(lesson.id, tenant.id, user.id, s)
            self.assertFalse(result.sent)
            self.assertEqual(result.error, "SMTP error")

    @patch("app.services.notification_service.email_service")
    def test_non_scheduled_lesson_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id, status=LessonStatus.COMPLETED)
            with self.assertRaises(NotificationError) as ctx:
                send_lesson_reminder_email(lesson.id, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 400)
            mock_email.send_lesson_reminder.assert_not_called()

    @patch("app.services.notification_service.email_service")
    def test_lesson_not_found_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            with self.assertRaises(NotificationError) as ctx:
                send_lesson_reminder_email(9999, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 404)

    @patch("app.services.notification_service.email_service")
    def test_student_without_email_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, _ = _seed(s)
            no_email_student = Student(
                tenant_id=tenant.id, full_name="Sem Email",
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(no_email_student)
            s.commit()
            s.refresh(no_email_student)
            lesson = _lesson(s, tenant.id, no_email_student.id)
            with self.assertRaises(NotificationError) as ctx:
                send_lesson_reminder_email(lesson.id, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 422)

    @patch("app.services.notification_service.email_service")
    def test_teacher_access_denied_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id)
            with self.assertRaises(NotificationError) as ctx:
                send_lesson_reminder_email(lesson.id, tenant.id, user.id, s, teacher_id=9999)
            self.assertEqual(ctx.exception.status_code, 403)


# ---------------------------------------------------------------------------
# Bulk — Email
# ---------------------------------------------------------------------------

class TestBulkLessonReminderEmail(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_sends_to_eligible_students(self, mock_email):
        mock_email.send_lesson_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _lesson(s, tenant.id, student.id, scheduled_at=datetime.utcnow() + timedelta(hours=1))
            result = send_bulk_lesson_reminders_email(tenant.id, user.id, 24, s)
            self.assertEqual(result.total_eligible, 1)
            self.assertEqual(result.sent, 1)
            self.assertEqual(result.failed, 0)

    @patch("app.services.notification_service.email_service")
    def test_skips_already_reminded(self, mock_email):
        mock_email.send_lesson_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id, scheduled_at=datetime.utcnow() + timedelta(hours=1))
            # Grava log de lembrete recente
            s.add(NotificationLog(
                tenant_id=tenant.id,
                channel=NotificationChannel.EMAIL,
                template=NotificationTemplate.LESSON_REMINDER,
                ref_type="lesson", ref_id=lesson.id,
                status=NotificationStatus.SENT,
                sent_at=datetime.utcnow(),
            ))
            s.commit()
            result = send_bulk_lesson_reminders_email(tenant.id, user.id, 24, s)
            self.assertEqual(result.skipped, 1)
            self.assertEqual(result.sent, 0)

    @patch("app.services.notification_service.email_service")
    def test_skips_students_without_email(self, mock_email):
        mock_email.send_lesson_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, _ = _seed(s)
            no_email = Student(
                tenant_id=tenant.id, full_name="Sem Email",
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(no_email)
            s.commit()
            s.refresh(no_email)
            _lesson(s, tenant.id, no_email.id, scheduled_at=datetime.utcnow() + timedelta(hours=1))
            result = send_bulk_lesson_reminders_email(tenant.id, user.id, 24, s)
            self.assertEqual(result.total_eligible, 0)

    @patch("app.services.notification_service.email_service")
    def test_counts_failures(self, mock_email):
        mock_email.send_lesson_reminder.return_value = (False, "timeout")
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _lesson(s, tenant.id, student.id, scheduled_at=datetime.utcnow() + timedelta(hours=1))
            result = send_bulk_lesson_reminders_email(tenant.id, user.id, 24, s)
            self.assertEqual(result.failed, 1)
            self.assertEqual(result.sent, 0)


# ---------------------------------------------------------------------------
# Lembretes de aula — WhatsApp
# ---------------------------------------------------------------------------

class TestLessonReminderWhatsapp(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.waha_service")
    def test_send_success(self, mock_waha):
        mock_waha.send_lesson_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            lesson = _lesson(s, tenant.id, student.id)
            result = send_lesson_reminder_whatsapp(lesson.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            self.assertEqual(result.channel, NotificationChannel.WHATSAPP)

    @patch("app.services.notification_service.waha_service")
    def test_student_without_phone_raises(self, mock_waha):
        with Session(self.engine) as s:
            tenant, user, _ = _seed(s)
            no_phone = Student(
                tenant_id=tenant.id, full_name="Sem Fone", email="x@x.com",
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(no_phone)
            s.commit()
            s.refresh(no_phone)
            lesson = _lesson(s, tenant.id, no_phone.id)
            with self.assertRaises(NotificationError) as ctx:
                send_lesson_reminder_whatsapp(lesson.id, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 422)


# ---------------------------------------------------------------------------
# Bulk WhatsApp
# ---------------------------------------------------------------------------

class TestBulkLessonReminderWhatsapp(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.waha_service")
    def test_sends_to_eligible_students(self, mock_waha):
        mock_waha.send_lesson_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            _lesson(s, tenant.id, student.id, scheduled_at=datetime.utcnow() + timedelta(hours=1))
            result = send_bulk_lesson_reminders_whatsapp(tenant.id, user.id, 24, s)
            self.assertEqual(result.sent, 1)


# ---------------------------------------------------------------------------
# Notificações financeiras — Email
# ---------------------------------------------------------------------------

class TestInvoiceEmail(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_send_invoice_pending(self, mock_email):
        mock_email.send_invoice.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PENDING)
            result = send_invoice_email(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            mock_email.send_invoice.assert_called_once()

    @patch("app.services.notification_service.email_service")
    def test_send_invoice_non_pending_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PAID)
            with self.assertRaises(NotificationError):
                send_invoice_email(inv.id, tenant.id, user.id, s)
            mock_email.send_invoice.assert_not_called()

    @patch("app.services.notification_service.email_service")
    def test_send_invoice_reminder_pending(self, mock_email):
        mock_email.send_invoice_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PENDING)
            result = send_invoice_reminder_email(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.email_service")
    def test_send_invoice_reminder_overdue(self, mock_email):
        mock_email.send_invoice_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.OVERDUE,
                           due_date=date.today() - timedelta(days=5))
            result = send_invoice_reminder_email(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.email_service")
    def test_send_invoice_reminder_paid_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PAID)
            with self.assertRaises(NotificationError):
                send_invoice_reminder_email(inv.id, tenant.id, user.id, s)

    @patch("app.services.notification_service.email_service")
    def test_payment_confirmation_paid(self, mock_email):
        mock_email.send_payment_confirmation.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PAID)
            result = send_payment_confirmation_email(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.email_service")
    def test_payment_confirmation_non_paid_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PENDING)
            with self.assertRaises(NotificationError):
                send_payment_confirmation_email(inv.id, tenant.id, user.id, s)

    @patch("app.services.notification_service.email_service")
    def test_payment_confirmation_uses_custom_template(self, mock_email):
        mock_email.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PAID)
            cfg = get_or_create_config(tenant.id, NotificationTemplate.PAYMENT_CONFIRMATION, s)
            cfg.custom_email_subject = "Pagamento recebido — {escola}"
            cfg.custom_email_html = "<p>Obrigado {nome_aluno}!</p>"
            s.add(cfg)
            s.commit()
            result = send_payment_confirmation_email(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            mock_email.send_raw.assert_called_once()
            mock_email.send_payment_confirmation.assert_not_called()


# ---------------------------------------------------------------------------
# Notificações financeiras — WhatsApp
# ---------------------------------------------------------------------------

class TestInvoiceWhatsapp(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.waha_service")
    def test_send_invoice_pending(self, mock_waha):
        mock_waha.send_invoice.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PENDING)
            result = send_invoice_whatsapp(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.waha_service")
    def test_send_invoice_reminder_overdue(self, mock_waha):
        mock_waha.send_invoice_reminder.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.OVERDUE)
            result = send_invoice_reminder_whatsapp(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.waha_service")
    def test_payment_confirmation_uses_custom_template(self, mock_waha):
        mock_waha.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            inv = _invoice(s, tenant.id, student.id, status=InvoiceStatus.PAID)
            cfg = get_or_create_config(tenant.id, NotificationTemplate.PAYMENT_CONFIRMATION, s)
            cfg.custom_whatsapp_text = "Olá {nome_aluno}, pagamento recebido!"
            s.add(cfg)
            s.commit()
            result = send_payment_confirmation_whatsapp(inv.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            mock_waha.send_raw.assert_called_once()

    @patch("app.services.notification_service.waha_service")
    def test_student_without_phone_raises(self, mock_waha):
        with Session(self.engine) as s:
            tenant, user, _ = _seed(s)
            no_phone = Student(
                tenant_id=tenant.id, full_name="Sem Fone", email="x@x.com",
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(no_phone)
            s.commit()
            s.refresh(no_phone)
            inv = _invoice(s, tenant.id, no_phone.id, status=InvoiceStatus.PENDING)
            with self.assertRaises(NotificationError) as ctx:
                send_invoice_whatsapp(inv.id, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 422)


# ---------------------------------------------------------------------------
# Boas-vindas
# ---------------------------------------------------------------------------

class TestWelcome(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_welcome_email_success(self, mock_email):
        mock_email.send_welcome.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            result = send_welcome_email(student.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            mock_email.send_welcome.assert_called_once()

    @patch("app.services.notification_service.email_service")
    def test_welcome_email_no_email_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, _ = _seed(s)
            no_email = Student(
                tenant_id=tenant.id, full_name="Sem Email",
                contract_type=ContractType.MONTHLY, monthly_value=300.0, billing_day=5,
            )
            s.add(no_email)
            s.commit()
            s.refresh(no_email)
            with self.assertRaises(NotificationError) as ctx:
                send_welcome_email(no_email.id, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 422)

    @patch("app.services.notification_service.waha_service")
    def test_welcome_whatsapp_success(self, mock_waha):
        mock_waha.send_welcome.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            result = send_welcome_whatsapp(student.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.waha_service")
    def test_welcome_whatsapp_not_found_raises(self, mock_waha):
        with Session(self.engine) as s:
            tenant, user, _ = _seed(s)
            with self.assertRaises(NotificationError) as ctx:
                send_welcome_whatsapp(9999, tenant.id, user.id, s)
            self.assertEqual(ctx.exception.status_code, 404)


# ---------------------------------------------------------------------------
# Alertas de contrato
# ---------------------------------------------------------------------------

class TestContractRenewal(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_renewal_email_success(self, mock_email):
        mock_email.send_contract_renewal_alert.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            contract = _contract(s, tenant.id, student.id, user.id,
                                 valid_until=date.today() + timedelta(days=15))
            result = send_contract_renewal_email(contract.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.email_service")
    def test_renewal_email_no_valid_until_raises(self, mock_email):
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            contract = _contract(s, tenant.id, student.id, user.id)
            contract.valid_until = None
            s.add(contract)
            s.commit()
            with self.assertRaises(NotificationError):
                send_contract_renewal_email(contract.id, tenant.id, user.id, s)

    @patch("app.services.notification_service.email_service")
    def test_renewal_email_uses_custom_template(self, mock_email):
        mock_email.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            contract = _contract(s, tenant.id, student.id, user.id)
            cfg = get_or_create_config(tenant.id, NotificationTemplate.CONTRACT_RENEWAL, s)
            cfg.custom_email_subject = "Contrato vencendo — {escola}"
            cfg.custom_email_html = "<p>Renove seu contrato, {nome_aluno}!</p>"
            s.add(cfg)
            s.commit()
            result = send_contract_renewal_email(contract.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)
            mock_email.send_raw.assert_called_once()
            mock_email.send_contract_renewal_alert.assert_not_called()

    @patch("app.services.notification_service.waha_service")
    def test_renewal_whatsapp_success(self, mock_waha):
        mock_waha.send_contract_renewal_alert.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            contract = _contract(s, tenant.id, student.id, user.id)
            result = send_contract_renewal_whatsapp(contract.id, tenant.id, user.id, s)
            self.assertTrue(result.sent)


# ---------------------------------------------------------------------------
# Testes de template (send_test_*)
# ---------------------------------------------------------------------------

class TestSendTest(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_send_test_email_default_template(self, mock_email):
        mock_email.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            result = send_test_email(NotificationTemplate.WELCOME, "test@t.com", tenant.id, s)
            self.assertTrue(result.sent)
            mock_email.send_raw.assert_called_once()

    @patch("app.services.notification_service.email_service")
    def test_send_test_email_custom_template(self, mock_email):
        mock_email.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            cfg = get_or_create_config(tenant.id, NotificationTemplate.WELCOME, s)
            cfg.custom_email_subject = "Bem-vindo à {escola}"
            cfg.custom_email_html = "<p>Olá {nome_aluno}!</p>"
            s.add(cfg)
            s.commit()
            result = send_test_email(NotificationTemplate.WELCOME, "test@t.com", tenant.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.waha_service")
    def test_send_test_whatsapp_default(self, mock_waha):
        mock_waha.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            result = send_test_whatsapp(NotificationTemplate.WELCOME, "11999999999", tenant.id, s)
            self.assertTrue(result.sent)

    @patch("app.services.notification_service.waha_service")
    def test_send_test_whatsapp_custom(self, mock_waha):
        mock_waha.send_raw.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, _, _ = _seed(s)
            cfg = get_or_create_config(tenant.id, NotificationTemplate.WELCOME, s)
            cfg.custom_whatsapp_text = "Bem-vindo, {nome_aluno}!"
            s.add(cfg)
            s.commit()
            result = send_test_whatsapp(NotificationTemplate.WELCOME, "11999999999", tenant.id, s)
            self.assertTrue(result.sent)


# ---------------------------------------------------------------------------
# Logs persistidos no banco
# ---------------------------------------------------------------------------

class TestNotificationLog(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()

    @patch("app.services.notification_service.email_service")
    def test_log_created_on_success(self, mock_email):
        mock_email.send_welcome.return_value = (True, None)
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            send_welcome_email(student.id, tenant.id, user.id, s)
            logs = s.exec(
                __import__("sqlmodel").select(NotificationLog).where(
                    NotificationLog.tenant_id == tenant.id
                )
            ).all()
            self.assertEqual(len(logs), 1)
            self.assertEqual(logs[0].status, NotificationStatus.SENT)

    @patch("app.services.notification_service.email_service")
    def test_log_created_on_failure(self, mock_email):
        mock_email.send_welcome.return_value = (False, "SMTP error")
        with Session(self.engine) as s:
            tenant, user, student = _seed(s)
            send_welcome_email(student.id, tenant.id, user.id, s)
            logs = s.exec(
                __import__("sqlmodel").select(NotificationLog).where(
                    NotificationLog.tenant_id == tenant.id
                )
            ).all()
            self.assertEqual(logs[0].status, NotificationStatus.FAILED)
            self.assertEqual(logs[0].error_detail, "SMTP error")


if __name__ == "__main__":
    unittest.main()
