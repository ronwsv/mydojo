"""
Onboarding da conta Asaas DA ESCOLA.

Cada escola pluga a própria conta Asaas:
  - POST /asaas/connect            — valida e armazena a chave (criptografada)
  - POST /asaas/test               — re-testa a conexão sem alterar nada
  - POST /asaas/regenerate-token   — gera novo webhook_token (invalidando o antigo)
  - DELETE /asaas/disconnect       — remove a chave; faturas existentes ficam órfãs
  - POST /asaas/webhook/sync       — (re)configura o webhook na conta Asaas da escola
  - GET /asaas/status              — estado atual + URL de webhook (fallback manual)

connect e regenerate-token já configuram o webhook sozinhos via API do Asaas
(services/asaas_webhook.py); copiar/colar no painel virou plano B.

A URL de webhook é montada com settings.PUBLIC_API_URL. Em dev (vazio), retorna
um placeholder que o frontend renderiza com aviso explícito de "configurar dominio".
"""

import logging
import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlmodel import select

from app.api.deps import OwnerOrAdmin, SessionDep
from app.core.config import settings
from app.core.crypto import CryptoError, encrypt
from app.models.tenant import AsaasEnvironment, Tenant
from app.services.payment_gateway import (
    ASAAS_BASE_URL_PRODUCTION,
    ASAAS_BASE_URL_SANDBOX,
    AsaasClient,
    AsaasError,
    asaas_for,
)
from app.services.asaas_webhook import WebhookSyncResult, ensure_tenant_webhook

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AsaasConnectRequest(BaseModel):
    api_key: str = Field(min_length=10, description="Chave de API gerada no painel Asaas.")
    environment: AsaasEnvironment


class AsaasStatusResponse(BaseModel):
    """Estado da conexão Asaas — chave NUNCA é retornada (nem mascarada)."""
    connected: bool
    environment: Optional[AsaasEnvironment]
    connected_at: Optional[datetime]
    disconnected_at: Optional[datetime]
    webhook_url: Optional[str]
    webhook_url_is_placeholder: bool  # True quando PUBLIC_API_URL não está setado
    # Token global da plataforma (ASAAS_WEBHOOK_SECRET) que vai no campo
    # "Token de autenticação" do painel Asaas. Não é secret-per-tenant: é o
    # mesmo header (asaas-access-token) usado pelo Asaas em TODOS os webhooks
    # da escola e validado contra a env do servidor. Compartilhá-lo com o
    # operador via painel é necessário pra ele configurar o webhook em produção.
    webhook_auth_token: Optional[str] = None
    # Resultado da configuração automática — só vem nas respostas que a
    # executam (connect, regenerate-token, webhook/sync); None no GET.
    webhook_sync: Optional["WebhookSyncRead"] = None


class WebhookSyncRead(BaseModel):
    status: str  # created | updated | skipped | failed
    message: str


AsaasStatusResponse.model_rebuild()


class AsaasTestResponse(BaseModel):
    ok: bool
    message: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_webhook_url(token: str) -> tuple[str, bool]:
    """
    Retorna (url, is_placeholder).
    Se PUBLIC_API_URL não estiver setado, devolve URL com placeholder explícito
    para o frontend renderizar com aviso "configure seu domínio antes de usar".
    """
    base = settings.PUBLIC_API_URL.rstrip("/") if settings.PUBLIC_API_URL else ""
    if not base:
        return f"https://api.SEUDOMINIO.com.br/api/v1/financial/webhooks/asaas/{token}", True
    return f"{base}/api/v1/financial/webhooks/asaas/{token}", False


def _generate_webhook_token() -> str:
    """Token URL-safe de 32 bytes (~43 chars). Suficiente contra brute-force."""
    return secrets.token_urlsafe(32)


def _generate_unique_webhook_token(session) -> str:
    """
    Gera token garantido único no DB (pre-check via SELECT).

    O DB também tem unique constraint, mas validar antes evita queimar
    o slot de outra escola num caso de race (ainda assim astronômico
    com 32 bytes de entropia).
    """
    for _ in range(5):
        candidate = _generate_webhook_token()
        existing = session.exec(
            select(Tenant).where(Tenant.asaas_webhook_token == candidate)
        ).first()
        if not existing:
            return candidate
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Falha ao gerar webhook token único. Tente novamente.",
    )


