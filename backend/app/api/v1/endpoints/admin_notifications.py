"""
Módulo 20 — Templates Globais de Notificação (Super-Admin)

O super-admin gerencia templates padrão que valem para TODOS os tenants.
Armazenados com tenant_id = NULL (sentinela global).
O notification_service lê: config do tenant → fallback para global (tenant_id IS NULL).

Rotas:
  GET   /admin/notification-templates            → lista todos os templates globais
  PATCH /admin/notification-templates/{type}     → salva template global
  POST  /admin/notification-templates/{type}/test-email     → teste de envio
  POST  /admin/notification-templates/{type}/test-whatsapp  → teste WhatsApp
  GET   /admin/notification-logs                 → logs paginados (cross-tenant)
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
import re

from pydantic import BaseModel, EmailStr, field_validator
from sqlmodel import select

from app.api.deps import CurrentSuperadmin, SessionDep
from app.models.notification import (
    NotificationChannel,
    NotificationLog,
    NotificationStatus,
    NotificationTemplate,
    TenantNotificationConfig,
)
from app.schemas.notifications import PlatformBroadcastRequest
from app.services.notification_service import get_or_create_global_config
from app.services.notifications import _base_layout, email_service
from app.services.waha import waha_service

router = APIRouter()

# ---------------------------------------------------------------------------
# Metadados de cada template (variáveis, labels, ícones)
# ---------------------------------------------------------------------------

_TEMPLATE_META = {
    NotificationTemplate.WELCOME: {
        "label": "Boas-vindas ao aluno",
        "description": "Enviado quando um novo aluno é cadastrado na escola.",
        "icon": "👋",
        "color": "indigo",
        "variables": [
            {"key": "nome_aluno",  "desc": "Nome completo do aluno"},
            {"key": "escola",      "desc": "Nome da escola"},
        ],
        "default_email_subject": "Bem-vindo(a) a {escola}! 🎉",
        "default_whatsapp_text": "Olá, {nome_aluno}! 👋\n\nSeja bem-vindo(a) à *{escola}*!\n\nEstamos muito felizes em ter você conosco. Em breve seu professor entrará em contato com as informações das primeiras aulas.\n\nQualquer dúvida é só chamar!",
    },
    NotificationTemplate.LESSON_REMINDER: {
        "label": "Lembrete de aula",
        "description": "Enviado automaticamente ~24h antes da aula agendada.",
        "icon": "📅",
        "color": "blue",
        "variables": [
            {"key": "nome_aluno",  "desc": "Nome completo do aluno"},
            {"key": "escola",      "desc": "Nome da escola"},
            {"key": "data_aula",   "desc": "Data e hora da aula (ex: 05/05/2025 às 19:00)"},
            {"key": "duracao",     "desc": "Duração em minutos"},
            {"key": "tipo_aula",   "desc": "Tipo da aula (Online, Presencial, etc.)"},
            {"key": "link_aula",   "desc": "Link da reunião (se online)"},
        ],
        "default_email_subject": "Lembrete: sua aula é amanhã, {nome_aluno}!",
        "default_whatsapp_text": "Olá, {nome_aluno}! 📅\n\nLembrete da sua aula em *{escola}*:\n\n📌 *{data_aula}*\n⏱ {duracao} minutos — {tipo_aula}\n\nAté lá! 😊",
    },
    NotificationTemplate.INVOICE: {
        "label": "Cobrança disponível",
        "description": "Enviado quando uma cobrança é gerada ou enviada manualmente.",
        "icon": "💳",
        "color": "amber",
        "variables": [
            {"key": "nome_aluno",     "desc": "Nome completo do aluno"},
            {"key": "escola",         "desc": "Nome da escola"},
            {"key": "valor",          "desc": "Valor da cobrança (ex: R$ 480,00)"},
            {"key": "vencimento",     "desc": "Data de vencimento (ex: 05/05/2025)"},
            {"key": "mes_referencia", "desc": "Mês de referência (ex: Mai/25)"},
        ],
        "default_email_subject": "[{escola}] Cobrança de {mes_referencia} — {nome_aluno}",
        "default_whatsapp_text": "Olá, {nome_aluno}! 💳\n\nSua cobrança em *{escola}* está disponível:\n\n💰 *{valor}*\n📅 Vencimento: {vencimento}\n📆 Referência: {mes_referencia}\n\nQualquer dúvida fale com seu professor.",
    },
    NotificationTemplate.INVOICE_REMINDER: {
        "label": "Lembrete de pagamento em atraso",
        "description": "Enviado para cobranças vencidas e não pagas.",
        "icon": "⚠️",
        "color": "red",
        "variables": [
            {"key": "nome_aluno",  "desc": "Nome completo do aluno"},
            {"key": "escola",      "desc": "Nome da escola"},
            {"key": "valor",       "desc": "Valor da cobrança"},
            {"key": "vencimento",  "desc": "Data de vencimento"},
            {"key": "dias_atraso", "desc": "Quantidade de dias em atraso"},
        ],
        "default_email_subject": "[{escola}] Pagamento em atraso — {nome_aluno}",
        "default_whatsapp_text": "Olá, {nome_aluno}! ⚠️\n\nIdentificamos que sua mensalidade em *{escola}* está em atraso:\n\n💰 *{valor}*\n📅 Venceu em: {vencimento} ({dias_atraso} dias)\n\nPor favor, regularize para não interromper suas aulas. Entre em contato para mais informações.",
    },
    NotificationTemplate.PAYMENT_CONFIRMATION: {
        "label": "Confirmação de pagamento",
        "description": "Enviado quando um pagamento é confirmado.",
        "icon": "✅",
        "color": "green",
        "variables": [
            {"key": "nome_aluno",     "desc": "Nome completo do aluno"},
            {"key": "escola",         "desc": "Nome da escola"},
            {"key": "valor",          "desc": "Valor pago"},
            {"key": "data_pagamento", "desc": "Data e hora do pagamento"},
        ],
        "default_email_subject": "[{escola}] Pagamento confirmado ✓",
        "default_whatsapp_text": "Olá, {nome_aluno}! ✅\n\nSeu pagamento em *{escola}* foi confirmado:\n\n💰 *{valor}* recebido em {data_pagamento}\n\nObrigado! Suas aulas continuam garantidas. 🎉",
    },
    NotificationTemplate.CONTRACT_RENEWAL: {
        "label": "Renovação de contrato",
        "description": "Enviado quando um contrato está próximo do vencimento.",
        "icon": "📋",
        "color": "purple",
        "variables": [
            {"key": "nome_aluno",      "desc": "Nome completo do aluno"},
            {"key": "escola",          "desc": "Nome da escola"},
            {"key": "titulo_contrato", "desc": "Título do contrato"},
            {"key": "vencimento",      "desc": "Data de vencimento do contrato"},
            {"key": "dias_restantes",  "desc": "Dias até o vencimento"},
        ],
        "default_email_subject": "[{escola}] Seu contrato vence em {dias_restantes} dia(s)",
        "default_whatsapp_text": "Olá, {nome_aluno}! 📋\n\nSeu contrato *{titulo_contrato}* em *{escola}* está próximo do vencimento:\n\n📅 Vence em: {vencimento} ({dias_restantes} dias)\n\nEntre em contato com seu professor para renovar e continuar suas aulas sem interrupção.",
    },
    NotificationTemplate.TRIAL_EXPIRING: {
        "label": "Trial expirando",
        "description": "Enviado para o proprietário da escola quando o período de teste está próximo do fim.",
        "icon": "⏳",
        "color": "orange",
        "variables": [
            {"key": "nome_usuario",   "desc": "Nome do proprietário da escola"},
            {"key": "escola",         "desc": "Nome da escola"},
            {"key": "dias_restantes", "desc": "Dias restantes no trial"},
            {"key": "data_expiracao", "desc": "Data de expiração do trial"},
        ],
        "default_email_subject": "[Bazarof] Seu período de teste expira em {dias_restantes} dia(s)",
        "default_whatsapp_text": "Olá, {nome_usuario}! ⏳\n\nSeu período de teste da *{escola}* no Bazarof expira em *{dias_restantes} dia(s)* ({data_expiracao}).\n\nFaça upgrade para continuar usando sem interrupção. Acesse o painel para escolher seu plano.",
    },
    NotificationTemplate.CONTRACT_SIGNATURE_REQUEST: {
        "label": "Solicitação de assinatura",
        "description": "Enviado ao aluno com o link DocuSeal para assinar o contrato.",
        "icon": "✍️",
        "color": "blue",
        "variables": [
            {"key": "nome_aluno",      "desc": "Nome completo do aluno"},
            {"key": "escola",          "desc": "Nome da escola"},
            {"key": "titulo_contrato", "desc": "Título do contrato"},
            {"key": "link_assinatura", "desc": "Link DocuSeal para assinar"},
        ],
        "default_email_subject": "[{escola}] Assine seu contrato: {titulo_contrato}",
        "default_whatsapp_text": "Olá, {nome_aluno}! ✍️\n\nVocê tem um contrato pra assinar em *{escola}*:\n\n📋 *{titulo_contrato}*\n\nAssine pelo link: {link_assinatura}\n\nQualquer dúvida fale com seu professor.",
    },
    NotificationTemplate.PLATFORM_PAYMENT_FAILED: {
        "label": "Pagamento Bazarof em atraso",
        "description": "Enviado ao proprietário da escola quando a mensalidade Bazarof vence sem pagamento.",
        "icon": "🚨",
        "color": "red",
        "variables": [
            {"key": "nome_escola", "desc": "Nome da escola"},
            {"key": "valor",       "desc": "Valor da mensalidade"},
            {"key": "vencimento",  "desc": "Data de vencimento"},
            {"key": "link_fatura", "desc": "Link Asaas para renegociar/pagar"},
        ],
        "default_email_subject": "[Bazarof] Sua mensalidade está em atraso",
        "default_whatsapp_text": "",
    },
    NotificationTemplate.PLATFORM_WELCOME: {
        "label": "Boas-vindas Bazarof",
        "description": "Enviado ao proprietário da escola após verificar o e-mail no cadastro.",
        "icon": "🎉",
        "color": "indigo",
        "variables": [
            {"key": "nome_owner",    "desc": "Nome do proprietário da escola"},
            {"key": "nome_escola",   "desc": "Nome da escola"},
            {"key": "link_painel",   "desc": "URL do painel da escola"},
            {"key": "email_suporte", "desc": "E-mail de suporte Bazarof"},
        ],
        "default_email_subject": "[Bazarof] Bem-vindo(a) à plataforma 🎉",
        "default_whatsapp_text": "",
    },
}


def _get_global(event_type: NotificationTemplate, session) -> TenantNotificationConfig:
    return get_or_create_global_config(event_type, session, defaults=_TEMPLATE_META[event_type])


# ---------------------------------------------------------------------------
# Schemas de request/response
# ---------------------------------------------------------------------------

class GlobalTemplateRead(BaseModel):
    event_type: str
    label: str
    description: str
    icon: str
    color: str
    variables: list[dict]
    email_enabled: bool
    whatsapp_enabled: bool
    custom_email_subject: Optional[str]
    custom_email_html: Optional[str]
    custom_whatsapp_text: Optional[str]
    updated_at: datetime

    model_config = {"from_attributes": True}


class GlobalTemplateUpdate(BaseModel):
    email_enabled: Optional[bool] = None
    whatsapp_enabled: Optional[bool] = None
    custom_email_subject: Optional[str] = None
    custom_email_html: Optional[str] = None
    custom_whatsapp_text: Optional[str] = None


class TemplateTestRequest(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        digits = re.sub(r"\D", "", v)
        if not (10 <= len(digits) <= 15):
            raise ValueError("Telefone deve ter entre 10 e 15 dígitos.")
        return digits


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/notification-templates", response_model=list[GlobalTemplateRead])
def list_global_templates(_: CurrentSuperadmin, session: SessionDep):
    result = []
    # Itera só sobre templates com metadados. Comunicados/broadcast
    # (ANNOUNCEMENT, PLATFORM_BROADCAST) são mensagem livre, não templates
    # configuráveis — não têm entrada em _TEMPLATE_META e não aparecem aqui.
    for event_type in _TEMPLATE_META:
        cfg = _get_global(event_type, session)
        meta = _TEMPLATE_META[event_type]
        result.append(GlobalTemplateRead(
            event_type=cfg.event_type,
            label=meta["label"],
            description=meta["description"],
            icon=meta["icon"],
            color=meta["color"],
            variables=meta["variables"],
            email_enabled=cfg.email_enabled,
            whatsapp_enabled=cfg.whatsapp_enabled,
            custom_email_subject=cfg.custom_email_subject or meta["default_email_subject"],
            custom_email_html=cfg.custom_email_html,
            custom_whatsapp_text=cfg.custom_whatsapp_text or meta["default_whatsapp_text"],
            updated_at=cfg.updated_at,
        ))
    return result


@router.patch("/notification-templates/{event_type}", response_model=GlobalTemplateRead)
def update_global_template(
    event_type: NotificationTemplate,
    body: GlobalTemplateUpdate,
    _: CurrentSuperadmin,
    session: SessionDep,
):
    cfg = _get_global(event_type, session)
    meta = _TEMPLATE_META[event_type]

    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(cfg, k, v)
    cfg.updated_at = datetime.utcnow()
    session.add(cfg)
    session.commit()
    session.refresh(cfg)

    return GlobalTemplateRead(
        event_type=cfg.event_type,
        label=meta["label"],
        description=meta["description"],
        icon=meta["icon"],
        color=meta["color"],
        variables=meta["variables"],
        email_enabled=cfg.email_enabled,
        whatsapp_enabled=cfg.whatsapp_enabled,
        custom_email_subject=cfg.custom_email_subject or meta["default_email_subject"],
        custom_email_html=cfg.custom_email_html,
        custom_whatsapp_text=cfg.custom_whatsapp_text or meta["default_whatsapp_text"],
        updated_at=cfg.updated_at,
    )


@router.post("/notification-templates/{event_type}/test-email")
def test_global_template_email(
    event_type: NotificationTemplate,
    body: TemplateTestRequest,
    _: CurrentSuperadmin,
    session: SessionDep,
):
    if not body.email:
        raise HTTPException(status_code=422, detail="Campo 'email' obrigatório.")

    cfg = _get_global(event_type, session)
    meta = _TEMPLATE_META[event_type]

    subject = cfg.custom_email_subject or meta["default_email_subject"]
    # Substitui variáveis de exemplo
    sample_vars = _sample_vars(event_type)
    subject = _sub(subject, sample_vars)

    if cfg.custom_email_html:
        html = _sub(cfg.custom_email_html, sample_vars)
    else:
        html = _build_default_html(event_type, sample_vars)

    ok, error = email_service.send_raw(to=body.email, subject=subject, html=html)
    if not ok:
        raise HTTPException(status_code=502, detail=f"Falha ao enviar: {error}")
    return {"sent": True, "to": body.email}


@router.post("/notification-templates/{event_type}/test-whatsapp")
def test_global_template_whatsapp(
    event_type: NotificationTemplate,
    body: TemplateTestRequest,
    _: CurrentSuperadmin,
    session: SessionDep,
):
    if not body.phone:
        raise HTTPException(status_code=422, detail="Campo 'phone' obrigatório.")

    cfg = _get_global(event_type, session)
    meta = _TEMPLATE_META[event_type]

    text = cfg.custom_whatsapp_text or meta["default_whatsapp_text"]
    sample_vars = _sample_vars(event_type)
    text = _sub(text, sample_vars)

    ok, error = waha_service.send_raw(to=body.phone, text=text)
    if not ok:
        raise HTTPException(status_code=502, detail=f"Falha ao enviar: {error}")
    return {"sent": True, "to": body.phone}


@router.get("/notification-logs")
def list_global_notification_logs(
    _: CurrentSuperadmin,
    session: SessionDep,
    template: Optional[NotificationTemplate] = Query(default=None),
    channel: Optional[NotificationChannel] = Query(default=None),
    only_failed: bool = Query(default=False),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    query = select(NotificationLog)
    if template:
        query = query.where(NotificationLog.template == template)
    if channel:
        query = query.where(NotificationLog.channel == channel)
    if only_failed:
        query = query.where(NotificationLog.status == NotificationStatus.FAILED)
    # Busca limit+1 para saber se há próxima página
    query = query.order_by(NotificationLog.sent_at.desc()).offset(skip).limit(limit + 1)
    rows = session.exec(query).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    from app.models.tenant import Tenant
    tenant_cache: dict[int, str] = {}
    result = []
    for row in rows:
        if row.tenant_id not in tenant_cache:
            t = session.get(Tenant, row.tenant_id)
            tenant_cache[row.tenant_id] = t.name if t else f"Tenant #{row.tenant_id}"
        result.append({
            "id": row.id,
            "tenant_id": row.tenant_id,
            "tenant_name": tenant_cache[row.tenant_id],
            "channel": row.channel,
            "template": row.template,
            "recipient_email": row.recipient_email,
            "recipient_phone": row.recipient_phone,
            "status": row.status,
            "error_detail": row.error_detail,
            "sent_at": row.sent_at.isoformat(),
        })
    return {"items": result, "has_more": has_more}


# ---------------------------------------------------------------------------
# Comunicado / broadcast — plataforma → todas as escolas ativas
# ---------------------------------------------------------------------------

@router.post("/notification-broadcast", status_code=status.HTTP_202_ACCEPTED)
def send_platform_broadcast(
    body: PlatformBroadcastRequest,
    _: CurrentSuperadmin,
    session: SessionDep,
):
    """Dispara um comunicado do super-admin a todas as escolas ativas.

    Processado em background (Celery) porque pode ter muitos destinatários e o
    WhatsApp é lento. Retorna 202 com a contagem estimada de escolas ativas.
    """
    from app.models.tenant import Tenant
    from app.worker.tasks import broadcast_platform_announcement

    channels = [c.value for c in body.channels]
    estimated = len(session.exec(select(Tenant).where(Tenant.is_active == True)).all())  # noqa: E712
    broadcast_platform_announcement.delay(body.subject, body.body, channels, None)
    return {"queued": True, "estimated_recipients": estimated}


# ---------------------------------------------------------------------------
# Helpers internos de substituição e HTML padrão
# ---------------------------------------------------------------------------

def _sub(text: str, vars: dict) -> str:
    try:
        return text.format_map(vars)
    except (KeyError, ValueError):
        return text


def _sample_vars(event_type: NotificationTemplate) -> dict:
    base = {"nome_aluno": "Maria Silva", "escola": "Escola Demo"}
    extras = {
        NotificationTemplate.LESSON_REMINDER: {
            "data_aula": "07/05/2025 às 19:00", "duracao": "60", "tipo_aula": "Online", "link_aula": "https://meet.google.com/exemplo",
        },
        NotificationTemplate.INVOICE: {
            "valor": "R$ 480,00", "vencimento": "10/05/2025", "mes_referencia": "Mai/25",
        },
        NotificationTemplate.INVOICE_REMINDER: {
            "valor": "R$ 480,00", "vencimento": "10/05/2025", "dias_atraso": "5",
        },
        NotificationTemplate.PAYMENT_CONFIRMATION: {
            "valor": "R$ 480,00", "data_pagamento": "07/05/2025 às 14:32",
        },
        NotificationTemplate.CONTRACT_RENEWAL: {
            "titulo_contrato": "Inglês — Mensal", "vencimento": "31/05/2025", "dias_restantes": "15",
        },
        NotificationTemplate.TRIAL_EXPIRING: {
            "nome_usuario": "Maria Silva", "escola": "Escola Demo",
            "dias_restantes": "3", "data_expiracao": "16/05/2025",
        },
    }
    vars = {**base, **extras.get(event_type, {})}
    # TRIAL_EXPIRING usa nome_usuario em vez de nome_aluno
    if event_type == NotificationTemplate.TRIAL_EXPIRING:
        vars.pop("nome_aluno", None)
    return vars


def _build_default_html(event_type: NotificationTemplate, vars: dict) -> str:
    meta = _TEMPLATE_META[event_type]
    label = meta["label"]
    var_rows = "".join(
        "<tr><td style='padding:8px 0;color:#6b7280;width:160px;'>{desc}</td>"
        "<td style='padding:8px 0;color:#111827;font-weight:500;'>{val}</td></tr>".format(
            desc=v["desc"], val=vars.get(v["key"], "{" + v["key"] + "}")
        )
        for v in meta["variables"]
        if v["key"] in vars
    )
    nome = vars.get('nome_aluno') or vars.get('nome_usuario', '{nome}')
    content = f"""
    <h2 style="margin:0 0 16px;color:#111827;">{meta['icon']} {label}</h2>
    <p style="color:#374151;line-height:1.6;">Olá, <strong>{nome}</strong>!</p>
    <table style="width:100%;border-collapse:collapse;margin:16px 0;">{var_rows}</table>
    <p style="color:#6b7280;font-size:13px;margin-top:24px;">— {vars.get('escola', '{escola}')}</p>"""
    return _base_layout(content, vars.get("escola", "Bazarof"))
