"""
Migração versionada para adicionar:
  1. Valor 'ACCOUNTANT' ao enum userrole (Postgres) — maiúsculo, igual ao padrão SQLModel
  2. Enum 'COSTTYPE' + coluna cost_type na tabela expenses
  3. Tabelas platform_expenses e platform_accountants

Idempotente — pode ser executado múltiplas vezes sem efeito colateral.

Nota: o SQLModel cria enums Postgres com os NAMES dos membros Python (maiúsculos),
não com os valores str (minúsculos). Por isso todos os valores aqui são maiúsculos.

Uso:
  docker exec -it bizcore_backend python -m scripts.migrate_accountant
"""
from sqlalchemy import text
from sqlmodel import Session

from app.database import engine


def run():
    with Session(engine) as session:
        # ------------------------------------------------------------------ #
        # 1. Adicionar 'ACCOUNTANT' ao enum userrole
        # ------------------------------------------------------------------ #
        existing_values = session.exec(
            text("SELECT unnest(enum_range(NULL::userrole))::text")
        ).all()
        existing = {row[0] for row in existing_values}

        # Remove valor errado 'accountant' (minúsculo) se existir
        if "accountant" in existing and "ACCOUNTANT" not in existing:
            # Não dá pra remover valor de enum no Postgres, mas podemos recriar o enum
            # O jeito mais seguro é renomear o tipo e recriar
            print("! Detectado 'accountant' (minúsculo) — recriando enum com 'ACCOUNTANT'...")
            session.exec(text("ALTER TYPE userrole RENAME TO userrole_old"))
            session.exec(text("""
                CREATE TYPE userrole AS ENUM (
                    'OWNER','ADMIN','TEACHER','STUDENT','SUPERADMIN','ACCOUNTANT'
                )
            """))
            session.exec(text("""
                ALTER TABLE users
                    ALTER COLUMN role TYPE userrole
                    USING role::text::userrole
            """))
            session.exec(text("DROP TYPE userrole_old"))
            session.commit()
            print("✓ Enum userrole recriado com 'ACCOUNTANT' (maiúsculo)")

        elif "ACCOUNTANT" not in existing:
            session.exec(text("ALTER TYPE userrole ADD VALUE 'ACCOUNTANT'"))
            session.commit()
            print("✓ Adicionado 'ACCOUNTANT' ao enum userrole")
        else:
            print("- 'ACCOUNTANT' já existe no enum userrole")

        # ------------------------------------------------------------------ #
        # 2. Adicionar coluna cost_type em expenses (se não existir)
        # ------------------------------------------------------------------ #
        col_exists = session.exec(
            text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name='expenses' AND column_name='cost_type'"
            )
        ).first()

        if not col_exists:
            # Enum com NAMES maiúsculos para ficar consistente com o padrão SQLModel
            session.exec(text(
                "DO $$ BEGIN "
                "  CREATE TYPE costtype AS ENUM ('FIXED', 'VARIABLE'); "
                "EXCEPTION WHEN duplicate_object THEN NULL; "
                "END $$"
            ))
            session.exec(text(
                "ALTER TABLE expenses ADD COLUMN cost_type costtype"
            ))
            session.commit()
            print("✓ Coluna cost_type adicionada em expenses")

            # Backfill: o enum expensecategory usa NAMES maiúsculos (RENT, UTILITIES...)
            session.exec(text("""
                UPDATE expenses SET cost_type = CASE
                    WHEN category::text IN ('RENT', 'UTILITIES', 'SALARY')
                    THEN 'FIXED'::costtype
                    ELSE 'VARIABLE'::costtype
                END
                WHERE cost_type IS NULL
            """))
            session.commit()
            print("✓ Backfill de cost_type concluído")
        else:
            print("- Coluna cost_type já existe em expenses")

        # ------------------------------------------------------------------ #
        # 3. Criar tabela platform_accountants (se não existir)
        # ------------------------------------------------------------------ #
        session.exec(text("""
            CREATE TABLE IF NOT EXISTS platform_accountants (
                id SERIAL PRIMARY KEY,
                email VARCHAR UNIQUE NOT NULL,
                full_name VARCHAR NOT NULL,
                hashed_password VARCHAR NOT NULL,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                last_login TIMESTAMP,
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """))
        session.commit()
        print("✓ Tabela platform_accountants ok")

        # ------------------------------------------------------------------ #
        # 4. Criar tabela platform_expenses (se não existir)
        # ------------------------------------------------------------------ #
        session.exec(text("""
            DO $$ BEGIN
                CREATE TYPE platformexpensecategory AS ENUM
                    ('INFRASTRUCTURE','SALARY','MARKETING','TAX','SOFTWARE','OTHER');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$
        """))
        session.exec(text("""
            DO $$ BEGIN
                CREATE TYPE platformexpensecosttype AS ENUM ('FIXED','VARIABLE');
            EXCEPTION WHEN duplicate_object THEN NULL;
            END $$
        """))
        session.exec(text("""
            CREATE TABLE IF NOT EXISTS platform_expenses (
                id SERIAL PRIMARY KEY,
                description VARCHAR NOT NULL,
                amount FLOAT NOT NULL,
                category platformexpensecategory NOT NULL DEFAULT 'OTHER',
                cost_type platformexpensecosttype NOT NULL DEFAULT 'FIXED',
                expense_date DATE NOT NULL,
                notes TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP NOT NULL DEFAULT NOW()
            )
        """))
        session.commit()
        print("✓ Tabela platform_expenses ok")

    print("\nMigração concluída com sucesso.")


if __name__ == "__main__":
    run()