async def _sync_webhook(tenant: Tenant, email: Optional[str]) -> WebhookSyncResult:
    url, is_placeholder = _build_webhook_url(tenant.asaas_webhook_token)
    try:
        client = asaas_for(tenant)
    except AsaasError as exc:
        return WebhookSyncResult("failed", exc.message)
    return await ensure_tenant_webhook(client, url, is_placeholder, email or tenant.contact_email)


def _with_sync(resp: AsaasStatusResponse, result: WebhookSyncResult) -> AsaasStatusResponse:
    resp.webhook_sync = WebhookSyncRead(status=result.status, message=result.message)
    return resp


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/status", response_model=AsaasStatusResponse)
def asaas_status(
    current_user: OwnerOrAdmin, session: SessionDep, response: Response,
) -> AsaasStatusResponse:
    """Retorna o estado atual da conexão Asaas da escola."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")
    return _status_response(tenant, response)


def _status_response(tenant: Tenant, response: Response) -> AsaasStatusResponse:
    """
    Monta o status. Todos os endpoints daqui devolvem webhook_auth_token
    (secret), então todos marcam no-store — não só o GET.

    Antes, connect/regenerate/disconnect chamavam asaas_status(current_user,
    session) sem o `response` → TypeError → 500 DEPOIS do commit: a ação
    era salva mas a tela mostrava erro.
    """
    # Impede que navegadores/proxies façam cache, mesmo que back-forward cache
    # ou disco persistam a resposta.
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"

    if tenant.asaas_webhook_token:
        url, is_placeholder = _build_webhook_url(tenant.asaas_webhook_token)
    else:
        url, is_placeholder = None, False

    return AsaasStatusResponse(
        connected=bool(tenant.asaas_api_key_enc),
        environment=tenant.asaas_environment,
        connected_at=tenant.asaas_connected_at,
        disconnected_at=tenant.asaas_disconnected_at,
        webhook_url=url,
        webhook_url_is_placeholder=is_placeholder,
        webhook_auth_token=settings.ASAAS_WEBHOOK_SECRET or None,
    )


@router.post("/connect", response_model=AsaasStatusResponse)
async def asaas_connect(
    body: AsaasConnectRequest,
    current_user: OwnerOrAdmin,
    session: SessionDep,
    response: Response,
) -> AsaasStatusResponse:
    """
    Valida a chave fazendo uma chamada de teste no Asaas e, em sucesso,
    armazena criptografada. Gera o webhook_token (preserva o existente em
    reconexões pra não quebrar a configuração no Asaas da escola).
    """
    base_url = (
        ASAAS_BASE_URL_PRODUCTION
        if body.environment == AsaasEnvironment.PRODUCTION
        else ASAAS_BASE_URL_SANDBOX
    )

    # Valida a chave ANTES de salvar — fail fast sem persistir lixo no banco
    try:
        await AsaasClient(api_key=body.api_key, base_url=base_url).ping()
    except AsaasError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Chave inválida ou Asaas inacessível: {exc.message}",
        )

    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    # Token é preservado entre desconexão/reconexão pra escola não precisar
    # atualizar a URL no Asaas dela. Só geramos no primeiro connect.
    if not tenant.asaas_webhook_token:
        tenant.asaas_webhook_token = _generate_unique_webhook_token(session)

    try:
        tenant.asaas_api_key_enc = encrypt(body.api_key)
    except CryptoError as exc:
        logger.error("Falha ao criptografar chave Asaas: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Configuração de criptografia inválida no servidor.",
        )

    tenant.asaas_environment = body.environment
    tenant.asaas_connected_at = datetime.utcnow()
    tenant.asaas_disconnected_at = None
    tenant.updated_at = datetime.utcnow()
    session.add(tenant)
    session.commit()
    session.refresh(tenant)

    logger.info(
        "Tenant id=%d conectou Asaas (env=%s)", tenant.id, body.environment.value
    )

    sync = await _sync_webhook(tenant, current_user.email)
    logger.info("Tenant id=%d webhook Asaas automático: %s", tenant.id, sync.status)
    return _with_sync(_status_response(tenant, response), sync)


@router.post("/test", response_model=AsaasTestResponse)
async def asaas_test(current_user: OwnerOrAdmin, session: SessionDep) -> AsaasTestResponse:
    """Testa a conexão Asaas atual (chave já armazenada). Não altera nada."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant or not tenant.asaas_api_key_enc:
        raise HTTPException(status_code=400, detail="Conta Asaas não conectada.")

    # asaas_for já converte CryptoError em AsaasNotConfiguredError (subclass
    # de AsaasError), então um único except cobre os dois casos.
    try:
        await asaas_for(tenant).ping()
        return AsaasTestResponse(ok=True, message="Conexão OK.")
    except AsaasError as exc:
        return AsaasTestResponse(ok=False, message=exc.message)


