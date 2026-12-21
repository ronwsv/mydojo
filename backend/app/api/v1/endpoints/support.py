"""
Suporte interno — tickets abertos por usuários autenticados (OWNER/ADMIN/TEACHER/
ACCOUNTANT) com destino ao time da plataforma.

Fluxo:
  - Usuário abre via POST /support/tickets → grava no banco + envia email para SUPPORT_EMAIL
  - Usuário vê seus próprios tickets via GET /support/tickets/mine
  - Super-admin vê todos via GET /admin/support/tickets
  - Super-admin resolve via PATCH /admin/support/tickets/{id}/resolve
"""

import html as html_lib
import json
import logging
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile, status
from sqlmodel import select

from app.api.deps import CurrentSuperadmin, CurrentUser, SessionDep
from app.core.config import settings
from app.core.upload import validate_upload
from app.models.support import SupportTicket, TicketCategory, TicketStatus
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.support import SupportTicketCreate, SupportTicketRead, TicketStatusUpdate
from app.services.notifications import FOOTER_INTERNAL, FOOTER_SUPPORT, _base_layout, email_service

logger = logging.getLogger(__name__)
router = APIRouter()


_CATEGORY_LABELS = {
    TicketCategory.BUG: "Bug",
    TicketCategory.SUGGESTION: "Sugestão",
    TicketCategory.HELP: "Dúvida",
    TicketCategory.OTHER: "Outro",
}

# Upload de imagens dos tickets — mesmo padrão de site_content.upload_image.
_UPLOADS_DIR = Path("/app/uploads")
_ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
_IMAGE_EXT_MAP = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB por imagem
_MAX_IMAGES_PER_TICKET = 3


def _serialize_image_urls(urls: list[str]) -> Optional[str]:
    """Serializa lista de URLs para coluna TEXT. None quando vazia (poupa espaço)."""
    return json.dumps(urls) if urls else None


def _deserialize_image_urls(raw: Optional[str]) -> list[str]:
    """Carrega lista de URLs da coluna TEXT. Tolerante a None / payload corrompido."""
    if not raw:
        return []
    try:
        loaded = json.loads(raw)
        if isinstance(loaded, list):
            return [str(u) for u in loaded if isinstance(u, str)]
    except (ValueError, TypeError):
        logger.warning("image_urls com JSON inválido: %r", raw[:100])
    return []


def _enrich(session, ticket: SupportTicket) -> SupportTicketRead:
    user = session.get(User, ticket.created_by)
    tenant = session.get(Tenant, ticket.tenant_id) if ticket.tenant_id else None
    return SupportTicketRead(
        id=ticket.id,
        tenant_id=ticket.tenant_id,
        tenant_name=tenant.name if tenant else None,
        created_by=ticket.created_by,
        created_by_name=user.full_name if user else None,
        created_by_email=user.email if user else None,
        category=ticket.category,
        subject=ticket.subject,
        message=ticket.message,
        status=ticket.status,
        image_urls=_deserialize_image_urls(ticket.image_urls),
        created_at=ticket.created_at,
        resolved_at=ticket.resolved_at,
    )


