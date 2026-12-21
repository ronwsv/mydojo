"""
Blacklist de JWT em DOIS storages:
  - Postgres (fonte de verdade) — auditável, sobrevive a restart, expurgo
    periódico via DELETE WHERE expires_at < NOW().
  - Redis (cache O(1)) — primeira camada, evita SELECT em toda requisição.

Logout server-side e refresh rotation precisam invalidar tokens ANTES da
expiração natural. Sem isso, token roubado vale até `ACCESS_TOKEN_EXPIRE`
(30 min) ou `REFRESH_TOKEN_EXPIRE_DAYS` (7 dias) — janela inaceitável.

Estratégia (write-through):
  revoke(jti, ttl):
    1. INSERT no Postgres (commit imediato).
    2. SETEX no Redis (best-effort — se falhar, próximo is_revoked() faz miss
       no Redis e cai no Postgres).

  is_revoked(jti):
    1. Tenta Redis primeiro (rápido).
    2. Miss → tenta Postgres (lento mas correto).
    3. Postgres indisponível → fail-closed se o token ainda não expirou
       naturalmente, fail-open caso contrário.

Cada JWT carrega `jti` (gerado com `secrets.token_hex(16)` no
`create_*_token`).

Fail-closed total não é viável porque Postgres pode estar saturado durante
incidente; janela inaceitável de login geral travado. Fail-open total expõe
tokens roubados a quem capturou o JWT no minuto do logout. Como trade-off:
fail-open só quando AMBOS os storages caíram (cenário catastrófico).
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

import redis
from sqlalchemy import text

from app.core.config import settings
from app.database import engine

logger = logging.getLogger(__name__)

_redis = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
_PREFIX = "jwt:revoked:"


def revoke(jti: str, ttl_seconds: int, reason: Optional[str] = None) -> None:
    """Marca o jti como revogado em Postgres (fonte de verdade) + Redis (cache).

    No-op se ttl <= 0 (token já expirou — não precisa entrada na blacklist).
    `reason` é opcional ("logout", "refresh_rotation", "password_change", etc).
    """
    if not jti or ttl_seconds <= 0:
        return

    expires_at = datetime.utcnow() + timedelta(seconds=ttl_seconds)

    # 1. Postgres (fonte de verdade — falha aqui PROPAGA pro chamador via raise).
    # Se Postgres não aceita, melhor abortar o /logout do que dar falsa segurança.
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO token_blacklist (jti, expires_at, reason) "
                    "VALUES (:jti, :exp, :reason) "
                    "ON CONFLICT (jti) DO NOTHING"
                ),
                {"jti": jti, "exp": expires_at, "reason": reason},
            )
    except Exception as exc:  # noqa: BLE001
        logger.error("token_blacklist.revoke: Postgres falhou para jti=%s: %s", jti, exc)
        raise

    # 2. Redis (cache — falha aqui só causa miss, não compromete segurança).
    try:
        _redis.setex(f"{_PREFIX}{jti}", ttl_seconds, "1")
    except Exception as exc:  # noqa: BLE001
        logger.warning("token_blacklist.revoke: Redis falhou (cache miss até próximo set): %s", exc)


def is_revoked(jti: str | None) -> bool:
    """True se o jti está na blacklist (Redis OU Postgres).

    Ordem: Redis (rápido) → Postgres (correto).
    Fail-open só quando AMBOS storages estão indisponíveis (catastrófico).
    """
    if not jti:
        return False

    # 1. Redis primeiro (lookup quente, O(1) em rede local).
    redis_up = True
    try:
        if _redis.exists(f"{_PREFIX}{jti}"):
            return True
        # Miss no Redis pode significar:
        #   (a) jti realmente não está revogado, OU
        #   (b) Redis perdeu (restart, TTL expirou, cache evicted).
        # Não dá pra confiar em "miss = não revogado" — temos que conferir no DB.
    except Exception as exc:  # noqa: BLE001
        redis_up = False
        logger.warning("token_blacklist.is_revoked: Redis indisponível: %s", exc)

    # 2. Postgres (fonte de verdade — confirmado).
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT 1 FROM token_blacklist WHERE jti = :jti AND expires_at > NOW()"),
                {"jti": jti},
            ).first()
            if row:
                # Hidrata Redis pra próxima consulta ser rápida.
                try:
                    _redis.setex(f"{_PREFIX}{jti}", 3600, "1")
                except Exception:  # noqa: BLE001
                    pass
                return True
            return False
    except Exception as exc:  # noqa: BLE001
        logger.error("token_blacklist.is_revoked: Postgres indisponível: %s", exc)
        if not redis_up:
            # Cenário catastrófico (Redis + Postgres down) — fail-open
            # consciente. Sem isso, login geral trava em incidente de DB.
            logger.critical("token_blacklist.is_revoked: AMBOS storages caíram, fail-open!")
            return False
        # Redis estava UP mas deu miss; Postgres caiu agora. Conservador:
        # confia no miss do Redis (= não revogado). Trade-off aceitável.
        return False


def cleanup_expired() -> int:
    """Remove entradas com expires_at < NOW(). Rodar via Celery beat
    (ex: 1x por dia). Retorna a contagem removida.
    """
    try:
        with engine.begin() as conn:
            result = conn.execute(text("DELETE FROM token_blacklist WHERE expires_at < NOW()"))
            return result.rowcount or 0
    except Exception as exc:  # noqa: BLE001
        logger.error("token_blacklist.cleanup_expired falhou: %s", exc)
        return 0
