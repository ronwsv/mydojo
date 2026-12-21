"""Contexto de RLS (app/core/rls.py). Precisa de Postgres: pula em SQLite."""
import unittest
from unittest.mock import patch

from sqlalchemy import text
from sqlmodel import Session

from app.core.rls import set_rls_context
from app.database import engine, system_session


def _ctx(s):
    return tuple(s.execute(text("SELECT current_setting('app.tenant_id', true), current_setting('app.bypass', true)")).one())


@unittest.skipUnless(engine.dialect.name == "postgresql", "requer Postgres")
class TestRlsContext(unittest.TestCase):
    def test_default_session_has_no_context_and_bypass_off(self):
        with Session(engine) as s:
            self.assertEqual(_ctx(s), ("", "off"))

    def test_system_session_bypass(self):
        # outros testes deixam app.database.engine apontando para SQLite: fixa o real aqui.
        with patch("app.database.engine", engine), system_session() as s:
            self.assertEqual(_ctx(s), ("", "on"))

    def test_set_context_applies_now_and_survives_commit(self):
        with Session(engine) as s:
            _ctx(s)  # abre a transação
            set_rls_context(s, tenant_id=7)
            self.assertEqual(_ctx(s), ("7", "off"))
            s.commit()  # nova transação: o evento reaplica
            self.assertEqual(_ctx(s), ("7", "off"))

    def test_context_does_not_leak_between_pooled_connections(self):
        with Session(engine) as s:
            set_rls_context(s, tenant_id=9)
            _ctx(s)
        with Session(engine) as s2:
            self.assertEqual(_ctx(s2), ("", "off"))


if __name__ == "__main__":
    unittest.main()
