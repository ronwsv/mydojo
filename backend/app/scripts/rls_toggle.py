"""
Liga/desliga o RLS por tabela (ver README, seção RLS). Roda COMO DONO (usa MIGRATION_DATABASE_URL).

    docker compose exec backend python -m app.scripts.rls_toggle status
    docker compose exec backend python -m app.scripts.rls_toggle on all
    docker compose exec backend python -m app.scripts.rls_toggle on invoices expenses students
    docker compose exec backend python -m app.scripts.rls_toggle off invoices

Só aceita tabelas que têm tenant_id (lista de app.core.rls.tenant_tables).
"""
import sys

from sqlalchemy import text
from sqlmodel import SQLModel

from app.core.rls import disable_sql, enable_sql, tenant_tables
from app.database import migration_engine
from app.models import (  # noqa: F401  (registra as tabelas no metadata)
    certificate, contract, contract_modality, financial, lead, notification, platform,
    schedule, site, student, support, tenant, user,
)


def _status(conn) -> dict[str, bool]:
    on = {r[0] for r in conn.execute(text("SELECT relname FROM pg_class WHERE relrowsecurity"))}
    return {t: t in on for t in tenant_tables(SQLModel.metadata)}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"status", "on", "off"}:
        print(__doc__)
        return 2
    cmd, tables = argv[0], argv[1:]
    known = set(tenant_tables(SQLModel.metadata))
    if tables == ["all"]:
        tables = sorted(known)
    unknown = [t for t in tables if t not in known]
    if unknown or (cmd != "status" and not tables):
        print(f"Tabela(s) inválida(s) ou ausente(s): {unknown or 'informe ao menos uma'}")
        print("Válidas:", ", ".join(sorted(known)))
        return 2
    with migration_engine.begin() as conn:
        if cmd != "status":
            for t in tables:
                for stmt in (enable_sql(t) if cmd == "on" else disable_sql(t)):
                    conn.execute(text(stmt))
                print(f"{t}: RLS {'LIGADO' if cmd == 'on' else 'DESLIGADO'}")
        st = _status(conn)
    print("\nStatus:")
    for t, v in st.items():
        print(f"  {'ON ' if v else 'off'}  {t}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
