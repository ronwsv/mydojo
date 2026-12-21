"""
Cria um superadmin (dono da plataforma). Senha pedida no terminal, nunca no código.

Uso:
    docker exec -it mydojo_backend python scripts/create_superadmin.py email@dominio.com "Nome" [split_percent]
"""
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select
from app.database import engine, create_db_and_tables
from app.models.user import User, UserRole
from app.core.security import get_password_hash


def _superadmins() -> list[dict]:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    password = getpass.getpass("Senha: ")
    if len(password) < 12 or password != getpass.getpass("Repita a senha: "):
        sys.exit("Senha precisa ter 12+ caracteres e as duas digitações iguais.")
    split = float(sys.argv[3]) if len(sys.argv) > 3 else 100.0
    return [{"email": sys.argv[1].strip().lower(), "full_name": sys.argv[2], "password": password, "split_percent": split}]


def main():
    create_db_and_tables()

    with Session(engine) as session:
        for data in _superadmins():
            existing = session.exec(
                select(User).where(User.email == data["email"])
            ).first()

            if existing:
                print(f"[SKIP] {data['email']} já existe (role={existing.role})")
                continue

            user = User(
                email=data["email"],
                full_name=data["full_name"],
                hashed_password=get_password_hash(data["password"]),
                role=UserRole.SUPERADMIN,
                is_active=True,
                tenant_id=None,
                split_percent=data["split_percent"],
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            print(f"[OK] Superadmin criado: {user.email} (id={user.id})")

    print("Pronto.")


if __name__ == "__main__":
    main()
