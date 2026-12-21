"""
mark_overdue_invoices: o lembrete automático não pode derrubar a tarefa. Antes, o envio gravava
NotificationLog.created_by=0 (violava a FK de users), a sessão ficava quebrada e o aluno nunca virava
DEFAULTER. Só Postgres (FK real); banco descartável, como test_ghost_tenant_cleanup.

Roda com:
  python -m unittest tests.test_overdue_defaulter -v
"""
import unittest
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlmodel import Session, SQLModel

from app.database import engine as _default_engine

PG = _default_engine.dialect.name == "postgresql"
DB = "overdue_defaulter_test"


@unittest.skipUnless(PG, "requer Postgres")
class TestOverdueDefaulter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.models import tenant, user, student, financial, site, schedule, notification, contract, platform, support, certificate, lead, contract_modality  # noqa: F401
        base = make_url(_default_engine.url.render_as_string(hide_password=False))
        cls.admin = create_engine(base, isolation_level="AUTOCOMMIT")
        with cls.admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
            c.execute(text(f"CREATE DATABASE {DB}"))
        cls.engine = create_engine(base.set(database=DB))
        SQLModel.metadata.create_all(cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        with cls.admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        cls.admin.dispose()

    def test_marca_vencida_vira_inadimplente_e_grava_log(self):
        from app.core.timezone import today_sp
        from app.models.financial import Invoice, InvoiceStatus
        from app.models.notification import NotificationLog
        from app.models.student import Student, StudentStatus
        from app.models.tenant import Tenant
        from app.worker import tasks

        with Session(self.engine) as s:
            t = Tenant(name="E", subdomain="e", contact_email="c@e.com")
            s.add(t); s.commit(); s.refresh(t)
            st = Student(tenant_id=t.id, full_name="Aluno", email="a@e.com")
            s.add(st); s.commit(); s.refresh(st)
            inv = Invoice(tenant_id=t.id, student_id=st.id, amount=100.0, due_date=today_sp() - timedelta(days=3))
            s.add(inv); s.commit()
            sid, iid = st.id, inv.id

        @contextmanager
        def sessao():
            with Session(self.engine) as s:
                yield s

        with patch.object(tasks, "system_session", sessao), \
             patch("app.services.notification_service.email_service.send_invoice_reminder", return_value=(True, None)), \
             patch.object(tasks.settings, "OVERDUE_BILLING_FROM", None):
            result = tasks.mark_overdue_invoices.run()

        self.assertEqual(result["marked_overdue"], 1)
        self.assertEqual(result["defaulters_updated"], 1)
        with Session(self.engine) as s:
            self.assertEqual(s.get(Invoice, iid).status, InvoiceStatus.OVERDUE)
            self.assertEqual(s.get(Student, sid).status, StudentStatus.DEFAULTER)
            logs = s.query(NotificationLog).all()
            self.assertEqual(len(logs), 1)
            self.assertIsNone(logs[0].created_by)


if __name__ == "__main__":
    unittest.main()