def _dispatch_email(ticket: SupportTicket, user: User, tenant: Optional[Tenant]) -> None:
    """Best-effort: envia o ticket para SUPPORT_EMAIL. Erros viram warning."""
    if not settings.SUPPORT_EMAIL:
        logger.warning("SUPPORT_EMAIL vazio — ticket %d gravado mas não enviado.", ticket.id)
        return

    tenant_name = tenant.name if tenant else "Plataforma (sem tenant)"
    category_label = _CATEGORY_LABELS.get(ticket.category, ticket.category.value)
    # Escape para evitar HTML injection no cliente de email
    e_tenant = html_lib.escape(tenant_name)
    e_user_name = html_lib.escape(user.full_name or "—")
    e_user_email = html_lib.escape(user.email or "—")
    e_subject = html_lib.escape(ticket.subject)
    e_message = html_lib.escape(ticket.message or "").replace("\n", "<br>")

    # Anexos de imagem — linkadas (não embedded) pra não estourar tamanho do email.
    image_urls = _deserialize_image_urls(ticket.image_urls)
    images_block = ""
    if image_urls:
        thumbs = "".join(
            f'<a href="{html_lib.escape(u, quote=True)}" target="_blank" style="display:inline-block;margin:4px">'
            f'<img src="{html_lib.escape(u, quote=True)}" alt="Anexo" '
            f'style="max-width:220px;max-height:160px;border-radius:8px;border:1px solid #e5e7eb">'
            f'</a>'
            for u in image_urls
        )
        images_block = (
            '<div style="margin-top:16px"><p style="font-size:13px;color:#6b7280;margin:0 0 8px">'
            f'Anexos ({len(image_urls)}):</p>'
            f'<div>{thumbs}</div></div>'
        )

    content = f"""
      <h2 style="margin:0 0 16px;color:#111827">Novo ticket de suporte #{ticket.id}</h2>
      <table style="width:100%;border-collapse:collapse;font-size:14px;margin-bottom:20px">
        <tr><td style="padding:6px 0;color:#6b7280">Categoria</td><td style="padding:6px 0"><strong>{category_label}</strong></td></tr>
        <tr><td style="padding:6px 0;color:#6b7280">Escola</td><td style="padding:6px 0">{e_tenant}</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280">De</td><td style="padding:6px 0">{e_user_name} &lt;{e_user_email}&gt;</td></tr>
        <tr><td style="padding:6px 0;color:#6b7280">Assunto</td><td style="padding:6px 0"><strong>{e_subject}</strong></td></tr>
      </table>
      <div style="background:#f9fafb;border-radius:8px;padding:16px;font-size:14px;line-height:1.6;color:#374151">
        {e_message}
      </div>
      {images_block}
      <p style="margin-top:20px;font-size:12px;color:#9ca3af">Responda diretamente a este email para {e_user_email}.</p>
    """
    html = _base_layout(content, tenant_name, footer=FOOTER_INTERNAL)
    subject = f"[Suporte #{ticket.id}] {category_label}: {ticket.subject}"
    try:
        ok, err = email_service.send_raw(to=settings.SUPPORT_EMAIL, subject=subject, html=html)
        if not ok:
            logger.warning("Falha ao enviar email do ticket %d: %s", ticket.id, err)
    except Exception as exc:
        logger.warning("Exceção ao enviar email do ticket %d: %s", ticket.id, exc)


# ---------------------------------------------------------------------------
# Usuário autenticado
# ---------------------------------------------------------------------------