@router.post("/regenerate-token", response_model=AsaasStatusResponse)
async def asaas_regenerate_token(
    current_user: OwnerOrAdmin, session: SessionDep, response: Response,
) -> AsaasStatusResponse:
    """
    Gera um novo webhook_token, invalidando o antigo, e atualiza a URL do
    webhook na conta Asaas da escola (o webhook com o token antigo é reaproveitado).

    Exige Asaas conectado — gerar token sem conta vinculada não tem efeito útil
    e só cria ruído no banco.
    """
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    if not tenant.asaas_api_key_enc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Conecte uma conta Asaas antes de regenerar o token de webhook.",
        )

    tenant.asaas_webhook_token = _generate_unique_webhook_token(session)
    tenant.updated_at = datetime.utcnow()
    session.add(tenant)
    session.commit()
    session.refresh(tenant)

    logger.info(
        "Tenant id=%d regenerou webhook token Asaas (por user_id=%d)",
        tenant.id, current_user.id,
    )
    sync = await _sync_webhook(tenant, current_user.email)
    return _with_sync(_status_response(tenant, response), sync)


@router.post("/webhook/sync", response_model=AsaasStatusResponse)
async def asaas_webhook_sync(
    current_user: OwnerOrAdmin, session: SessionDep, response: Response,
) -> AsaasStatusResponse:
    """Botão "Reconfigurar webhook": cria ou corrige o webhook na conta Asaas da escola."""
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")
    if not tenant.asaas_api_key_enc or not tenant.asaas_webhook_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Conecte uma conta Asaas antes de configurar o webhook.",
        )
    sync = await _sync_webhook(tenant, current_user.email)
    logger.info("Tenant id=%d reconfigurou webhook Asaas: %s", tenant.id, sync.status)
    return _with_sync(_status_response(tenant, response), sync)


@router.delete("/disconnect", response_model=AsaasStatusResponse)
def asaas_disconnect(
    current_user: OwnerOrAdmin, session: SessionDep, response: Response,
) -> AsaasStatusResponse:
    """
    Desconecta a conta Asaas. Limpa chave, ambiente e marca timestamp de
    desconexão. Webhook token É PRESERVADO — se o usuário reconectar com
    a mesma conta Asaas, a URL de webhook continua válida sem precisar
    atualizar no painel Asaas da escola.

    AVISO: faturas com asaas_payment_id existentes não são deletadas. Se
    a escola reconectar com chave de OUTRA conta Asaas, esses payment_ids
    ficam órfãos (não vão atualizar via webhook nem permitir cancelamento).
    """
    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant não encontrado.")

    now = datetime.utcnow()
    tenant.asaas_api_key_enc = None
    tenant.asaas_environment = None
    # Zera connected_at — semântica é "desde quando está conectado AGORA",
    # não histórico. Ver disconnected_at pra última desconexão.
    tenant.asaas_connected_at = None
    tenant.asaas_disconnected_at = now
    tenant.updated_at = now
    session.add(tenant)
    session.commit()

    logger.info(
        "Tenant id=%d desconectou Asaas (por user_id=%d)",
        tenant.id, current_user.id,
    )
    return _status_response(tenant, response)
