"""
Configuração automática do webhook na conta Asaas DA ESCOLA.

Antes o professor tinha que copiar URL + token do nosso painel e colar no
painel do Asaas. Agora, ao conectar (ou regenerar o token, ou clicar em
"Reconfigurar"), o backend cria/atualiza o webhook direto pela API dele.

Idempotente: identifica o "nosso" webhook pelo prefixo da URL
({PUBLIC_API_URL}/api/v1/financial/webhooks/asaas/). Se já existe — inclusive
um criado à mão pelo professor, ou um com token antigo — atualiza esse em vez
de criar outro (duplicado = cada evento chegando 2x). Webhooks de outros
sistemas na mesma conta não são tocados.

Falha aqui NUNCA derruba o connect: a chave já foi validada e salva; o painel
mostra o resultado e mantém a configuração manual como plano B.
"""

import logging
from dataclasses import dataclass
from typing import Literal, Optional

import httpx

from app.core.config import settings
from app.services.payment_gateway import AsaasClient, AsaasError

logger = logging.getLogger(__name__)

# Eventos que o handler (financial.py → resolve_webhook_status) usa. Num
# webhook já existente preservamos os eventos extras que a escola marcou.
REQUIRED_EVENTS = (
    "PAYMENT_RECEIVED",
    "PAYMENT_CONFIRMED",
    "PAYMENT_OVERDUE",
    "PAYMENT_DELETED",
    "PAYMENT_REFUNDED",
)
WEBHOOK_NAME = "Bazarof"

SyncStatus = Literal["created", "updated", "skipped", "failed"]


@dataclass
class WebhookSyncResult:
    status: SyncStatus
    message: str


def _url_prefix(url: str) -> str:
    """URL sem o token final — identifica webhooks nossos com token antigo."""
    return url.rsplit("/", 1)[0] + "/"


async def ensure_tenant_webhook(
    client: AsaasClient,
    url: str,
    is_placeholder: bool,
    email: Optional[str],
) -> WebhookSyncResult:
    if is_placeholder:
        return WebhookSyncResult(
            "skipped",
            "Domínio público do servidor não configurado (PUBLIC_API_URL) — webhook não criado.",
        )

    try:
        hooks = await client.list_webhooks()
        prefix = _url_prefix(url)
        ours = [h for h in hooks if (h.get("url") or "").startswith(prefix)]
        # Preferência: o que já aponta pro token atual; senão, um com token antigo.
        target = next((h for h in ours if h.get("url") == url), None) or (ours[0] if ours else None)

        events = set(REQUIRED_EVENTS)
        if target:
            events |= set(target.get("events") or [])

        payload = {
            "name": (target or {}).get("name") or WEBHOOK_NAME,
            "url": url,
            "enabled": True,
            "interrupted": False,  # reativa fila pausada por falhas antigas
            "apiVersion": 3,
            "sendType": "SEQUENTIALLY",
            "events": sorted(events),
        }
        if email:
            payload["email"] = email
        # Sem secret no servidor o handler não exige o header — não manda vazio.
        if settings.ASAAS_WEBHOOK_SECRET:
            payload["authToken"] = settings.ASAAS_WEBHOOK_SECRET

        if target is None:
            await client.create_webhook(payload)
            return WebhookSyncResult("created", "Webhook criado na sua conta Asaas.")

        await client.update_webhook(target["id"], payload)
        return WebhookSyncResult("updated", "Webhook da sua conta Asaas verificado e atualizado.")

    except (AsaasError, httpx.HTTPError) as exc:
        detail = exc.message if isinstance(exc, AsaasError) else "Asaas inacessível"
        logger.warning("Falha ao configurar webhook Asaas automaticamente: %s", detail)
        return WebhookSyncResult(
            "failed",
            f"Não foi possível configurar o webhook automaticamente ({detail}). "
            "Configure manualmente com os dados abaixo.",
        )