@router.post("/tickets", response_model=SupportTicketRead, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: SupportTicketCreate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Cria um novo ticket de suporte e dispara email best-effort para a plataforma."""
    # Sanitiza/dedup URLs e aplica o limite de imagens (defesa em profundidade ao max_length do schema).
    image_urls = [u for u in payload.image_urls if isinstance(u, str) and u.strip()][:_MAX_IMAGES_PER_TICKET]

    ticket = SupportTicket(
        tenant_id=current_user.tenant_id,
        created_by=current_user.id,
        category=payload.category,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status=TicketStatus.OPEN,
        image_urls=_serialize_image_urls(image_urls),
    )
    session.add(ticket)
    session.commit()
    session.refresh(ticket)

    tenant = session.get(Tenant, current_user.tenant_id) if current_user.tenant_id else None
    _dispatch_email(ticket, current_user, tenant)

    return _enrich(session, ticket)


@router.post("/tickets/upload-image")
async def upload_ticket_image(
    request: Request,
    current_user: CurrentUser,
    file: UploadFile = File(...),
):
    """Upload de print/screenshot para anexar em um ticket. Retorna {url}.

    Aceita PNG/JPG/WebP até 5 MB. O cliente deve chamar este endpoint para cada
    imagem ANTES de submeter o ticket, juntando as URLs em SupportTicketCreate.image_urls.
    """
    # Defesa em profundidade: valida magic bytes, não apenas o Content-Type
    # declarado pelo cliente (que é falsificável). Atacante mandando .exe
    # com header "image/jpeg" é rejeitado com 400 aqui. Usa o MIME detectado
    # pra extensão — não confia no header do cliente.
    data, detected_mime = await validate_upload(file, _ALLOWED_IMAGE_TYPES, _MAX_IMAGE_SIZE)
    ext = _IMAGE_EXT_MAP[detected_mime]
    filename = f"support-{uuid.uuid4().hex}.{ext}"

    _UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    (_UPLOADS_DIR / filename).write_bytes(data)

    base = settings.PUBLIC_API_URL.rstrip("/") if settings.PUBLIC_API_URL else str(request.base_url).rstrip("/")
    return {"url": f"{base}/uploads/{filename}"}


@router.get("/tickets/mine", response_model=list[SupportTicketRead])
def list_my_tickets(
    current_user: CurrentUser,
    session: SessionDep,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    """Lista os tickets abertos pelo próprio usuário, mais recentes primeiro."""
    stmt = (
        select(SupportTicket)
        .where(SupportTicket.created_by == current_user.id)
        .order_by(SupportTicket.created_at.desc())
        .offset(skip)
        .limit(limit)
    )
    tickets = session.exec(stmt).all()
    return [_enrich(session, t) for t in tickets]


# ---------------------------------------------------------------------------
# Super-admin
# ---------------------------------------------------------------------------

@router.get("/admin/tickets", response_model=list[SupportTicketRead])
def list_all_tickets(
    current_user: CurrentSuperadmin,
    session: SessionDep,
    status_filter: Optional[TicketStatus] = Query(default=None, alias="status"),
    category: Optional[TicketCategory] = None,
    tenant_id: Optional[int] = None,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    """Lista TODOS os tickets (super-admin). Filtros opcionais por status/categoria/tenant."""
    stmt = select(SupportTicket)
    if status_filter is not None:
        stmt = stmt.where(SupportTicket.status == status_filter)
    if category is not None:
        stmt = stmt.where(SupportTicket.category == category)
    if tenant_id is not None:
        stmt = stmt.where(SupportTicket.tenant_id == tenant_id)
    stmt = stmt.order_by(SupportTicket.created_at.desc()).offset(skip).limit(limit)
    tickets = session.exec(stmt).all()
    return [_enrich(session, t) for t in tickets]


@router.patch("/admin/tickets/{ticket_id}/resolve", response_model=SupportTicketRead)
def resolve_ticket(
    ticket_id: int,
    current_user: CurrentSuperadmin,
    session: SessionDep,
):
    """Marca o ticket como resolvido (compat)."""
    ticket = session.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket não encontrado.")
    if ticket.status == TicketStatus.RESOLVED:
        return _enrich(session, ticket)
    ticket.status = TicketStatus.RESOLVED
    ticket.resolved_at = datetime.utcnow()
    session.add(ticket)
    session.commit()
    session.refresh(ticket)
    return _enrich(session, ticket)


_STATUS_LABELS_PT = {
    TicketStatus.OPEN: "Aberto",
    TicketStatus.IN_PROGRESS: "Em andamento",
    TicketStatus.RESOLVED: "Resolvido",
}


@router.patch("/admin/tickets/{ticket_id}/status", response_model=SupportTicketRead)
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdate,
    current_user: CurrentSuperadmin,
    session: SessionDep,
):
    """Atualiza status do ticket (open/in_progress/resolved) e envia resposta opcional ao usuário."""
    ticket = session.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket não encontrado.")

    if ticket.status == payload.status and not (payload.reply and payload.reply.strip()):
        return _enrich(session, ticket)

    ticket.status = payload.status
    if payload.status == TicketStatus.RESOLVED and ticket.resolved_at is None:
        ticket.resolved_at = datetime.utcnow()
    elif ticket.resolved_at and payload.status != TicketStatus.RESOLVED:
        ticket.resolved_at = None

    session.add(ticket)
    session.commit()
    session.refresh(ticket)

    if payload.reply and payload.reply.strip():
        _dispatch_reply(session, ticket, payload.reply.strip())

    return _enrich(session, ticket)


_GREETING_RE = re.compile(
    r"\s*(ol[áa]|oi|bom dia|boa tarde|boa noite|prezad[oa]|caro|cara|querid[oa])\b",
    re.IGNORECASE,
)


def _dispatch_reply(session, ticket: SupportTicket, reply: str) -> None:
    """Envia resposta do super-admin ao email do usuário que abriu o ticket."""
    user = session.get(User, ticket.created_by) if ticket.created_by else None
    if not user or not user.email:
        return

    status_label = _STATUS_LABELS_PT.get(ticket.status, ticket.status.value)
    e_reply = html_lib.escape(reply).replace("\n", "<br>")
    e_subject = html_lib.escape(ticket.subject)
    e_user = html_lib.escape(user.full_name or user.email)

    # Se a resposta já abre com saudação, não repete o "Olá" do modelo.
    greeting = (
        "" if _GREETING_RE.match(reply)
        else f'<p style="font-size:14px;color:#374151;margin:0 0 8px">Olá, {e_user}!</p>'
    )
    content = f"""
      <h2 style="margin:0 0 16px;color:#111827">Atualização do seu ticket #{ticket.id}</h2>
      {greeting}
      <p style="font-size:14px;color:#374151;margin:0 0 16px">
        O status do seu ticket <strong>"{e_subject}"</strong> foi atualizado para
        <strong>{status_label}</strong>.
      </p>
      <div style="background:#f9fafb;border-radius:8px;padding:16px;font-size:14px;line-height:1.6;color:#374151">
        {e_reply}
      </div>
    """
    html = _base_layout(content, "Suporte Bazarof", footer=FOOTER_SUPPORT)
    email_subject = f"Re: [Suporte #{ticket.id}] {ticket.subject}"
    try:
        ok, err = email_service.send_raw(to=user.email, subject=email_subject, html=html)
        if not ok:
            logger.warning("Falha ao enviar resposta do ticket %d: %s", ticket.id, err)
    except Exception as exc:
        logger.warning("Exceção ao enviar resposta do ticket %d: %s", ticket.id, exc)
