"""
Limpeza de escolas fantasma (app/services/ghost_tenant_cleanup.py). Só Postgres:
usa FOR UPDATE, to_regclass e as FKs reais para provar que nada além do previsto
é apagado. Cria um banco descartável próprio (mesmo padrão de test_rls_isolation).

Roda com:
  python -m unittest tests.test_ghost_tenant_cleanup -v
"""
import unittest
from datetime import date, datetime, timedelta

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlmodel import Session, SQLModel, select

from app.database import engine as _default_engine

PG = _default_engine.dialect.name == "postgresql"
DB = "ghost_cleanup_test"
NOW = datetime(2026, 11, 12, 7, 40)
OLD = NOW - timedelta(days=10)
YOUNG = NOW - timedelta(days=3)


@unittest.skipUnless(PG, "requer Postgres")
class TestGhostTenantCleanup(unittest.TestCase):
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
        with cls.engine.begin() as c:
            # Em produção a tabela existe (fora do SQLModel), com FK para users.
            c.execute(text("""
                CREATE TABLE password_reset_tokens (
                    id SERIAL PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id),
                    code_hash TEXT NOT NULL,
                    expires_at TIMESTAMP NOT NULL,
                    used_at TIMESTAMP,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TIMESTAMP NOT NULL DEFAULT now()
                )
            """))

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        with cls.admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        cls.admin.dispose()

    def setUp(self):
        with self.engine.begin() as c:
            c.execute(text(
                "TRUNCATE tenants, users, students, invoices, platform_payments, notification_logs, "
                "tenant_notification_configs, staff_backup_codes, password_reset_tokens, contact_messages, "
                "site_contents RESTART IDENTITY CASCADE"
            ))

    # -- helpers ------------------------------------------------------------

    def _tenant(self, sub, created_at=OLD, status=None, users=(dict(),), **fields):
        from app.models.tenant import SubscriptionStatus, Tenant
        from app.models.user import User, UserRole
        with Session(self.engine) as s:
            t = Tenant(name=sub, subdomain=sub, contact_email=f"c@{sub}.com",
                       subscription_status=status or SubscriptionStatus.TRIAL,
                       created_at=created_at, **fields)
            s.add(t)
            s.commit()
            s.refresh(t)
            for i, u in enumerate(users):
                s.add(User(tenant_id=t.id, email=f"u{i}@{sub}.com", full_name="X",
                           hashed_password="x", role=UserRole.OWNER, **u))
            s.commit()
            return t.id

    def _run(self, **kw):
        from app.services.ghost_tenant_cleanup import cleanup_ghost_tenants
        return cleanup_ghost_tenants(session_factory=lambda: Session(self.engine), now=NOW, **kw)

    def _subdomains(self):
        from app.models.tenant import Tenant
        with Session(self.engine) as s:
            return set(s.exec(select(Tenant.subdomain)).all())

    def _count(self, table):
        with self.engine.connect() as c:
            return c.execute(text(f"SELECT count(*) FROM {table}")).scalar()

    def _seed_cenario(self):
        from app.models.financial import BillingType, Invoice, InvoiceType
        from app.models.notification import (NotificationChannel, NotificationLog, NotificationStatus,
                                             NotificationTemplate, TenantNotificationConfig)
        from app.models.platform import PlatformPayment
        from app.models.student import Student
        from app.models.tenant import SubscriptionStatus
        from app.models.user import StaffBackupCode, User

        ghost = self._tenant("fantasma", users=(dict(), dict()))
        ghost_inactive = self._tenant("fantasma-inativa", status=SubscriptionStatus.INACTIVE)
        self._tenant("verificada", users=(dict(), dict(is_verified=True, verified_at=OLD)))
        self._tenant("logou", users=(dict(last_login=OLD),))
        self._tenant("nova", created_at=YOUNG)
        self._tenant("isenta", billing_exempt=True)
        self._tenant("ativa", status=SubscriptionStatus.ACTIVE)
        self._tenant("asaas", platform_asaas_customer_id="cus_123")
        self._tenant("chave-asaas", asaas_api_key_enc="gAAAA...")
        self._tenant("sem-usuario", users=())
        com_aluno = self._tenant("com-aluno")
        com_fatura = self._tenant("com-fatura")
        com_pagamento = self._tenant("com-pagamento")
        with Session(self.engine) as s:
            st = Student(tenant_id=com_aluno, full_name="Aluno")
            s.add(st)
            st2 = Student(tenant_id=com_fatura, full_name="Aluno 2")
            s.add(st2)
            s.commit()
            s.refresh(st2)
            s.add(Invoice(tenant_id=com_fatura, student_id=st2.id, amount=10, due_date=date(2026, 10, 1),
                          invoice_type=InvoiceType.MONTHLY, billing_type=BillingType.PIX))
            s.add(PlatformPayment(tenant_id=com_pagamento, amount=79, plan="basic", reference_month="2026-10"))
            # Dependentes "normais" de uma escola fantasma — devem sumir junto.
            ghost_user = s.exec(select(User).where(User.tenant_id == ghost)).first()
            s.add(NotificationLog(tenant_id=ghost, channel=NotificationChannel.EMAIL,
                                  template=NotificationTemplate.PLATFORM_WELCOME,
                                  status=NotificationStatus.SENT, created_by=ghost_user.id))
            s.add(TenantNotificationConfig(tenant_id=ghost, event_type=NotificationTemplate.PLATFORM_WELCOME))
            s.add(StaffBackupCode(user_id=ghost_user.id, code_hash="h"))
            s.commit()
            s.exec(text("INSERT INTO password_reset_tokens (user_id, code_hash, expires_at) "
                        "VALUES (:u, 'h', now())"), params={"u": ghost_user.id})
            s.commit()
        return ghost, ghost_inactive

    # -- testes -------------------------------------------------------------

    def test_apaga_so_fantasmas(self):
        self._seed_cenario()
        before = self._subdomains()
        result = self._run()
        self.assertEqual(result["deleted"], 2, result)
        self.assertEqual({t["subdomain"] for t in result["tenants"]}, {"fantasma", "fantasma-inativa"})
        self.assertEqual(self._subdomains(), before - {"fantasma", "fantasma-inativa"})
        for kept in ("verificada", "logou", "nova", "isenta", "ativa", "asaas", "chave-asaas",
                     "sem-usuario", "com-aluno", "com-fatura", "com-pagamento"):
            self.assertIn(kept, self._subdomains())
        # Dependentes da fantasma foram junto, os das outras ficaram.
        for table in ("notification_logs", "tenant_notification_configs", "staff_backup_codes",
                      "password_reset_tokens"):
            self.assertEqual(self._count(table), 0, table)
        with self.engine.connect() as c:
            orphans = c.execute(text(
                "SELECT count(*) FROM users u WHERE NOT EXISTS (SELECT 1 FROM tenants t WHERE t.id = u.tenant_id)"
            )).scalar()
        self.assertEqual(orphans, 0)
        # Idempotente.
        self.assertEqual(self._run()["deleted"], 0)

    def test_dry_run_nao_apaga(self):
        self._seed_cenario()
        before = self._subdomains()
        result = self._run(dry_run=True)
        self.assertEqual(result["found"], 2)
        self.assertEqual(self._subdomains(), before)
        self.assertEqual(self._count("notification_logs"), 1)

    def test_dependente_nao_previsto_pula_a_escola_inteira(self):
        from app.models.site import ContactMessage
        tid = self._tenant("com-contato")
        with Session(self.engine) as s:
            s.add(ContactMessage(tenant_id=tid, name="v", email="v@gmail.com", message="oi"))
            s.commit()
        result = self._run()
        self.assertEqual(result["deleted"], 0)
        self.assertEqual(result["skipped_tenants"][0]["reason"], "dependentes")
        self.assertIn("com-contato", self._subdomains())
        self.assertEqual(self._count("users"), 1)  # rollback: o usuário também ficou

    def test_reavalia_sob_lock(self):
        """Se o dono confirmar o e-mail entre a busca e o delete, a escola fica."""
        from app.models.user import User
        from app.services import ghost_tenant_cleanup as svc
        self._tenant("quase")
        original = svc.find_ghost_tenants

        def find_then_verify(session, cutoff):
            found = original(session, cutoff)
            with Session(self.engine) as s2:
                u = s2.exec(select(User)).first()
                u.is_verified = True
                s2.add(u)
                s2.commit()
            return found

        svc.find_ghost_tenants = find_then_verify
        try:
            result = self._run()
        finally:
            svc.find_ghost_tenants = original
        self.assertEqual(result["deleted"], 0)
        self.assertEqual(result["skipped_tenants"][0]["reason"], "criterio_mudou")
        self.assertIn("quase", self._subdomains())


if __name__ == "__main__":
    unittest.main()
