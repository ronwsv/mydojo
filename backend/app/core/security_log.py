"""
Log estruturado para eventos de segurança.

Logger nomeado `security` (separado do raiz pra não afetar logs de
aplicação normais). Saída JSON-line em `stderr` — mesmo destino do
uvicorn, fica visível em `docker logs bizcore_backend` sem
reconfiguração de hooks. Cada linha é um JSON parseable por jq /
elasticsearch / loki / qualquer ferramenta forense futura.

Eventos cobertos hoje (escopo): MFA (já no admin.py) + honeypot. O
restante do app segue usando o logger padrão por módulo — migrar tudo
pra JSON é um sweep separado e arriscado (quebra grep habitual no
docker logs).

Uso:
    from app.core.security_log import log_security_event
    log_security_event("mfa.enabled", user_id=42, request=request)
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Optional

from starlette.requests import Request

_LOGGER_NAME = "security"
_logger = logging.getLogger(_LOGGER_NAME)


class _JsonFormatter(logging.Formatter):
    """Formata cada LogRecord como uma linha JSON.

    Campos canônicos:
      - ts: ISO 8601 UTC
      - level: WARNING / INFO / etc
      - event: nome do evento (preenchido por log_security_event)
      - msg: backup textual (`record.getMessage()`)
      - extras: tudo passado via `extra={...}` (ip, path, user_id…)
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        # `extra={...}` no logger.info vira atributo no LogRecord. Pega
        # qualquer chave que não é built-in do logging.
        _RESERVED = {
            "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
            "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread", "threadName",
            "processName", "process", "message", "taskName",
        }
        extras = {k: v for k, v in record.__dict__.items() if k not in _RESERVED}
        if extras:
            payload.update(extras)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def _configure_once() -> None:
    """Configura o logger `security` uma vez no startup. Idempotente —
    chamar múltiplas vezes não duplica handlers (StreamHandler em
    stderr só é adicionado se não houver nenhum)."""
    if any(isinstance(h, logging.StreamHandler) for h in _logger.handlers):
        return
    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(_JsonFormatter())
    _logger.addHandler(handler)
    _logger.setLevel(logging.INFO)
    # Não propaga pro root — evita duplicação no uvicorn.access etc.
    _logger.propagate = False


def _client_ip(request: Optional[Request]) -> Optional[str]:
    """Extrai IP do cliente. Atrás de Caddy, slowapi+uvicorn já injetam
    X-Forwarded-For em `request.client.host` via `--proxy-headers` (PR
    feat/security-rate-limit-login)."""
    if request is None:
        return None
    return request.client.host if request.client else None


def log_security_event(
    event: str,
    *,
    level: int = logging.INFO,
    request: Optional[Request] = None,
    **fields: Any,
) -> None:
    """Loga um evento de segurança em JSON-line.

    Args:
        event: nome canônico (`mfa.enabled`, `honeypot.hit`, ...).
        level: logging.INFO por padrão; WARNING pra eventos suspeitos.
        request: opcional — extrai IP + path + user-agent.
        **fields: payload livre. Tipos não-JSON são serializados via
            `default=str`.
    """
    _configure_once()
    extra: dict[str, Any] = {"event": event, **fields}
    if request is not None:
        extra.setdefault("ip", _client_ip(request))
        extra.setdefault("path", str(request.url.path))
        ua = request.headers.get("user-agent")
        if ua:
            extra.setdefault("user_agent", ua[:200])
    _logger.log(level, event, extra=extra)
