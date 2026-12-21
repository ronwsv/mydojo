"""
Cobrança recorrente da plataforma → escola.

Helpers usados pelo endpoint de upgrade (webhook) e pela task Celery que gera
as cobranças mensais. O dia de vencimento (1–28) é escolhido pelo cliente no
momento do upgrade e fica salvo em `Tenant.billing_day`.
"""
from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from sqlmodel import Session

    from app.models.tenant import Tenant
    from app.services.payment_gateway import AsaasClient

MISSING_DOCUMENT_MSG = (
    "Para assinar, cadastre o CPF ou CNPJ da escola em Configurações → "
    "Dados da escola e tente novamente."
)


def next_billing_after(now: datetime, billing_day: int) -> datetime:
    """Retorna a próxima ocorrência de `billing_day` estritamente após `now`.

    Se `now` for antes do dia escolhido neste mês, agenda neste mês. Caso
    contrário, agenda no próximo mês. Limitado a dia 28 para evitar problemas
    com fevereiro / meses curtos (validação feita no endpoint).
    """
    day = max(1, min(28, billing_day))
    year, month = now.year, now.month
    if now.day < day:
        return datetime(year, month, day)
    if month == 12:
        return datetime(year + 1, 1, day)
    return datetime(year, month + 1, day)


def tenant_document(tenant: "Tenant") -> Optional[str]:
    """CPF (11) ou CNPJ (14) da escola, só dígitos. None se ausente/incompleto.

    O Asaas recusa cobrança para cliente sem cpfCnpj. O campo no tenant se
    chama `cnpj`, mas professor autônomo cadastra o CPF nele.
    """
    digits = "".join(c for c in (tenant.cnpj or "") if c.isdigit())
    return digits if len(digits) in (11, 14) else None


async def ensure_platform_customer(
    client: "AsaasClient", tenant: "Tenant", document: str, session: "Session"
) -> str:
    """Garante o customer da escola no Asaas da plataforma, COM documento.

    Customers criados antes deste fix não têm cpfCnpj (o create não enviava)
    e toda cobrança neles é recusada — completa no Asaas antes de cobrar.
    """
    if not tenant.platform_asaas_customer_id:
        customer = await client.create_customer(
            name=tenant.name,
            email=tenant.contact_email,
            phone=tenant.phone,
            cpf_cnpj=document,
        )
        tenant.platform_asaas_customer_id = customer["id"]
        tenant.updated_at = datetime.utcnow()
        session.add(tenant)
        session.commit()
        return tenant.platform_asaas_customer_id

    existing = await client.get_customer(tenant.platform_asaas_customer_id)
    if not existing.get("cpfCnpj"):
        await client.update_customer(tenant.platform_asaas_customer_id, cpfCnpj=document)
    return tenant.platform_asaas_customer_id
