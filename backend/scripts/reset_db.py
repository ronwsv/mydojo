"""
Reset destrutivo do banco. APAGA TUDO e recria as tabelas a partir dos models.

Uso (de dentro do container backend):
  python -m scripts.reset_db --confirm

Quando rodar:
  - Em dev, depois de mudanças de schema (renomes, novos campos, etc.) — porque
    o projeto não tem Alembic ainda e SQLModel.metadata.create_all() não migra.

NUNCA rodar em produção. Será substituído por Alembic antes do primeiro deploy.
"""

import argparse
import sys

from sqlmodel import SQLModel

# Importação garantida de todos os models antes de drop_all/create_all
from app.database import engine
from app.models import (  # noqa: F401
    contract,
    contract_modality,
    financial,
    notification,
    platform,
    schedule,
    site,
    student,
    tenant,
    user,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Reset destrutivo do banco")
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Necessário para executar — proteção contra rodar por engano",
    )
    args = parser.parse_args()

    if not args.confirm:
        print("ERRO: passe --confirm para executar (operação destrutiva).")
        return 1

    print("Apagando todas as tabelas...")
    SQLModel.metadata.drop_all(engine)
    print("Recriando tabelas a partir dos models...")
    SQLModel.metadata.create_all(engine)
    print("OK — banco resetado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
