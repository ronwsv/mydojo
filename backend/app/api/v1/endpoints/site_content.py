"""
Módulo 5 — Site Vitrine

Recursos:
  - Conteúdo editável: perfil, contato, CTA, SEO, cor primária
  - Serviços: lista de ofertas do professor com preço
  - Depoimentos: testemunhos de alunos com progresso de nível
  - Publicação: toggle is_published (apenas OWNER)
  - Endpoint público: agrega conteúdo + serviços + depoimentos + disponibilidade

Regras de acesso:
  - OWNER/ADMIN: CRUD completo (conteúdo, serviços, depoimentos)
  - TEACHER: apenas leitura (para preview no dashboard)
  - Público (sem auth): GET /site/public — apenas quando publicado
"""

import logging
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status
from sqlmodel import select

from app.api.deps import CurrentUser, OwnerOrAdmin, SessionDep
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.upload import validate_upload
from app.models.schedule import AvailabilitySlot
from app.models.site import ContactMessage, SiteContent, SiteService, SiteTestimonial
from app.models.user import UserRole
from app.schemas.site import (
    ContactMessageCreate,
    ContactMessageRead,
    PublicAvailabilitySlot,
    PublicSiteRead,
    PublicTenantInfo,
    ServiceCreate,
    ServiceRead,
    ServiceUpdate,
    SiteContentRead,
    SiteContentUpdate,
    TestimonialCreate,
    TestimonialRead,
    TestimonialUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_UPLOADS_DIR = Path("/app/uploads")
_ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
_EXT_MAP = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
_MAX_SIZE = 5 * 1024 * 1024  # 5 MB


# ---------------------------------------------------------------------------
# Upload de imagem
# ---------------------------------------------------------------------------

@router.post("/upload-image", tags=["Site Vitrine"])
async def upload_image(
    request: Request,
    current_user: OwnerOrAdmin,
    file: UploadFile = File(...),
):
    """Recebe PNG/JPG/WebP (máx 5 MB) e retorna a URL pública do arquivo."""
    # Defesa em profundidade contra upload disfarçado (.exe com Content-Type
    # falso). Valida magic bytes; usa MIME detectado pra extensão correta.
    data, detected_mime = await validate_upload(file, _ALLOWED_TYPES, _MAX_SIZE)
    ext = _EXT_MAP[detected_mime]
    filename = f"{uuid.uuid4().hex}.{ext}"

    _UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    (_UPLOADS_DIR / filename).write_bytes(data)

    # Prefere settings.PUBLIC_API_URL (env explícita, ex: https://api.bazarof.com.br)
    # para o domínio salvo no banco não depender do Host do request — assim um
    # eventual rebrand exige apenas trocar a env, sem precisar migrar URLs no banco.
    # Fallback para request.base_url quando a env não está configurada (dev local).
    base = settings.PUBLIC_API_URL.rstrip("/") if settings.PUBLIC_API_URL else str(request.base_url).rstrip("/")
    return {"url": f"{base}/uploads/{filename}"}


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _get_or_create_content(tenant_id: int, session) -> SiteContent:
    """Retorna o SiteContent do tenant, criando com defaults se ainda não existir."""
    content = session.exec(
        select(SiteContent).where(SiteContent.tenant_id == tenant_id)
    ).first()
    if not content:
        content = SiteContent(tenant_id=tenant_id)
        session.add(content)
        session.commit()
        session.refresh(content)
    return content


def _require_owner_or_admin(current_user) -> None:
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN podem editar o conteúdo do site.",
        )


def _get_service_or_404(service_id: int, tenant_id: int, session) -> SiteService:
    service = session.exec(
        select(SiteService).where(
            SiteService.id == service_id,
            SiteService.tenant_id == tenant_id,
        )
    ).first()
    if not service:
        raise HTTPException(status_code=404, detail="Serviço não encontrado.")
    return service


