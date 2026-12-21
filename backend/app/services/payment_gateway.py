"""
Integração com o Asaas — gateway de pagamento brasileiro.
Documentação: https://docs.asaas.com

Arquitetura multi-tenant:
  - Cada ESCOLA conecta a própria conta Asaas. Chave criptografada com Fernet
    e guardada em tenant.asaas_api_key_enc.
  - A PLATAFORMA tem uma conta Asaas separada (settings.ASAAS_API_KEY) usada
    apenas para cobrar as escolas pela mensalidade do SaaS.

Como instanciar:
  - Para cobrar um aluno (escola → aluno):  asaas_for(tenant)
  - Para cobrar uma escola (você → escola): platform_asaas()

Fluxo principal (escola → aluno):
  1. Criar cliente no Asaas da escola → salva asaas_customer_id no Student
  2. Criar cobrança → salva asaas_payment_id + PIX/boleto na Invoice
  3. Asaas notifica via webhook (POST /webhooks/asaas/{tenant.asaas_webhook_token})
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING, Any, Optional

import httpx

from app.core.config import settings
from app.core.crypto import CryptoError, decrypt

if TYPE_CHECKING:
    from app.models.tenant import Tenant


# ---------------------------------------------------------------------------
# Erros
# ---------------------------------------------------------------------------

class AsaasError(Exception):
    """Erro retornado pela API do Asaas."""
    def __init__(self, message: str, status_code: int = 0):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class AsaasNotConfiguredError(AsaasError):
    """A escola ainda não conectou a conta Asaas dela."""
    def __init__(self, message: str = "Conta Asaas não conectada para esta escola."):
        super().__init__(message, status_code=400)


# ---------------------------------------------------------------------------
# URLs base
# ---------------------------------------------------------------------------

ASAAS_BASE_URL_SANDBOX = "https://sandbox.asaas.com/api/v3"
ASAAS_BASE_URL_PRODUCTION = "https://api.asaas.com/v3"


# ---------------------------------------------------------------------------
# Cliente
# ---------------------------------------------------------------------------

class AsaasClient:
    """
    Cliente HTTP para uma conta Asaas específica.

    Não é singleton: instancie via factories `asaas_for(tenant)` ou
    `platform_asaas()`. A chave é capturada na criação e usada nas chamadas.
    """

    def __init__(self, api_key: str, base_url: str):
        if not api_key:
            raise AsaasNotConfiguredError("Chave Asaas vazia.")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def _headers(self) -> dict:
        return {
            "access_token": self._api_key,
            "Content-Type": "application/json",
        }

    def _raise_for_errors(self, response: httpx.Response) -> dict:
        """Lança AsaasError com a mensagem da API se status não for 2xx."""
        if response.is_error:
            try:
                detail = response.json()
                errors = detail.get("errors", [{}])
                msg = errors[0].get("description", response.text) if errors else response.text
            except Exception:
                msg = response.text
            raise AsaasError(msg, status_code=response.status_code)
        return response.json()

    # ------------------------------------------------------------------
    # Health check (usado pelo "Conectar e testar")
    # ------------------------------------------------------------------

    async def ping(self) -> dict:
        """
        Faz uma chamada barata pra validar a chave.
        GET /customers?limit=1 — se retornar 200 a chave é válida.
        """
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/customers",
                headers=self._headers,
                params={"limit": 1},
                timeout=10,
            )
        return self._raise_for_errors(response)

    # ------------------------------------------------------------------
    # Webhooks (configuração automática da conta da escola)
    # ------------------------------------------------------------------

    async def list_webhooks(self) -> list[dict]:
        """GET /webhooks — o Asaas limita a 10 webhooks por conta, uma página basta."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/webhooks",
                headers=self._headers,
                params={"limit": 100},
                timeout=10,
            )
        return self._raise_for_errors(response).get("data", [])

    async def create_webhook(self, payload: dict) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/webhooks",
                headers=self._headers,
                json=payload,
                timeout=15,
            )
        return self._raise_for_errors(response)

    async def update_webhook(self, webhook_id: str, payload: dict) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.put(
                f"{self._base_url}/webhooks/{webhook_id}",
                headers=self._headers,
                json=payload,
                timeout=15,
            )
        return self._raise_for_errors(response)

    # ------------------------------------------------------------------
    # Clientes (correspondem ao aluno no Asaas da escola)
    # ------------------------------------------------------------------

    async def create_customer(
        self,
        name: str,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        cpf_cnpj: Optional[str] = None,
    ) -> dict:
        """
        Cria o cliente no Asaas.
        Retorna o objeto completo (usar `response["id"]` como asaas_customer_id).
        """
        payload: dict[str, Any] = {"name": name}
        if email:
            payload["email"] = email
        if phone:
            payload["mobilePhone"] = phone
        if cpf_cnpj:
            payload["cpfCnpj"] = cpf_cnpj

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/customers",
                headers=self._headers,
                json=payload,
                timeout=15,
            )
        return self._raise_for_errors(response)

    async def update_customer(self, asaas_customer_id: str, **fields: Any) -> dict:
        """Atualiza campos do cliente (Asaas usa POST /customers/{id} para update)."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/customers/{asaas_customer_id}",
                headers=self._headers,
                json=fields,
                timeout=15,
            )
        return self._raise_for_errors(response)

    async def get_customer(self, asaas_customer_id: str) -> dict:
        """Busca dados do cliente no Asaas."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/customers/{asaas_customer_id}",
                headers=self._headers,
                timeout=10,
            )
        return self._raise_for_errors(response)

    # ------------------------------------------------------------------
    # Cobranças
    # ------------------------------------------------------------------

    async def create_payment(
        self,
        customer_id: str,
        billing_type: str,                    # "PIX", "BOLETO", "CREDIT_CARD"
        value: float,
        due_date: date,
        description: Optional[str] = None,
        external_reference: Optional[str] = None,  # invoice.id para rastreamento
        interest_rate: Optional[float] = None,     # juros mensais em % (ex: 1.0)
        fine_rate: Optional[float] = None,         # multa em % (ex: 2.0)
        discount_rate: Optional[float] = None,     # desconto antecipado em %
        discount_days: Optional[int] = None,       # dias antes do venc. para desconto
        split: Optional[list[dict]] = None,        # split de receita entre wallets
    ) -> dict:
        """
        Cria cobrança no Asaas.
        Retorna objeto com id, invoiceUrl, pixQrCode, pixCopiaECola, etc.
        """
        payload: dict[str, Any] = {
            "customer": customer_id,
            "billingType": billing_type,
            "value": round(value, 2),
            "dueDate": due_date.isoformat(),
        }
        if description:
            payload["description"] = description
        if external_reference:
            payload["externalReference"] = str(external_reference)
        if interest_rate is not None and interest_rate > 0:
            payload["interest"] = {"value": round(interest_rate, 2)}
        if fine_rate is not None and fine_rate > 0:
            payload["fine"] = {"value": round(fine_rate, 2)}
        if discount_rate is not None and discount_rate > 0 and discount_days is not None:
            payload["discount"] = {
                "value": round(discount_rate, 2),
                "dueDateLimitDays": discount_days,
                "type": "PERCENTAGE",
            }
        if split:
            payload["split"] = split

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/payments",
                headers=self._headers,
                json=payload,
                timeout=15,
            )
        return self._raise_for_errors(response)

    async def get_payment(self, asaas_payment_id: str) -> dict:
        """Busca dados de uma cobrança no Asaas."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/payments/{asaas_payment_id}",
                headers=self._headers,
                timeout=10,
            )
        return self._raise_for_errors(response)

    async def cancel_payment(self, asaas_payment_id: str) -> bool:
        """Cancela uma cobrança no Asaas. Retorna True se bem-sucedido."""
        async with httpx.AsyncClient() as client:
            response = await client.delete(
                f"{self._base_url}/payments/{asaas_payment_id}",
                headers=self._headers,
                timeout=10,
            )
        if response.status_code == 404:
            return False
        self._raise_for_errors(response)
        return True

    async def receive_in_cash(
        self, asaas_payment_id: str, payment_date: date, value: float
    ) -> dict:
        """Dá baixa manual na cobrança ("recebida em dinheiro"): o aluno pagou
        por fora (PIX direto etc.). Sem taxa do Asaas, para os lembretes e não
        avisa o aluno. O webhook PAYMENT_RECEIVED que volta cai no idempotente."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self._base_url}/payments/{asaas_payment_id}/receiveInCash",
                headers=self._headers,
                json={
                    "paymentDate": payment_date.isoformat(),
                    "value": round(value, 2),
                    "notifyCustomer": False,
                },
                timeout=15,
            )
        return self._raise_for_errors(response)

    async def get_pix_qrcode(self, asaas_payment_id: str) -> dict:
        """Busca QR Code PIX de uma cobrança."""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/payments/{asaas_payment_id}/pixQrCode",
                headers=self._headers,
                timeout=10,
            )
        return self._raise_for_errors(response)


