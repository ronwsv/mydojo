"""
Recovery operacional: desativa MFA de um super-admin pelo e-mail.

Uso quando o admin perde o celular E perdeu os backup codes (o caminho
self-service via `/admin/profile` precisa de senha + TOTP/backup code, que
ele não tem mais).

Uso:
    docker exec -it bizcore_backend python scripts/reset_superadmin_mfa.py <email>

Ou localmente com PYTHONPATH configurado:
    cd backend && python scripts/reset_superadmin_mfa.py <email>

Confirma antes de aplicar. Loga `mfa.disabled` (mesma chave do endpoint
self-service pra audit consistente).
"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select  # noqa: E402

from app.database import engine, create_db_and_tables  # noqa: E402
from app.models.user import SuperadminBackupCode, User, UserRole  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("reset_mfa")


def reset_mfa(email: str) -> int:
    email_lc = email.strip().lower()
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email_lc)).first()
        if not user:
            log.error("Usuário não encontrado: %s", email_lc)
            return 2
        if user.role != UserRole.SUPERADMIN:
            log.error("Usuário %s não é SUPERADMIN (role=%s). Abortado.", email_lc, user.role)
            return 2
        if not user.totp_enabled and not user.totp_secret:
            log.info("MFA já estava desativado para %s. Nada a fazer.", email_lc)
            return 0

        print(f"\n  Usuário: {user.full_name} <{user.email}>")
        print(f"  totp_enabled: {user.totp_enabled}")
        print(f"  totp_enabled_at: {user.totp_enabled_at}")
        ans = input("\nDesativar MFA e apagar TODOS os backup codes? [yes/N] ").strip().lower()
        if ans != "yes":
            log.info("Abortado pelo operador.")
            return 1

        user.totp_enabled = False
        user.totp_secret = None
        user.totp_pending_secret = None
        user.totp_pending_expires_at = None
        user.totp_enabled_at = None
        user.totp_last_used_ts = None
        session.add(user)

        codes = session.exec(
            select(SuperadminBackupCode).where(SuperadminBackupCode.user_id == user.id)
        ).all()
        for bc in codes:
            session.delete(bc)
        session.commit()

        log.warning(
            "mfa.disabled user_id=%s (via reset_superadmin_mfa.py, %d backup codes apagados)",
            user.id, len(codes),
        )
        print("\nOK. Próximo login do super-admin será apenas com e-mail + senha.")
        return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Uso: {sys.argv[0]} <email>")
        sys.exit(2)
    create_db_and_tables()
    sys.exit(reset_mfa(sys.argv[1]))