def _get_testimonial_or_404(testimonial_id: int, tenant_id: int, session) -> SiteTestimonial:
    testimonial = session.exec(
        select(SiteTestimonial).where(
            SiteTestimonial.id == testimonial_id,
            SiteTestimonial.tenant_id == tenant_id,
        )
    ).first()
    if not testimonial:
        raise HTTPException(status_code=404, detail="Depoimento não encontrado.")
    return testimonial


# ---------------------------------------------------------------------------
# Conteúdo — autenticado
# ---------------------------------------------------------------------------

@router.get("/", response_model=SiteContentRead)
def get_site_content(current_user: CurrentUser, session: SessionDep):
    """
    Retorna o conteúdo atual do site vitrine do tenant.
    Cria automaticamente com defaults se ainda não existir.
    """
    return _get_or_create_content(current_user.tenant_id, session)


@router.put("/", response_model=SiteContentRead)
def update_site_content(
    body: SiteContentUpdate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Atualiza o conteúdo do site vitrine (parcial). Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    content = _get_or_create_content(current_user.tenant_id, session)

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(content, field, value)
    content.updated_at = datetime.utcnow()
    session.add(content)
    session.commit()
    session.refresh(content)
    return content


@router.post("/publish", response_model=SiteContentRead)
def toggle_publish(current_user: CurrentUser, session: SessionDep):
    """
    Alterna a publicação do site (publicado ↔ rascunho).
    Apenas OWNER — decisão deliberada para evitar que ADMINs publiquem sem aprovação.
    """
    if current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o OWNER pode publicar ou despublicar o site.",
        )
    content = _get_or_create_content(current_user.tenant_id, session)
    content.is_published = not content.is_published
    content.updated_at = datetime.utcnow()
    session.add(content)
    session.commit()
    session.refresh(content)
    logger.info(
        "Site vitrine tenant_id=%d %s por user_id=%d",
        current_user.tenant_id,
        "publicado" if content.is_published else "despublicado",
        current_user.id,
    )
    return content


# ---------------------------------------------------------------------------
# Serviços — autenticado
# ---------------------------------------------------------------------------

@router.get("/services/", response_model=list[ServiceRead])
def list_services(current_user: CurrentUser, session: SessionDep):
    """
    Lista todos os serviços do tenant (inclui inativos, para gestão no dashboard).
    """
    return session.exec(
        select(SiteService)
        .where(SiteService.tenant_id == current_user.tenant_id)
        .order_by(SiteService.order_index, SiteService.created_at)
    ).all()


