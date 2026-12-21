"""
Encaminhamento de e-mail recebido em @bazarof.com.br para uma caixa externa (Gmail).

Fluxo:
  1. MX do bazarof.com.br aponta para o Resend Receiving.
  2. O Resend chama POST /api/v1/public/inbound-email/resend (evento `email.received`)
     com SÓ os metadados — o webhook não traz corpo nem anexos.
  3. O endpoint confere a assinatura (Svix) e enfileira `forward_inbound_email`.
  4. A task busca o e-mail (GET /emails/receiving/{id}) e os anexos
     (GET /emails/receiving/{id}/attachments → download_url) e reenvia via
     POST /emails para settings.INBOUND_FORWARD_TO, com Reply-To no remetente
     original: responder no Gmail vai direto para quem escreveu.

Idempotência: o envio usa `Idempotency-Key: fwd-<email_id>` (Resend guarda 24 h),
então reentrega do webhook ou retry da task não duplicam o encaminhamento.

Privacidade: nada do conteúdo vai para log — só id do e-mail e domínio do remetente.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html as _html
import logging
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_API = "https://api.resend.com"
# Tolerância de relógio da assinatura (padrão Svix): evita replay de webhook antigo.
SIGNATURE_TOLERANCE_S = 5 * 60
# Limite do Resend é 40 MB por e-mail DEPOIS do base64 (~4/3). 25 MB de binário
# deixa folga; o que passar disso vai como aviso no corpo, não como anexo.
MAX_ATTACHMENTS_BYTES = 25 * 1024 * 1024
FORWARD_MARK_HEADER = "X-Bazarof-Forwarded"


class ForwardError(Exception):
    """Falha ao encaminhar. `transient=True` → vale tentar de novo."""

    def __init__(self, message: str, transient: bool):
        super().__init__(message)
        self.transient = transient


def is_configured() -> bool:
    return bool(
        settings.RESEND_INBOUND_API_KEY
        and settings.RESEND_INBOUND_WEBHOOK_SECRET
        and settings.INBOUND_FORWARD_TO
    )


# ---------------------------------------------------------------------------
# Assinatura do webhook (Svix)
# ---------------------------------------------------------------------------

def verify_svix_signature(
    secret: str,
    msg_id: Optional[str],
    timestamp: Optional[str],
    signature_header: Optional[str],
    body: bytes,
    now: Optional[float] = None,
) -> bool:
    """Confere a assinatura do webhook no esquema Svix.

    Conteúdo assinado: "<svix-id>.<svix-timestamp>.<corpo cru>", HMAC-SHA256 com a
    chave = base64 da parte depois de "whsec_". O header traz uma ou mais
    assinaturas "v1,<base64>" separadas por espaço (rotação de segredo).
    """
    if not (secret and msg_id and timestamp and signature_header):
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - ts) > SIGNATURE_TOLERANCE_S:
        return False
    try:
        key = base64.b64decode(secret.split("_", 1)[1] if secret.startswith("whsec_") else secret)
    except Exception:  # noqa: BLE001
        return False
    signed = f"{msg_id}.{timestamp}.".encode() + body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    for part in signature_header.split():
        version, _, sig = part.partition(",")
        if version == "v1" and hmac.compare_digest(sig, expected):
            return True
    return False


# ---------------------------------------------------------------------------
# Montagem do e-mail encaminhado
# ---------------------------------------------------------------------------

@dataclass
class Attachment:
    filename: str
    content: bytes
    content_type: Optional[str] = None


def _addr_domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].strip(" >").lower() if "@" in addr else "?"


def build_forward_payload(
    email: dict[str, Any],
    attachments: list[Attachment],
    skipped: list[str],
    forward_to: str,
    from_address: str,
) -> dict[str, Any]:
    """Corpo do POST /emails a partir do e-mail recebido (pura: sem rede)."""
    sender = str(email.get("from") or "").strip()
    to = ", ".join(email.get("to") or [])
    subject = str(email.get("subject") or "(sem assunto)").strip()
    reply_to = [r for r in (email.get("reply_to") or []) if r] or ([sender] if sender else [])

    esc = _html.escape
    rows = [
        ("De", sender),
        ("Para", to),
        ("Cc", ", ".join(email.get("cc") or [])),
        ("Data", str(email.get("created_at") or "")),
        ("Assunto", subject),
    ]
    header_html = "".join(
        f'<tr><td style="padding:2px 12px 2px 0;color:#6b7280;">{esc(k)}:</td>'
        f'<td style="padding:2px 0;color:#111827;">{esc(v)}</td></tr>'
        for k, v in rows
        if v
    )
    note = ""
    if skipped:
        note = (
            '<p style="margin:8px 0 0;color:#b45309;">Anexos grandes demais para encaminhar '
            "(veja no painel do Resend → Emails → Receiving): "
            + esc(", ".join(skipped))
            + "</p>"
        )
    banner = (
        '<div style="font-family:Arial,sans-serif;font-size:13px;border:1px solid #e5e7eb;'
        'border-radius:8px;padding:12px 14px;margin:0 0 16px;background:#f9fafb;">'
        '<p style="margin:0 0 6px;font-weight:bold;color:#111827;">'
        "Mensagem recebida em " + esc(to or "bazarof.com.br") + "</p>"
        f'<table style="border-collapse:collapse;font-size:13px;">{header_html}</table>'
        + note
        + '<p style="margin:8px 0 0;color:#6b7280;">Responda normalmente: a resposta vai para o remetente.</p>'
        "</div>"
    )

    body_html = email.get("html")
    if not body_html:
        text = str(email.get("text") or "")
        body_html = f'<pre style="white-space:pre-wrap;font-family:inherit;">{esc(text)}</pre>'

    text_banner = "\n".join(f"{k}: {v}" for k, v in rows if v)
    payload: dict[str, Any] = {
        "from": f"Bazarof (encaminhado) <{from_address}>",
        "to": [forward_to],
        "subject": f"[{to or 'bazarof.com.br'}] {subject}"[:998],
        "html": banner + body_html,
        "text": f"Mensagem recebida\n{text_banner}\n\n{email.get('text') or ''}",
        "headers": {FORWARD_MARK_HEADER: "1"},
    }
    if reply_to:
        payload["reply_to"] = reply_to
    if attachments:
        payload["attachments"] = [
            {
                "filename": a.filename,
                "content": base64.b64encode(a.content).decode(),
                **({"content_type": a.content_type} if a.content_type else {}),
            }
            for a in attachments
        ]
    return payload


# ---------------------------------------------------------------------------
# Rede (Resend)
# ---------------------------------------------------------------------------

def _raise_for(resp: httpx.Response, what: str) -> None:
    if resp.status_code < 400:
        return
    transient = resp.status_code >= 500 or resp.status_code in (408, 409, 429)
    raise ForwardError(f"{what}: HTTP {resp.status_code}", transient=transient)


def forward_received_email(email_id: str) -> str:
    """Busca o e-mail recebido e encaminha. Retorna o id do envio no Resend.

    Levanta ForwardError (transient ou não). Não loga conteúdo.
    """
    if not is_configured():
        raise ForwardError("encaminhamento não configurado", transient=False)
    if settings.INBOUND_FORWARD_TO.lower().endswith("@bazarof.com.br"):
        # Encaminhar para o próprio domínio faria o e-mail voltar ao webhook: loop.
        raise ForwardError("INBOUND_FORWARD_TO não pode ser @bazarof.com.br", transient=False)

    auth = {"Authorization": f"Bearer {settings.RESEND_INBOUND_API_KEY}"}
    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.get(f"{_API}/emails/receiving/{email_id}", headers=auth)
            _raise_for(r, "buscar e-mail")
            email = r.json()

            hdrs = {k.lower(): v for k, v in (email.get("headers") or {}).items()}
            if FORWARD_MARK_HEADER.lower() in hdrs:
                logger.info("inbound %s: já é um encaminhamento nosso, ignorado", email_id)
                return ""

            attachments: list[Attachment] = []
            skipped: list[str] = []
            if email.get("attachments"):
                r = client.get(
                    f"{_API}/emails/receiving/{email_id}/attachments",
                    headers=auth,
                    params={"limit": 100},
                )
                _raise_for(r, "listar anexos")
                total = 0
                for item in r.json().get("data") or []:
                    name = str(item.get("filename") or "anexo")
                    size = int(item.get("size") or 0)
                    url = item.get("download_url")
                    if not url or total + size > MAX_ATTACHMENTS_BYTES:
                        skipped.append(name)
                        continue
                    d = client.get(url)
                    _raise_for(d, "baixar anexo")
                    total += len(d.content)
                    if total > MAX_ATTACHMENTS_BYTES:
                        skipped.append(name)
                        continue
                    attachments.append(Attachment(name, d.content, item.get("content_type")))

            payload = build_forward_payload(
                email,
                attachments,
                skipped,
                forward_to=settings.INBOUND_FORWARD_TO,
                from_address=settings.RESEND_FROM_ADDRESS,
            )
            r = client.post(
                f"{_API}/emails",
                headers={**auth, "Idempotency-Key": f"fwd-{email_id}"},
                json=payload,
            )
            _raise_for(r, "enviar encaminhamento")
            sent_id = (r.json() or {}).get("id", "")
    except httpx.HTTPError as exc:
        raise ForwardError(f"rede: {type(exc).__name__}", transient=True) from exc

    logger.info(
        "inbound %s encaminhado (remetente @%s, %d anexo(s), %d pulado(s)) → resend %s",
        email_id, _addr_domain(str(email.get("from") or "")), len(attachments), len(skipped), sent_id,
    )
    return sent_id
