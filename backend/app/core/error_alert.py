"""
Alerta por e-mail quando a API responde 500.

Sem isto, um 500 só existe no log do container: ninguém é avisado até um cliente
reclamar. O e-mail leva só o necessário para achar a stack no log: código do erro,
método, rota (com ids normalizados), tipo da exceção e horário. NUNCA vai mensagem
da exceção, corpo da requisição, query string nem dados do usuário (podem ter PII).

Regras:
  - só em produção (dev/testes nunca enviam) e só se ERROR_ALERT_EMAIL estiver preenchido;
  - no máximo 1 e-mail por (método + rota) a cada ERROR_ALERT_THROTTLE_SECONDS, para um
    erro em loop não lotar a caixa. A trava fica no Redis (vale entre workers); se o Redis
    estiver fora, cai para um dicionário em memória do processo;
  - envio em thread: nunca atrasa a resposta e nunca levanta exceção para o chamador.
"""
import html
import logging
import re
import threading
import time
from typing import Optional

import redis

from app.core.config import settings
from app.core.timezone import format_sp, now_sp

logger = logging.getLogger(__name__)

_redis = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True, socket_timeout=1, socket_connect_timeout=1)
_PREFIX = "error_alert:"
_local: dict[str, float] = {}  # fallback se o Redis cair: chave -> instante do último envio
_ID = re.compile(r"/\d+(?=/|$)")


def normalize_route(path: str) -> str:
    """`/api/v1/invoices/123/cancel` -> `/api/v1/invoices/{id}/cancel` (agrupa o throttle)."""
    return _ID.sub("/{id}", path)


def _should_send(key: str) -> bool:
    ttl = settings.ERROR_ALERT_THROTTLE_SECONDS
    try:
        # SET NX EX: só o primeiro de cada janela "ganha" a chave.
        return bool(_redis.set(_PREFIX + key, "1", nx=True, ex=ttl))
    except Exception:  # noqa: BLE001 — Redis fora não pode derrubar o tratamento do erro
        now = time.monotonic()
        if now - _local.get(key, -ttl) >= ttl:
            _local[key] = now
            return True
        return False


def _send(error_id: str, method: str, route: str, exc_type: str) -> None:
    try:
        from app.services.notifications import FOOTER_INTERNAL, _base_layout, email_service  # import tardio (evita ciclo)

        e = html.escape
        content = f"""
          <h2 style="margin:0 0 16px;color:#b91c1c">Erro 500 na API</h2>
          <table style="width:100%;border-collapse:collapse;font-size:14px">
            <tr><td style="padding:6px 0;color:#6b7280">Código</td><td style="padding:6px 0"><strong style="font-family:monospace">{e(error_id)}</strong></td></tr>
            <tr><td style="padding:6px 0;color:#6b7280">Rota</td><td style="padding:6px 0">{e(method)} {e(route)}</td></tr>
            <tr><td style="padding:6px 0;color:#6b7280">Exceção</td><td style="padding:6px 0">{e(exc_type)}</td></tr>
            <tr><td style="padding:6px 0;color:#6b7280">Quando</td><td style="padding:6px 0">{e(format_sp(now_sp()))}</td></tr>
          </table>
          <p style="margin-top:20px;font-size:13px;color:#374151">Para ver a stack:
            <code>docker compose logs backend | grep {e(error_id)}</code></p>
          <p style="font-size:12px;color:#9ca3af">Novos erros nesta mesma rota ficam em silêncio por
            {settings.ERROR_ALERT_THROTTLE_SECONDS // 60} min. Mensagem da exceção e dados do usuário
            não são enviados por e-mail.</p>
        """
        ok, err = email_service.send_raw(
            to=settings.ERROR_ALERT_EMAIL,
            subject=f"[Bazarof] Erro 500 {method} {route} ({error_id})",
            html=_base_layout(content, "Bazarof", footer=FOOTER_INTERNAL),
        )
        if not ok:
            logger.warning("Alerta de erro %s não enviado: %s", error_id, err)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Falha ao enviar alerta do erro %s: %s", error_id, exc)


def alert_server_error(error_id: str, method: str, path: str, exc: Optional[BaseException] = None) -> bool:
    """Dispara o alerta (em thread) se as regras permitirem. Retorna True se agendou o envio."""
    if settings.ENVIRONMENT != "production" or not settings.ERROR_ALERT_EMAIL:
        return False
    route = normalize_route(path)
    if not _should_send(f"{method}:{route}"):
        return False
    threading.Thread(
        target=_send,
        args=(error_id, method, route, type(exc).__name__ if exc else "?"),
        daemon=True,
    ).start()
    return True