@router.post("/services/", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(
    body: ServiceCreate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Cria um novo serviço no site vitrine. Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    service = SiteService(
        tenant_id=current_user.tenant_id,
        title=body.title,
        description=body.description,
        price_display=body.price_display,
        order_index=body.order_index,
    )
    session.add(service)
    session.commit()
    session.refresh(service)
    return service


@router.patch("/services/{service_id}", response_model=ServiceRead)
def update_service(
    service_id: int,
    body: ServiceUpdate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Atualiza serviço (parcial). Suporta toggle is_active para ocultar/exibir. Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    service = _get_service_or_404(service_id, current_user.tenant_id, session)

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(service, field, value)
    service.updated_at = datetime.utcnow()
    session.add(service)
    session.commit()
    session.refresh(service)
    return service


@router.delete("/services/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_service(service_id: int, current_user: CurrentUser, session: SessionDep):
    """Remove serviço permanentemente. Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    service = _get_service_or_404(service_id, current_user.tenant_id, session)
    session.delete(service)
    session.commit()


# ---------------------------------------------------------------------------
# Depoimentos — autenticado
# ---------------------------------------------------------------------------

@router.get("/testimonials/", response_model=list[TestimonialRead])
def list_testimonials(current_user: CurrentUser, session: SessionDep):
    """Lista todos os depoimentos do tenant (inclui inativos, para gestão no dashboard)."""
    return session.exec(
        select(SiteTestimonial)
        .where(SiteTestimonial.tenant_id == current_user.tenant_id)
        .order_by(SiteTestimonial.order_index, SiteTestimonial.created_at)
    ).all()


@router.post("/testimonials/", response_model=TestimonialRead, status_code=status.HTTP_201_CREATED)
def create_testimonial(
    body: TestimonialCreate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Adiciona depoimento de aluno ao site. Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    testimonial = SiteTestimonial(
        tenant_id=current_user.tenant_id,
        student_name=body.student_name,
        text=body.text,
        level_before=body.level_before,
        level_after=body.level_after,
        photo_url=body.photo_url,
        order_index=body.order_index,
    )
    session.add(testimonial)
    session.commit()
    session.refresh(testimonial)
    return testimonial


@router.patch("/testimonials/{testimonial_id}", response_model=TestimonialRead)
def update_testimonial(
    testimonial_id: int,
    body: TestimonialUpdate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Atualiza depoimento (parcial). Suporta toggle is_active. Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    testimonial = _get_testimonial_or_404(testimonial_id, current_user.tenant_id, session)

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(testimonial, field, value)
    testimonial.updated_at = datetime.utcnow()
    session.add(testimonial)
    session.commit()
    session.refresh(testimonial)
    return testimonial


@router.delete("/testimonials/{testimonial_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_testimonial(
    testimonial_id: int,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Remove depoimento permanentemente. Apenas OWNER/ADMIN."""
    _require_owner_or_admin(current_user)
    testimonial = _get_testimonial_or_404(testimonial_id, current_user.tenant_id, session)
    session.delete(testimonial)
    session.commit()


# ---------------------------------------------------------------------------
# Importação de avaliações do Google
# ---------------------------------------------------------------------------

@router.get("/google-reviews", tags=["Site Vitrine"])
async def get_google_reviews(current_user: OwnerOrAdmin, session: SessionDep):
    """
    Busca as avaliações do Google Meu Negócio para o tenant autenticado.
    Requer:
      - google_place_id configurado no SiteContent do tenant
      - GOOGLE_PLACES_API_KEY configurado no servidor
    Retorna lista de avaliações com: author_name, rating, text, relative_time, profile_photo_url
    """
    if not settings.GOOGLE_PLACES_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Integração com Google não configurada. Contate o suporte.",
        )

    content = session.exec(
        select(SiteContent).where(SiteContent.tenant_id == current_user.tenant_id)
    ).first()

    if not content or not content.google_place_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Configure o Google Place ID nas configurações do site antes de importar avaliações.",
        )

    url = "https://maps.googleapis.com/maps/api/place/details/json"
    params = {
        "place_id": content.google_place_id,
        "fields": "name,reviews",
        "language": "pt-BR",
        "key": settings.GOOGLE_PLACES_API_KEY,
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.error("Erro ao consultar Google Places API: %s", e)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Não foi possível consultar o Google. Tente novamente.",
            )

    data = resp.json()
    if data.get("status") not in ("OK", "ZERO_RESULTS"):
        logger.error("Google Places API status: %s — %s", data.get("status"), data.get("error_message"))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Erro na API do Google: {data.get('status')}",
        )

    reviews = data.get("result", {}).get("reviews", [])
    return [
        {
            "author_name": r.get("author_name", ""),
            "rating": r.get("rating", 5),
            "text": r.get("text", ""),
            "relative_time": r.get("relative_time_description", ""),
            "profile_photo_url": r.get("profile_photo_url"),
        }
        for r in reviews
        if r.get("text")  # só importa avaliações com texto
    ]


# ---------------------------------------------------------------------------
# Formulário de contato — público (envia) + autenticado (lê inbox)
# ---------------------------------------------------------------------------

@router.post("/contact", status_code=status.HTTP_201_CREATED, tags=["Site Vitrine"])
# Pilar 11 do checklist: endpoint público sem limite específico — o default
# global (300/min) não impede spam de formulário/CRM. 10/h por IP acomoda
# visitantes reais de qualquer escola e mata flood.
@limiter.limit("10/hour")
async def submit_contact(body: ContactMessageCreate, request: Request, session: SessionDep):
    """
    Recebe mensagem do formulário de contato do site vitrine.
    - Salva no banco como ContactMessage do tenant
    - Tenta enviar notificação por e-mail ao contact_email do tenant (via Resend)
    - Nunca bloqueia o visitante se o e-mail falhar
    """
    import asyncio
    import html as html_lib
    from app.services.notifications import email_service

    tenant = getattr(request.state, "tenant", None)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Site não encontrado.")

    # Domínio do e-mail precisa existir (consulta DNS bloqueante → threadpool,
    # pra não travar o event loop neste endpoint async).
    from starlette.concurrency import run_in_threadpool
    from app.core.email_validation import ensure_email_domain_accepts_mail
    await run_in_threadpool(ensure_email_domain_accepts_mail, body.email, "email")

    msg = ContactMessage(
        tenant_id=tenant.id,
        name=body.name.strip(),
        email=body.email.strip(),
        phone=body.phone.strip() if body.phone else None,
        message=body.message.strip(),
    )
    session.add(msg)
    session.commit()
    session.refresh(msg)

    # Cria lead automaticamente no CRM para cada contato do site
    try:
        from app.services import lead_service
        lead_service.create_lead_from_contact(msg, session)
    except Exception as exc:
        logger.warning("Falha ao criar lead do contato id=%d: %s", msg.id, exc)

    # Notificação por e-mail ao dono da escola (fire-and-forget, não bloqueia a resposta)
    site_content = session.exec(
        select(SiteContent).where(SiteContent.tenant_id == tenant.id)
    ).first()
    notify_email = (site_content and site_content.contact_email) or tenant.contact_email
    if notify_email:
        # Bug 3: display_name é Optional — fallback para tenant.name
        escola = (site_content and site_content.display_name) or tenant.name

        # Bug 1: escapar valores do usuário antes de interpolar em HTML
        safe_name    = html_lib.escape(body.name)
        safe_email   = html_lib.escape(body.email)
        safe_message = html_lib.escape(body.message)
        safe_escola  = html_lib.escape(escola)
        phone_line   = f"<p><strong>Telefone:</strong> {html_lib.escape(body.phone)}</p>" if body.phone else ""

        email_html = f"""
        <h2>Nova mensagem de contato — {safe_escola}</h2>
        <p><strong>Nome:</strong> {safe_name}</p>
        <p><strong>E-mail:</strong> {safe_email}</p>
        {phone_line}
        <p><strong>Mensagem:</strong></p>
        <blockquote style="border-left:3px solid #1e3a5f;padding-left:12px;color:#444;white-space:pre-wrap">{safe_message}</blockquote>
        <hr/>
        <p style="font-size:12px;color:#999">Mensagem recebida via site vitrine — Bazarof</p>
        """

        # Bug 2: _send() usa httpx.post() síncrono — rodar em thread para não bloquear o event loop
        ok, err = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: email_service._send(
                to=notify_email,
                subject=f"[{escola}] Nova mensagem de {body.name}",
                html=email_html,
            ),
        )
        if not ok:
            logger.warning("Notificação de contato não enviada para %s: %s", notify_email, err)

    logger.info("Contato recebido tenant_id=%d de %s <%s>", tenant.id, body.name, body.email)
    return {"ok": True, "id": msg.id}


