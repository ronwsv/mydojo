"""
Isolamento por escola com RLS ligado (docs/plano-rls.md, fase 3). Só Postgres.

Cria um banco descartável, liga as policies em TODAS as tabelas com tenant_id e conecta como
um papel sem superuser (sem superuser) para provar: escola A não lê/escreve B, sem contexto = vazio,
bypass enxerga tudo, e o contexto não vaza entre conexões do pool.
"""
import unittest
from datetime import date

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlmodel import SQLModel, Session

from app.core.rls import enable_sql, set_rls_context, tenant_tables
from app.database import engine as _default_engine

PG = _default_engine.dialect.name == "postgresql"
DB = "rls_isolation_test"
APP_ROLE = "rls_test_app"  # papel próprio do teste: nunca mexe no bazarof_app do cluster
APP_PW = "rls_test_pw"


def _setup():
    from app.models import tenant, user, student, financial, site, schedule, notification, contract, platform, support, certificate, lead, contract_modality  # noqa: F401
    base = make_url(_default_engine.url.render_as_string(hide_password=False))
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {DB}"))
        c.execute(text(f"DROP ROLE IF EXISTS {APP_ROLE}"))
        c.execute(text(f"CREATE ROLE {APP_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{APP_PW}'"))
    owner = create_engine(base.set(database=DB))
    SQLModel.metadata.create_all(owner)
    tables = tenant_tables(SQLModel.metadata)
    with owner.begin() as c:
        c.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
        c.execute(text(f"GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}"))
        c.execute(text(f"GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}"))
        for t in tables:
            for stmt in enable_sql(t):
                c.execute(text(stmt))
    app = create_engine(base.set(database=DB, username=APP_ROLE, password=APP_PW))
    return admin, owner, app, tables


@unittest.skipUnless(PG, "requer Postgres")
class TestRlsIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app.models.financial import Expense
        from app.models.tenant import Tenant
        cls.Expense = Expense
        cls.admin, cls.owner, cls.app, cls.tables = _setup()
        ids = []
        with Session(cls.owner) as s:  # o dono (superuser) ignora RLS: semeia as duas escolas
            for sub in ("a", "b"):
                t = Tenant(name=sub, subdomain=sub, contact_email=f"{sub}@x.com")
                s.add(t)
                s.commit()
                s.refresh(t)
                ids.append(t.id)
                s.add(Expense(tenant_id=t.id, description=f"desp-{sub}", amount=10, expense_date=date(2026, 11, 1)))
                s.commit()
        cls.a, cls.b = ids

    @classmethod
    def tearDownClass(cls):
        cls.app.dispose()
        cls.owner.dispose()
        with cls.admin.connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)"))
            c.execute(text(f"DROP ROLE IF EXISTS {APP_ROLE}"))
        cls.admin.dispose()

    def _names(self, **ctx):
        with Session(self.app) as s:
            if ctx:
                set_rls_context(s, **ctx)
            return sorted(r for (r,) in s.execute(text("SELECT description FROM expenses")))

    def test_every_tenant_table_has_rls_and_policy(self):
        with self.owner.connect() as c:
            rls = {r[0] for r in c.execute(text("SELECT relname FROM pg_class WHERE relrowsecurity"))}
            pol = {r[0] for r in c.execute(text("SELECT tablename FROM pg_policies WHERE policyname='tenant_isolation'"))}
        self.assertGreater(len(self.tables), 20)
        self.assertEqual(set(self.tables), rls & set(self.tables))
        self.assertEqual(set(self.tables), pol)

    def test_tenant_sees_only_own_rows(self):
        self.assertEqual(self._names(tenant_id=self.a), ["desp-a"])
        self.assertEqual(self._names(tenant_id=self.b), ["desp-b"])

    def test_no_context_returns_nothing(self):
        self.assertEqual(self._names(), [])

    def test_bypass_sees_all(self):
        self.assertEqual(self._names(bypass=True), ["desp-a", "desp-b"])

    def test_cannot_insert_in_other_tenant(self):
        with Session(self.app) as s:
            set_rls_context(s, tenant_id=self.a)
            s.add(self.Expense(tenant_id=self.b, description="invasor", amount=1, expense_date=date(2026, 11, 1)))
            with self.assertRaises(DBAPIError):  # WITH CHECK
                s.commit()

    def test_cannot_update_or_delete_other_tenant(self):
        with Session(self.app) as s:
            set_rls_context(s, tenant_id=self.a)
            self.assertEqual(s.execute(text("UPDATE expenses SET description='x' WHERE tenant_id=:b"), {"b": self.b}).rowcount, 0)
            self.assertEqual(s.execute(text("DELETE FROM expenses WHERE tenant_id=:b"), {"b": self.b}).rowcount, 0)
            s.rollback()
        self.assertEqual(self._names(bypass=True), ["desp-a", "desp-b"])

    def test_context_does_not_leak_through_pool(self):
        self.assertEqual(self._names(tenant_id=self.a), ["desp-a"])
        self.assertEqual(self._names(), [])  # conexão reciclada do pool, sem contexto

    def test_app_role_is_not_privileged(self):
        with self.app.connect() as c:
            sup, byp = c.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
        self.assertFalse(sup or byp)


if __name__ == "__main__":
    unittest.main()
