"""
Webhook do Resend Receiving: e-mail recebido em @bazarof.com.br → encaminhado
para settings.INBOUND_FORWARD_TO (ver app/services/inbound_email.py).

Fica sob /api/v1/public/ porque o TenantMiddleware já pula resolução de tenant
nesse prefixo (o Resend não manda subdomínio). A autenticação é a assinatura
Svix do corpo cru — sem ela, 401, e nada é enfileirado.
"""
import json
import logging

from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import settings
from app.services import inbound_email

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/resend", status_code=200)
async def resend_inbound_webhook(request: Request):
    if not inbound_email.is_configured():
        # 503 faz o Resend tentar de novo mais tarde, em vez de perder o e-mail.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Recebimento não configurado.")

    body = await request.body()
    ok = inbound_email.verify_svix_signature(
        settings.RESEND_INBOUND_WEBHOOK_SECRET,
        request.headers.get("svix-id"),
        request.headers.get("svix-timestamp"),
        request.headers.get("svix-signature"),
        body,
    )
    if not ok:
        logger.warning("inbound webhook: assinatura inválida (svix-id=%s)", request.headers.get("svix-id"))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Assinatura inválida.")

    try:
        event = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Payload inválido.")

    if event.get("type") != "email.received":
        return {"received": True, "ignored": event.get("type")}

    email_id = str((event.get("data") or {}).get("email_id") or "")
    if not email_id:
        raise HTTPException(status_code=400, detail="email_id ausente.")

    # Import tardio: evita carregar o módulo de tasks (e o Celery) no import da API.
    from app.worker.tasks import forward_inbound_email

    forward_inbound_email.delay(email_id)
    return {"received": True}