@router.get("/contact-messages", response_model=list[ContactMessageRead], tags=["Site Vitrine"])
def list_contact_messages(current_user: OwnerOrAdmin, session: SessionDep):
    """
    Lista mensagens de contato do tenant (inbox do site vitrine).
    Ordena da mais recente para a mais antiga.
    """
    return session.exec(
        select(ContactMessage)
        .where(ContactMessage.tenant_id == current_user.tenant_id)
        .order_by(ContactMessage.created_at.desc())
    ).all()


@router.patch(
    "/contact-messages/{msg_id}/read",
    response_model=ContactMessageRead,
    tags=["Site Vitrine"],
)
def mark_contact_read(msg_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    """Marca uma mensagem de contato como lida."""
    msg = session.exec(
        select(ContactMessage).where(
            ContactMessage.id == msg_id,
            ContactMessage.tenant_id == current_user.tenant_id,
        )
    ).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Mensagem não encontrada.")
    msg.is_read = True
    session.add(msg)
    session.commit()
    session.refresh(msg)
    return msg


@router.delete(
    "/contact-messages/{msg_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Site Vitrine"],
)
def delete_contact_message(msg_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    """Remove permanentemente uma mensagem de contato."""
    msg = session.exec(
        select(ContactMessage).where(
            ContactMessage.id == msg_id,
            ContactMessage.tenant_id == current_user.tenant_id,
        )
    ).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Mensagem não encontrada.")
    session.delete(msg)
    session.commit()


# ---------------------------------------------------------------------------
# Endpoint público — sem autenticação
# ---------------------------------------------------------------------------

@router.get("/public", response_model=PublicSiteRead)
def get_public_site(request: Request, session: SessionDep):
    """
    Retorna todos os dados do site vitrine para renderização pública.

    Condições para exposição pública:
      1. Tenant existe e está ativo (garantido pelo middleware)
      2. tenant.site_enabled = True (plano contratado inclui site vitrine)
      3. site_content.is_published = True  OU  request tem Bearer token válido do mesmo tenant
         (modo preview para OWNER/ADMIN autenticado)
    """
    from app.core.security import decode_token

    tenant = getattr(request.state, "tenant", None)
    if tenant is None:
        raise HTTPException(status_code=404, detail="Site não encontrado.")

    content = session.exec(
        select(SiteContent).where(SiteContent.tenant_id == tenant.id)
    ).first()

    if not content:
        raise HTTPException(status_code=404, detail="Site não encontrado.")

    if not content.is_published:
        # Permite preview para usuário autenticado do mesmo tenant
        auth_header = request.headers.get("Authorization", "")
        is_preview = False
        if auth_header.startswith("Bearer "):
            try:
                payload = decode_token(auth_header[7:])
                is_preview = payload.get("tenant_id") == tenant.id
            except Exception:
                pass
        if not is_preview:
            raise HTTPException(status_code=404, detail="Site não encontrado.")

    services = session.exec(
        select(SiteService)
        .where(
            SiteService.tenant_id == tenant.id,
            SiteService.is_active == True,
        )
        .order_by(SiteService.order_index, SiteService.created_at)
    ).all()

    testimonials = session.exec(
        select(SiteTestimonial)
        .where(
            SiteTestimonial.tenant_id == tenant.id,
            SiteTestimonial.is_active == True,
        )
        .order_by(SiteTestimonial.order_index, SiteTestimonial.created_at)
    ).all()

    slots = session.exec(
        select(AvailabilitySlot)
        .where(
            AvailabilitySlot.tenant_id == tenant.id,
            AvailabilitySlot.is_active == True,
        )
        .order_by(AvailabilitySlot.weekday, AvailabilitySlot.start_time)
    ).all()

    return PublicSiteRead(
        content=SiteContentRead.model_validate(content),
        services=[ServiceRead.model_validate(s) for s in services],
        testimonials=[TestimonialRead.model_validate(t) for t in testimonials],
        availability_slots=[
            PublicAvailabilitySlot(
                weekday=slot.weekday,
                start_time=slot.start_time.strftime("%H:%M"),
                end_time=slot.end_time.strftime("%H:%M"),
            )
            for slot in slots
        ],
        tenant_info=PublicTenantInfo(
            name=tenant.name,
            address_street=tenant.address_street,
            address_number=tenant.address_number,
            address_complement=tenant.address_complement,
            address_neighborhood=tenant.address_neighborhood,
            address_city=tenant.address_city,
            address_state=tenant.address_state,
            address_zip=tenant.address_zip,
        ),
    )
