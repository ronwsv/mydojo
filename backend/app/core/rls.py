"""
Contexto de RLS por transação (docs/plano-rls.md, fases 2 e 3).

O Postgres lê `app.tenant_id` e `app.bypass` via current_setting() nas policies (fase 4).
Aqui só definimos essas variáveis, com `set_config(..., true)` = vale só na transação
corrente, então é seguro com pool de conexões. O evento `after_begin` reaplica o contexto
a cada nova transação da sessão (ex.: depois de um commit).

Sem policies ligadas isto não muda comportamento nenhum — só prepara o terreno.
"""
from sqlalchemy import event, text
from sqlalchemy.orm import Session as _SASession

_SQL = text("SELECT set_config('app.tenant_id', :t, true), set_config('app.bypass', :b, true)")


def _apply(connection, tenant_id: int | None, bypass: bool) -> None:
    connection.execute(_SQL, {"t": "" if tenant_id is None else str(tenant_id), "b": "on" if bypass else "off"})


@event.listens_for(_SASession, "after_begin")
def _on_begin(session, transaction, connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    _apply(connection, session.info.get("rls_tenant_id"), session.info.get("rls_bypass", False))


def set_rls_context(session, *, tenant_id: int | None = None, bypass: bool = False) -> None:
    """Define o contexto da sessão e o aplica já na transação em andamento (se houver)."""
    session.info["rls_tenant_id"] = tenant_id
    session.info["rls_bypass"] = bypass
    if session.in_transaction() and session.get_bind().dialect.name == "postgresql":
        _apply(session.connection(), tenant_id, bypass)


# ---------------------------------------------------------------------------
# Policies (fase 3 testa; fase 4 liga em produção, tabela por tabela)
# ---------------------------------------------------------------------------
_MATCH = (
    "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::int "
    "OR current_setting('app.bypass', true) = 'on'"
)
# tenant_id NULL = template global: qualquer escola pode LER; só o bypass escreve.
_GLOBAL_READ = {"tenant_notification_configs"}


def tenant_tables(metadata) -> list[str]:
    """Tabelas com coluna tenant_id (menos `tenants`), ordenadas."""
    return sorted(t.name for t in metadata.tables.values() if "tenant_id" in t.c and t.name != "tenants")


def enable_sql(table: str) -> list[str]:
    """SQL que liga o isolamento por escola na tabela. Reverter: disable_sql(table).

    Sem FORCE: o dono do schema (superuser) continua passando — só o papel de app é filtrado.
    Sem contexto definido a policy não casa com nada = zero linhas (falha fechada)."""
    stmts = [
        f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY",
        f"DROP POLICY IF EXISTS tenant_isolation ON {table}",
        f"CREATE POLICY tenant_isolation ON {table} USING ({_MATCH}) WITH CHECK ({_MATCH})",
    ]
    if table in _GLOBAL_READ:
        stmts += [
            f"DROP POLICY IF EXISTS global_read ON {table}",
            f"CREATE POLICY global_read ON {table} FOR SELECT USING (tenant_id IS NULL)",
        ]
    return stmts


def disable_sql(table: str) -> list[str]:
    return [
        f"DROP POLICY IF EXISTS tenant_isolation ON {table}",
        f"DROP POLICY IF EXISTS global_read ON {table}",
        f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY",
    ]
