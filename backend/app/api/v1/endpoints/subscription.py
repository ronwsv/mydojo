"""
Módulo 22 — Assinatura / Upgrade de Plano

Endpoints:
  GET  /subscription/plans      — lista planos disponíveis com preços
  POST /subscription/upgrade    — inicia upgrade (cria PlatformPayment + cobrança Asaas)
  POST /subscription/webhooks/platform/{token}  — confirma pagamento via webhook Asaas

Fluxo de upgrade:
  1. Usuário escolhe plano na página /app/upgrade
  2. POST /subscription/upgrade → cria PlatformPayment (PENDING) + cobrança no Asaas da plataforma
  3. Retorna asaas_invoice_url para redirecionar o usuário
  4. Asaas confirma pagamento via webhook → status ACTIVE, limites ajustados
"""

import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status

from app.services.platform_billing import (
    MISSING_DOCUMENT_MSG,
    ensure_platform_customer,
    next_billing_after,
    tenant_document,
)
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.api.deps import CurrentUser, SessionDep
from app.core.config import settings
from app.models.platform import PlatformPayment, PlatformPaymentStatus
from app.models.tenant import PlanType, SubscriptionStatus, Tenant
from app.models.user import UserRole
from app.schemas.admin import PLAN_LIMITS, PLAN_NAMES, PLAN_PRICES, apply_plan_limits
from app.services.payment_gateway import AsaasError, build_platform_split, platform_asaas

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class PlanInfo(BaseModel):
    key: str
    name: str
    price: float
    max_students: int | None
    max_users: int | None


class UpgradeRequest(BaseModel):
    plan: PlanType
    billing_type: str = "PIX"   # PIX | BOLETO
    billing_day: int = 10       # Dia do mês (1–28) para cobranças recorrentes


class UpgradeResponse(BaseModel):
    platform_payment_id: int
    asaas_invoice_url: str | None
    plan: str
    amount: float


# ---------------------------------------------------------------------------
# Planos disponíveis
# ---------------------------------------------------------------------------

# PLAN_NAMES vem de schemas/admin.py (fonte única). Importado acima.

# Feature flag de estratégia comercial: só estes plan keys podem ser contratados
# via /upgrade. Tenants legados em outro plano continuam ativos e respeitam seus
# limites; relançar Profissional/Escola = adicionar a chave aqui + AVAILABLE_PLANS
# no frontend (routes/app/upgrade/+page.svelte). Defesa em profundidade: a UI
# também esconde os outros cards como "em breve".
AVAILABLE_PLAN_KEYS = {"basic"}


@router.get("/plans", response_model=list[PlanInfo])
def list_plans():
    """Lista os planos disponíveis com preços e limites."""
    return [
        PlanInfo(
            key=key,
            name=PLAN_NAMES[key],
            price=price,
            max_students=PLAN_LIMITS[key]["max_students"],
            max_users=PLAN_LIMITS[key]["max_users"],
        )
        for key, price in PLAN_PRICES.items()
    ]


# ---------------------------------------------------------------------------
# Iniciar upgrade
# ---------------------------------------------------------------------------

