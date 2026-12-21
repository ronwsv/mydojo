"""
Script para criar os 2 donos da plataforma como superadmins.

Uso:
    docker exec -it bizcore_backend python scripts/create_superadmin.py

Ou localmente com PYTHONPATH configurado:
    cd backend && python scripts/create_superadmin.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select
from app.database import engine, create_db_and_tables
from app.models.user import User, UserRole
from app.core.security import get_password_hash

SUPERADMINS = [
    {
        "email": "ronwsv@gmail.com",
        "full_name": "Ron",
        "password": "MyBiz@2025#Super",
        "split_percent": 50.0,
    },
    {
        "email": "idiomas.enjoy2learn@gmail.com",
        "full_name": "Dennis George",
        "password": "MyBiz@2025#Super",
        "split_percent": 50.0,
    },
]
# Nota: ron@zangari.com.br foi removido — usar ronwsv@gmail.com e idiomas.enjoy2learn@gmail.com


def main():
    create_db_and_tables()

    with Session(engine) as session:
        for data in SUPERADMINS:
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
