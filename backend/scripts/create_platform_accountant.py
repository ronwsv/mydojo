"""
Cria um contador parceiro da plataforma.

Uso:
  docker exec -it bizcore_backend python -m scripts.create_platform_accountant \
    --email contador@parceiro.com --name "Nome Sobrenome" --password "senha123"
"""
import argparse
import sys

from sqlmodel import Session, select

from app.core.security import get_password_hash
from app.database import engine
from app.models.platform import PlatformAccountant


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--password", required=True)
    args = parser.parse_args()

    with Session(engine) as session:
        existing = session.exec(
            select(PlatformAccountant).where(PlatformAccountant.email == args.email)
        ).first()
        if existing:
            print(f"Contador com e-mail '{args.email}' já existe (id={existing.id}).")
            sys.exit(0)

        acc = PlatformAccountant(
            email=args.email,
            full_name=args.name,
            hashed_password=get_password_hash(args.password),
        )
        session.add(acc)
        session.commit()
        session.refresh(acc)
        print(f"✓ Contador criado: id={acc.id} email={acc.email}")


if __name__ == "__main__":
    main()