@router.post("/upgrade", response_model=UpgradeResponse)
async def upgrade_plan(
    body: UpgradeRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Inicia o upgrade do plano.
    Cria um PlatformPayment e uma cobrança no Asaas da plataforma.
    Retorna o link de pagamento para redirecionar o usuário.
    """
    # Billing é só do dono: contratar/alterar plano gera cobrança em nome da escola.
    if current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o dono da escola pode contratar ou alterar o plano.",
        )

    tenant = session.get(Tenant, current_user.tenant_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Escola não encontrada.")

    # Permite upgrade de TRIAL (mesmo que já expirado) e INACTIVE.
    # Tenants ACTIVE podem fazer upgrade de plano da mesma forma.
    # CANCELLED é bloqueado — requer contato com suporte.
    if tenant.subscription_status == SubscriptionStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conta cancelada. Entre em contato com o suporte.",
        )

    # Escolas isentas (modelo do sócio, parcerias) não passam pelo /upgrade
    # — qualquer cobrança aqui contradiz a isenção. Owner deve contatar o
    # super-admin se quiser mudar de modalidade.
    if tenant.billing_exempt:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta escola é isenta de cobrança. Entre em contato com o suporte.",
        )

    # Feature flag: bloqueia contratação de planos fora da oferta atual mesmo
    # que o key seja válido em PLAN_PRICES (ex.: alguém forçando standard/pro
    # via API). Necessário porque o /plans continua expondo os 3 para o roadmap
    # visual, mas só basic é contratável.
    if body.plan.value not in AVAILABLE_PLAN_KEYS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este plano não está disponível no momento.",
        )

    amount = PLAN_PRICES.get(body.plan.value)
    if amount is None:
        raise HTTPException(status_code=400, detail="Plano inválido.")

    if not (1 <= body.billing_day <= 28):
        raise HTTPException(status_code=400, detail="Dia de vencimento deve estar entre 1 e 28.")

    # Sem CPF/CNPJ o Asaas recusa a cobrança — barra antes de criar o PENDING
    # e diz ao usuário o que fazer, em vez do "não foi possível obter o link".
    document = tenant_document(tenant)
    if not document:
        raise HTTPException(status_code=400, detail=MISSING_DOCUMENT_MSG)

    # Persiste o dia escolhido; o webhook usa para calcular next_billing_date.
    if tenant.billing_day != body.billing_day:
        tenant.billing_day = body.billing_day
        session.add(tenant)
        session.commit()

    now = datetime.utcnow()
    reference_month = now.strftime("%Y-%m")

    # Idempotência (CRÍTICO — A06 race condition):
    # 1) SELECT FOR UPDATE bloqueia o row se já existe um PENDING desse mês.
    #    Dois cliques quase-simultâneos: o segundo espera o primeiro commitar.
    # 2) UNIQUE INDEX parcial em (tenant_id, reference_month) WHERE status='PENDING'
    #    (ver database.py) é o backstop — se um request escapar do FOR UPDATE
    #    (ex: conexões diferentes do pool), o INSERT explode com IntegrityError
    #    e nós devolvemos o PENDING existente.
    existing_stmt = (
        select(PlatformPayment)
        .where(
            PlatformPayment.tenant_id == tenant.id,
            PlatformPayment.reference_month == reference_month,
            PlatformPayment.status == PlatformPaymentStatus.PENDING,
        )
        .with_for_update()
    )
    existing = session.exec(existing_stmt).first()
    if existing and (existing.asaas_invoice_url or existing.asaas_payment_id):
        # Já tem cobrança no Asaas — devolve a mesma. Se tem payment_id mas não
        # tem URL, NÃO recria (geraria cobrança duplicada no Asaas).
        return UpgradeResponse(
            platform_payment_id=existing.id,
            asaas_invoice_url=existing.asaas_invoice_url,
            plan=existing.plan,
            amount=existing.amount,
        )

    if existing:
        # PENDING órfão: uma tentativa anterior falhou no Asaas (chave inválida,
        # gateway fora) antes de criar a cobrança. Reaproveita o registro e tenta
        # o Asaas de novo — sem isso o índice único de PENDING por mês travava a
        # escola sem link até o mês virar.
        platform_payment = existing
        platform_payment.amount = amount
        platform_payment.plan = body.plan.value
        platform_payment.updated_at = now
        session.add(platform_payment)
        session.commit()
        session.refresh(platform_payment)
    else:
        platform_payment = PlatformPayment(
            tenant_id=tenant.id,
            amount=amount,
            plan=body.plan.value,
            reference_month=reference_month,
            status=PlatformPaymentStatus.PENDING,
        )
        session.add(platform_payment)
    try:
        session.commit()
    except IntegrityError:
        # Race perdida — outro request criou o PENDING entre nosso SELECT e INSERT.
        # Faz rollback, busca o que existe e devolve idempotentemente.
        session.rollback()
        existing = session.exec(
            select(PlatformPayment).where(
                PlatformPayment.tenant_id == tenant.id,
                PlatformPayment.reference_month == reference_month,
                PlatformPayment.status == PlatformPaymentStatus.PENDING,
            )
        ).first()
        if existing:
            return UpgradeResponse(
                platform_payment_id=existing.id,
                asaas_invoice_url=existing.asaas_invoice_url,
                plan=existing.plan,
                amount=existing.amount,
            )
        # Caso bizarro: IntegrityError mas o registro sumiu. Devolve erro genérico.
        raise HTTPException(status_code=409, detail="Outro upgrade está em andamento. Tente novamente.")
    session.refresh(platform_payment)

    # Cria cobrança no Asaas da plataforma
    invoice_url: str | None = None
    try:
        client = platform_asaas()

        await ensure_platform_customer(client, tenant, document, session)

        from datetime import timedelta
        from app.core.timezone import today_sp
        due_date = today_sp() + timedelta(days=3)

        payment = await client.create_payment(
            customer_id=tenant.platform_asaas_customer_id,
            billing_type=body.billing_type,
            value=amount,
            due_date=due_date,
            description=f"Bazarof — Plano {PLAN_NAMES[body.plan.value]} ({reference_month})",
            external_reference=str(platform_payment.id),
            split=build_platform_split(),
        )

        invoice_url = payment.get("invoiceUrl") or payment.get("bankSlipUrl")
        platform_payment.asaas_payment_id = payment.get("id")
        platform_payment.asaas_invoice_url = invoice_url
        platform_payment.updated_at = now
        session.add(platform_payment)
        session.commit()

    except AsaasError as exc:
        logger.error("Asaas error no upgrade tenant_id=%d: %s", tenant.id, exc.message)
        # O PENDING fica órfão e é reaproveitado na próxima tentativa. Devolve o
        # motivo ao usuário em vez de 200 sem link (que virava erro genérico na UI).
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"O gateway de pagamento recusou a cobrança: {exc.message}",
        )

    return UpgradeResponse(
        platform_payment_id=platform_payment.id,
        asaas_invoice_url=invoice_url,
        plan=body.plan.value,
        amount=amount,
    )


# ---------------------------------------------------------------------------
# Webhook da plataforma — Asaas confirma pagamento
# ---------------------------------------------------------------------------

@router.post("/webhooks/platform/{token}", include_in_schema=False)
async def platform_webhook(token: str, request: Request, session: SessionDep):
    """
    Webhook Asaas para cobranças da PLATAFORMA (escola → plataforma).
    Token simples: settings.ASAAS_PLATFORM_WEBHOOK_TOKEN.
    """
    expected = getattr(settings, "ASAAS_PLATFORM_WEBHOOK_TOKEN", "")
    if not expected or token != expected:
        raise HTTPException(status_code=403, detail="Token inválido.")

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Payload inválido.")

    event = body.get("event", "")
    payment_data = body.get("payment", {})
    external_ref = payment_data.get("externalReference")
    asaas_payment_id = payment_data.get("id")

    if not external_ref:
        return {"ok": True}

    try:
        pp_id = int(external_ref)
    except (ValueError, TypeError):
        return {"ok": True}

    platform_payment = session.get(PlatformPayment, pp_id)
    if not platform_payment:
        return {"ok": True}

    now = datetime.utcnow()

    if event == "PAYMENT_RECEIVED":
        platform_payment.status = PlatformPaymentStatus.CONFIRMED
        platform_payment.paid_at = now
        platform_payment.asaas_payment_id = asaas_payment_id
        platform_payment.updated_at = now
        session.add(platform_payment)

        tenant = session.get(Tenant, platform_payment.tenant_id)
        if tenant and tenant.billing_exempt:
            # Pagamento legado (anterior à isenção) ou bug de roteamento
            # chegando para escola isenta. Marca o PlatformPayment como
            # confirmed (já feito acima) mas NÃO muta o tenant — caso contrário
            # a isenção é desfeita silenciosamente: status volta a ACTIVE,
            # next_billing_date avança, e o cron volta a cobrar.
            logger.warning(
                "subscription.webhook: PAYMENT_RECEIVED para tenant_id=%s isento — "
                "PlatformPayment confirmado, mas tenant.next_billing_date/plan/status NÃO mutados.",
                tenant.id,
            )
            session.commit()
            return {"ok": True}
        if tenant:
            tenant.subscription_status = SubscriptionStatus.ACTIVE
            # Edge case detectado na auditoria: PlatformPayment criado ANTES da
            # restrição AVAILABLE_PLAN_KEYS (ex.: 'standard' pendente em PIX
            # demorando dias pra confirmar) ainda chega aqui. Não dá pra
            # cancelar — o usuário pagou. Honramos o plano contratado, mas
            # logamos pra investigar se for um caso novo (post-deploy).
            if platform_payment.plan not in AVAILABLE_PLAN_KEYS:
                logger.warning(
                    "subscription.webhook: ativando plan=%s (fora de AVAILABLE_PLAN_KEYS) "
                    "para tenant_id=%s — pagamento confirmado pelo Asaas, plano honrado "
                    "(provável PlatformPayment legado pré-restrição).",
                    platform_payment.plan, tenant.id,
                )
            tenant.plan = PlanType(platform_payment.plan)
            apply_plan_limits(tenant, platform_payment.plan)
            tenant.last_payment_at = now
            tenant.last_payment_status = "confirmed"
            tenant.next_billing_date = next_billing_after(now, tenant.billing_day or 10)
            tenant.updated_at = now
            session.add(tenant)

        session.commit()

    elif event in ("PAYMENT_DELETED", "PAYMENT_REFUNDED"):
        platform_payment.status = PlatformPaymentStatus.REFUNDED
        platform_payment.updated_at = now
        session.add(platform_payment)
        session.commit()

    return {"ok": True}