# ---------------------------------------------------------------------------
# Split de receita da plataforma
# ---------------------------------------------------------------------------

def build_platform_split() -> list[dict]:
    """
    Retorna o payload de split para cobranças da plataforma (escola → plataforma).
    Usa ASAAS_WALLET_ID_OWNER2 e ASAAS_SPLIT_PERCENT_OWNER2 das settings.
    Retorna lista vazia se não configurado, e create_payment() simplesmente ignora.
    """
    wallet2 = settings.ASAAS_WALLET_ID_OWNER2
    pct2 = settings.ASAAS_SPLIT_PERCENT_OWNER2
    if not wallet2 or pct2 <= 0:
        return []
    return [{"walletId": wallet2, "percentualValue": round(pct2, 2)}]


# ---------------------------------------------------------------------------
# Factories
# ---------------------------------------------------------------------------

def _base_url_for_env(env: Optional[str]) -> str:
    """Mapeia o enum AsaasEnvironment para a URL base correta."""
    if env == "production":
        return ASAAS_BASE_URL_PRODUCTION
    # default fail-safe: sandbox (não compromete dinheiro real)
    return ASAAS_BASE_URL_SANDBOX


def asaas_for(tenant: "Tenant") -> AsaasClient:
    """
    Cria cliente para a conta Asaas de uma escola específica.

    Levanta AsaasNotConfiguredError em três casos (todos subclasses de AsaasError,
    então um único `except AsaasError` no caller cobre tudo):
      - escola ainda não conectou
      - chave armazenada não pode ser descriptografada (Fernet inválida ou rotação)

    A chave é descriptografada a cada chamada — não há cache em memória,
    pra garantir que reconectar com chave nova tenha efeito imediato.
    """
    if not tenant.asaas_api_key_enc:
        raise AsaasNotConfiguredError(
            "Esta escola ainda não conectou a conta Asaas. "
            "Vá em Configurações → Financeiro para conectar."
        )
    try:
        api_key = decrypt(tenant.asaas_api_key_enc)
    except CryptoError as exc:
        # Chave foi rotacionada ou ciphertext corrompido. UX: usuário precisa
        # reconectar. Re-raise como AsaasNotConfiguredError pra o caller tratar
        # uniformemente sem precisar conhecer detalhes de criptografia.
        raise AsaasNotConfiguredError(
            "Chave Asaas armazenada está corrompida ou ilegível. "
            "Desconecte e reconecte a conta em Configurações → Financeiro."
        ) from exc
    env = tenant.asaas_environment.value if tenant.asaas_environment else None
    return AsaasClient(api_key=api_key, base_url=_base_url_for_env(env))


def platform_asaas() -> AsaasClient:
    """
    Cliente da CONTA ASAAS DA PLATAFORMA — usado SOMENTE para cobrar escolas
    pela mensalidade do SaaS. Lê settings.ASAAS_API_KEY.
    """
    if not settings.ASAAS_API_KEY:
        raise AsaasNotConfiguredError(
            "ASAAS_API_KEY (chave da plataforma) não configurada."
        )
    return AsaasClient(api_key=settings.ASAAS_API_KEY, base_url=settings.ASAAS_BASE_URL)
