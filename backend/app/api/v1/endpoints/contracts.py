"""
Módulo de Contratos — CRUD + geração de PDF + assinatura digital via DocuSeal.
"""
import hmac
import logging
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Optional

_log = logging.getLogger(__name__)

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlmodel import select

from app.api.deps import StaffUser, OwnerOrAdmin, SessionDep
from app.core.config import settings
from app.core.timezone import day_start_utc, today_sp
from app.core.upload import validate_upload
from app.models.student import Student
from app.models.contract import Contract, ContractStatus
from app.models.contract_modality import ContractModality
from app.models.site import SiteContent
from app.models.tenant import Tenant
from app.schemas.contracts import ContractCreate, ContractList, ContractRead, ContractStatusUpdate, ContractUpdate
from app.schemas.pagination import Page
from app.services import contract_import_ai, contract_service, notification_service
from app.services.contract_service import ContractError, build_contract_read, get_student
from app.services.contract_pdf import generate_contract_pdf
from app.services.waha import WHATSAPP_UNAVAILABLE_MSG, waha_service
from app.services.docuseal import (
    archive_cloned_template_for_contract,
    create_submission,
    get_submission_cpf,
    get_submission_signer_email,
)

router = APIRouter()
_UPLOADS_DIR = Path("/app/uploads")


def _handle(fn):
    try:
        return fn()
    except ContractError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ---------------------------------------------------------------------------
# Webhook DocuSeal — schema e validação HMAC
# ---------------------------------------------------------------------------

class DocuSealWebhookPayload(BaseModel):
    event_type: str
    data: dict = {}


def _verify_webhook_signature(secret_header_value: Optional[str]) -> bool:
    """Verifica o header customizado enviado pelo DocuSeal self-hosted.

    O DocuSeal Community Edition envia um header arbitrário configurado em
    Settings → Webhooks → Adicionar Segredo (chave=DOCUSEAL_WEBHOOK_SECRET_HEADER_KEY,
    valor=DOCUSEAL_WEBHOOK_SECRET). Se DOCUSEAL_WEBHOOK_SECRET estiver vazio,
    o webhook é aceito sem verificação (útil em dev local sem ngrok seguro).
    """
    if not settings.DOCUSEAL_WEBHOOK_SECRET:
        if not settings.DEBUG:
            _log.error("DOCUSEAL_WEBHOOK_SECRET não configurado em produção — webhook rejeitado.")
            return False
        _log.warning("DOCUSEAL_WEBHOOK_SECRET não configurado — webhook aceito sem autenticação (dev).")
        return True
    if not secret_header_value:
        _log.warning("Webhook DocuSeal recebido sem header de autenticação.")
        return False
    return hmac.compare_digest(settings.DOCUSEAL_WEBHOOK_SECRET, secret_header_value)


# ---------------------------------------------------------------------------
# Helper: resolve escola e modalidade para geração de PDF
# ---------------------------------------------------------------------------

def _resolve_school_name(tenant: Optional[Tenant], site) -> str:
    # Prioridade: razao_social (formal) > name (nome do tenant) > display_name do site vitrine
    # display_name do site é para o site público, não necessariamente o nome contratual
    return (
        (tenant and tenant.razao_social)
        or (tenant and tenant.name)
        or (site and site.display_name)
        or "Escola"
    )


def _resolve_modality(payload_modality: Optional[str], tenant_id: int, session) -> str:
    active_modalities = session.exec(
        select(ContractModality)
        .where(ContractModality.tenant_id == tenant_id, ContractModality.is_active == True)
        .order_by(ContractModality.sort_order, ContractModality.id)
    ).all()

    if payload_modality:
        labels = [m.label for m in active_modalities]
        if payload_modality not in labels:
            raise HTTPException(status_code=422, detail=f"Modalidade '{payload_modality}' não encontrada. Opções: {labels}")
        return payload_modality
    return active_modalities[0].label if active_modalities else "VIP – 1 aula semanal"


def _student_pdf_kwargs(student) -> dict:
    """Dados do aluno já cadastrados que o novo contrato exibe (endereço,
    representante legal, RG, horário preferido). Compartilhado por create/update."""
    parts: list[str] = []
    if student.address_street:
        street = student.address_street
        if student.address_number:
            street += f", {student.address_number}"
        parts.append(street)
    if student.address_complement:
        parts.append(student.address_complement)
    if student.address_neighborhood:
        parts.append(student.address_neighborhood)
    city_state = " - ".join(p for p in (student.address_city, student.address_state) if p)
    if city_state:
        parts.append(city_state)
    if student.address_zip:
        parts.append(f"CEP {student.address_zip}")
    return {
        "student_rg": student.rg,
        "student_address": ", ".join(parts) or None,
        "student_responsible_name": student.responsible_name,
        "student_responsible_cpf": student.responsible_cpf,
        "preferred_schedule": student.preferred_schedule,
        "weekly_frequency": student.weekly_frequency,
    }


def _validate_pdf_path(pdf_path: str) -> Path:
    if ".." in pdf_path or pdf_path.startswith("/"):
        raise HTTPException(status_code=400, detail="Caminho de arquivo inválido.")
    pdf_file = _UPLOADS_DIR / pdf_path
    if not pdf_file.resolve().is_relative_to(_UPLOADS_DIR.resolve()):
        raise HTTPException(status_code=400, detail="Caminho de arquivo inválido.")
    return pdf_file


# ---------------------------------------------------------------------------
# POST /contracts/ — criar contrato + gerar PDF
# ---------------------------------------------------------------------------

@router.post("/", response_model=ContractRead, status_code=status.HTTP_201_CREATED)
def create_contract(payload: ContractCreate, session: SessionDep, current_user: OwnerOrAdmin):
    tenant_id = current_user.tenant_id
    student = _handle(lambda: get_student(payload.student_id, tenant_id, session))

    title = payload.title or (
        f"Contrato {student.contract_type.value.capitalize()} — "
        f"{student.full_name} — {today_sp().strftime('%m/%Y')}"
    )
    site = session.exec(select(SiteContent).where(SiteContent.tenant_id == tenant_id)).first()
    tenant = session.get(Tenant, tenant_id)
    school_name = _resolve_school_name(tenant, site)
    modality = _resolve_modality(payload.modality, tenant_id, session)

    contract = Contract(
        tenant_id=tenant_id, student_id=student.id, created_by=current_user.id,
        title=title, status=ContractStatus.DRAFT,
        contract_type=student.contract_type.value,
        monthly_value=student.monthly_value, lesson_value=student.lesson_value,
        package_lessons=student.package_lessons, billing_day=student.billing_day,
        service_description=payload.service_description, modality=modality,
        teacher_name=payload.teacher_name, class_platform=payload.class_platform,
        class_weekday=payload.class_weekday, class_time=payload.class_time,
        session_duration_minutes=payload.session_duration_minutes,
        format_online=payload.format_online, jurisdiction_city=payload.jurisdiction_city,
        punctuality_discount_percent=payload.punctuality_discount_percent,
        interest_rate=payload.interest_rate or student.default_interest_rate,
        fine_rate=payload.fine_rate or student.default_fine_rate,
        cancellation_fee_percent=payload.cancellation_fee_percent,
        notice_days=payload.notice_days,
        valid_from=payload.valid_from, valid_until=payload.valid_until,
        renewal_alert_days=payload.renewal_alert_days, notes=payload.notes,
    )
    session.add(contract)
    session.flush()

    try:
        pdf_path = generate_contract_pdf(
            contract_id=contract.id, tenant_id=tenant_id, title=title,
            school_name=school_name,
            school_cnpj=tenant.cnpj if tenant else None,
            school_phone=tenant.phone if tenant else None,
            school_email=tenant.contact_email if tenant else None,
            school_city=tenant.address_city if tenant else None,
            school_state=tenant.address_state if tenant else None,
            student_name=student.full_name, student_email=student.email,
            student_phone=student.phone, student_cpf=student.cpf,
            **_student_pdf_kwargs(student),
            service_description=payload.service_description, modality=modality,
            teacher_name=payload.teacher_name, class_platform=payload.class_platform,
            class_weekday=payload.class_weekday, class_time=payload.class_time,
            session_duration_minutes=payload.session_duration_minutes,
            format_online=payload.format_online,
            valid_from=payload.valid_from, valid_until=payload.valid_until,
            monthly_value=student.monthly_value, billing_day=student.billing_day,
            punctuality_discount_percent=payload.punctuality_discount_percent,
            interest_rate=payload.interest_rate or student.default_interest_rate,
            fine_rate=payload.fine_rate or student.default_fine_rate,
            cancellation_fee_percent=payload.cancellation_fee_percent,
            notice_days=payload.notice_days,
            jurisdiction_city=payload.jurisdiction_city,
            notes=payload.notes, generated_on=today_sp(),
        )
        contract.pdf_path = pdf_path
    except Exception as exc:
        _log.warning("Falha ao gerar PDF do contrato %s: %s", contract.id, exc)

    session.commit()
    session.refresh(contract)
    return build_contract_read(contract, student)


# ---------------------------------------------------------------------------
# GET /contracts/ — listar
# ---------------------------------------------------------------------------

@router.get("/", response_model=Page[ContractList])
def list_contracts(
    session: SessionDep, current_user: StaffUser,
    status_filter: Optional[ContractStatus] = None,
    student_id: Optional[int] = None,
    expiring_in_days: Optional[int] = None,
    source: Optional[str] = Query(default=None, pattern="^(internal|imported)$"),
    search: Optional[str] = Query(default=None, max_length=100, description="Nome do aluno ou título (sem diferenciar acentos)"),
    order: str = Query(default="created", pattern="^(created|student)$"),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    items, total = contract_service.list_contracts(
        current_user.tenant_id, status_filter, student_id, expiring_in_days, session,
        skip=skip, limit=limit, source=source, search=search, order=order,
    )
    return Page(items=items, total=total, skip=skip, limit=limit)


# ---------------------------------------------------------------------------
# POST /contracts/import — importar contrato assinado externamente
# Posicionado antes de /{contract_id} pra não conflitar com path param.
# ---------------------------------------------------------------------------

_IMPORT_DIR_NAME = "imported"
_ALLOWED_IMPORT_TYPES = {"application/pdf"}
_MAX_IMPORT_SIZE = 10 * 1024 * 1024  # 10 MB


def _parse_iso_date(value: Optional[str], field_name: str) -> Optional[date]:
    """Parse opcional de YYYY-MM-DD em form-data. Vazio/None → None."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Data inválida em '{field_name}'. Use YYYY-MM-DD.",
        )


def _parse_iso_datetime(value: Optional[str], field_name: str) -> Optional[datetime]:
    """Parse opcional de ISO datetime/date em form-data. Vazio/None → None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        # Aceita YYYY-MM-DD (assume meia-noite em SP — usuário operacional).
        try:
            return day_start_utc(date.fromisoformat(value))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Data/hora inválida em '{field_name}'.",
            )


@router.post("/import/extract")
async def import_contract_extract(
    current_user: OwnerOrAdmin,
    file: UploadFile = File(...),
):
    """Sugestões da IA pra preencher o formulário de importação.

    NÃO persiste nada — apenas analisa o PDF e retorna metadados sugeridos.
    O frontend chama isto após o upload e antes do submit final, mostrando
    os campos preenchidos pro usuário revisar.

    Retorno: dict com chaves opcionais (title, external_contractor_name,
    external_contractee_name, valid_from, valid_until, signed_at,
    external_total_value). Pode ser {} se o PDF não tiver texto extraível
    ou se a chave Anthropic não estiver configurada — UI cai no modo manual.
    """
    # Magic bytes confirma que é PDF de verdade (%PDF-...). Header Content-Type
    # do cliente é falsificável; PDF "vazio" ou EXE renomeado seriam aceitos.
    data, _ = await validate_upload(file, _ALLOWED_IMPORT_TYPES, _MAX_IMPORT_SIZE)
    return contract_import_ai.extract_metadata_from_pdf(data)


@router.post("/import", response_model=ContractRead, status_code=status.HTTP_201_CREATED)
async def import_contract(
    current_user: OwnerOrAdmin,
    session: SessionDep,
    file: UploadFile = File(...),
    student_id: int = Form(...),
    title: str = Form(...),
    contract_type: str = Form("monthly"),
    valid_from: str = Form(...),                    # YYYY-MM-DD
    valid_until: Optional[str] = Form(None),        # YYYY-MM-DD
    signed_at: Optional[str] = Form(None),          # ISO datetime ou YYYY-MM-DD
    external_contractor_name: Optional[str] = Form(None),
    external_contractee_name: Optional[str] = Form(None),
    external_total_value: Optional[float] = Form(None),
    notes: Optional[str] = Form(None),
):
    """Importa um PDF assinado externamente como contrato gerenciado.

    Diferenças do POST /contracts/ comum:
      - Recebe um arquivo (multipart) ao invés de regenerar PDF interno.
      - Pula DRAFT/SENT: entra como ACTIVE (se signed_at informado) ou
        SIGNED (assume signed_at=valid_from quando ausente).
      - Não dispara DocuSeal.

    Storage: /app/uploads/contracts/{tenant_id}/imported/{uuid}.pdf.
    O nome original do arquivo fica em imported_file_original_name pra
    o operador reconhecer no detail.
    """
    # Magic bytes confirma PDF real — defesa contra EXE renomeado ou JSON
    # disfarçado de application/pdf no header.
    data, _ = await validate_upload(file, _ALLOWED_IMPORT_TYPES, _MAX_IMPORT_SIZE)

    tenant_id = current_user.tenant_id
    student = _handle(lambda: get_student(student_id, tenant_id, session))

    valid_from_date = _parse_iso_date(valid_from, "valid_from")
    if valid_from_date is None:
        raise HTTPException(status_code=422, detail="valid_from é obrigatório.")
    valid_until_date = _parse_iso_date(valid_until, "valid_until")
    signed_at_dt = _parse_iso_datetime(signed_at, "signed_at")

    # Persiste o arquivo. Usa tenant_id no path pra isolamento + uuid pra
    # evitar colisão. Mantém a extensão .pdf (validado acima).
    rel_dir = f"contracts/{tenant_id}/{_IMPORT_DIR_NAME}"
    abs_dir = _UPLOADS_DIR / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.pdf"
    (abs_dir / filename).write_bytes(data)
    rel_path = f"{rel_dir}/{filename}"

    # Importado já assinado → entra como ACTIVE. Se o operador não informou
    # signed_at, assumimos a data de início (valid_from) como assinatura.
    if signed_at_dt is None:
        signed_at_dt = day_start_utc(valid_from_date)

    contract = Contract(
        tenant_id=tenant_id,
        student_id=student.id,
        created_by=current_user.id,
        title=title.strip(),
        status=ContractStatus.ACTIVE,
        contract_type=contract_type,
        valid_from=valid_from_date,
        valid_until=valid_until_date,
        signed_at=signed_at_dt,
        notes=notes,
        source="imported",
        imported_at=datetime.utcnow(),
        imported_file_path=rel_path,
        imported_file_original_name=file.filename,
        external_contractor_name=external_contractor_name,
        external_contractee_name=external_contractee_name,
        external_total_value=external_total_value,
    )
    session.add(contract)
    session.commit()
    session.refresh(contract)
    return build_contract_read(contract, student)


# ---------------------------------------------------------------------------
# POST /contracts/webhook/docuseal — deve ficar antes de /{contract_id}
# para evitar que o FastAPI capture "webhook" como contract_id
# ---------------------------------------------------------------------------

@router.post("/webhook/docuseal", status_code=200)
async def docuseal_webhook(request: Request, session: SessionDep):
    raw_body = await request.body()
    secret_value = request.headers.get("X-Docuseal-Secret")
    if not _verify_webhook_signature(secret_value):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Assinatura do webhook inválida.")

    try:
        payload = DocuSealWebhookPayload.model_validate_json(raw_body)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Payload inválido.")

    if payload.event_type not in ("submission.completed", "form.completed"):
        return {"ok": True}

    data = payload.data
    submission_id = str(data.get("submission_id") or data.get("id") or "")
    if not submission_id:
        return {"ok": True}

    contract = session.exec(select(Contract).where(Contract.docuseal_doc_id == submission_id)).first()
    if not contract:
        _log.warning("Webhook DocuSeal: submission_id %s não encontrado.", submission_id)
        return {"ok": True}

    # Valida que quem assinou no DocuSeal é o aluno correto do contrato.
    # Sem essa checagem, qualquer pessoa com o sign_url poderia ativar
    # o contrato de outro aluno (sign_url é público pelo design do DocuSeal).
    student = session.get(Student, contract.student_id)
    student_email = (student.email or "").strip().lower() if student else ""
    signer_email = get_submission_signer_email(submission_id)
    if not student_email or not signer_email or signer_email != student_email:
        _log.error(
            "Webhook DocuSeal: assinatura BLOQUEADA por divergência de e-mail. "
            "contract_id=%s submission_id=%s student_email=%r signer_email=%r",
            contract.id, submission_id, student_email or None, signer_email,
        )
        return {"ok": True}

    if contract.status not in (ContractStatus.SIGNED, ContractStatus.ACTIVE):
        contract.status = ContractStatus.ACTIVE
        contract.signed_at = datetime.utcnow()
        contract.updated_at = datetime.utcnow()
        session.add(contract)

        # Fecha o follow-up do commit 80bca89: persiste o CPF digitado pelo
        # aluno no DocuSeal em student.cpf. Só grava quando ainda está vazio
        # — se a escola já tinha o CPF cadastrado manualmente, mantemos o que
        # estava (mais confiável que o que o aluno digita correndo na
        # assinatura). Necessário pro Asaas emitir cobrança PIX/boleto.
        if student and not (student.cpf and student.cpf.strip()):
            cpf_from_docuseal = get_submission_cpf(submission_id)
            if cpf_from_docuseal:
                student.cpf = cpf_from_docuseal
                student.updated_at = datetime.utcnow()
                session.add(student)
                _log.info(
                    "Contrato %s: CPF %s persistido em student.cpf via DocuSeal.",
                    contract.id, cpf_from_docuseal,
                )

        # Guarda a via assinada + log de auditoria em /uploads. Isolado em
        # try/except de propósito: a assinatura já é válida no DocuSeal, então
        # falhar ao copiar o arquivo NÃO pode impedir a ativação do contrato.
        # O script scripts/backfill_signed_contracts.py recupera o que faltar.
        try:
            signed_rel = contract_service.store_signed_documents(contract)
            if signed_rel:
                contract.signed_pdf_path = signed_rel
                session.add(contract)
        except Exception as exc:
            _log.warning(
                "Contrato %s: falha ao salvar PDF assinado do DocuSeal: %s",
                contract.id, exc,
            )

        session.commit()
        _log.info("Contrato %s assinado e ativado via webhook DocuSeal.", contract.id)

        try:
            archive_cloned_template_for_contract(submission_id, template_id=contract.docuseal_template_id)
        except Exception as exc:
            _log.warning("Falha ao arquivar template DocuSeal pós-assinatura: %s", exc)

        try:
            notification_service.send_contract_signed_email(
                contract_id=contract.id,
                tenant_id=contract.tenant_id,
                session=session,
            )
        except Exception as exc:
            _log.warning("Falha ao enviar notificação de contrato assinado %s: %s", contract.id, exc)

    return {"ok": True}


# ---------------------------------------------------------------------------
# GET /contracts/{id}
# ---------------------------------------------------------------------------

@router.get("/{contract_id}", response_model=ContractRead)
def get_contract(contract_id: int, session: SessionDep, current_user: StaffUser):
    contract = _handle(lambda: contract_service.get_contract(contract_id, current_user.tenant_id, session))
    student = session.get(Student, contract.student_id)
    return build_contract_read(contract, student)


# ---------------------------------------------------------------------------
# PATCH /contracts/{id} — editar rascunho + regenerar PDF
# ---------------------------------------------------------------------------

@router.patch("/{contract_id}", response_model=ContractRead)
def update_contract(contract_id: int, payload: ContractUpdate, session: SessionDep, current_user: OwnerOrAdmin):
    from app.models.student import Student
    tenant_id = current_user.tenant_id
    contract = _handle(lambda: contract_service.get_contract(contract_id, tenant_id, session))

    if contract.status != ContractStatus.DRAFT:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Apenas contratos em rascunho podem ser editados.")

    if payload.clear_valid_until:
        contract.valid_until = None
    elif payload.valid_until is not None:
        contract.valid_until = payload.valid_until
    if payload.notes is not None:
        contract.notes = payload.notes or None
    if payload.teacher_name is not None:
        contract.teacher_name = payload.teacher_name or None
    if payload.class_platform is not None:
        contract.class_platform = payload.class_platform or None
    if payload.class_weekday is not None:
        contract.class_weekday = payload.class_weekday or None
    if payload.class_time is not None:
        contract.class_time = payload.class_time or None
    contract.updated_at = datetime.utcnow()
    session.add(contract)
    session.flush()

    student = _handle(lambda: get_student(contract.student_id, tenant_id, session))
    site = session.exec(select(SiteContent).where(SiteContent.tenant_id == tenant_id)).first()
    tenant = session.get(Tenant, tenant_id)
    school_name = _resolve_school_name(tenant, site)

    if not contract.modality:
        first_active = session.exec(
            select(ContractModality)
            .where(ContractModality.tenant_id == tenant_id, ContractModality.is_active == True)
            .order_by(ContractModality.sort_order, ContractModality.id)
        ).first()
        modality = first_active.label if first_active else "VIP – 1 aula semanal"
    else:
        modality = contract.modality

    try:
        pdf_path = generate_contract_pdf(
            contract_id=contract.id, tenant_id=tenant_id, title=contract.title,
            school_name=school_name,
            school_cnpj=tenant.cnpj if tenant else None,
            school_phone=tenant.phone if tenant else None,
            school_email=tenant.contact_email if tenant else None,
            school_city=tenant.address_city if tenant else None,
            school_state=tenant.address_state if tenant else None,
            student_name=student.full_name, student_email=student.email,
            student_phone=student.phone, student_cpf=student.cpf,
            **_student_pdf_kwargs(student),
            service_description=contract.service_description, modality=modality,
            teacher_name=contract.teacher_name, class_platform=contract.class_platform,
            class_weekday=contract.class_weekday, class_time=contract.class_time,
            session_duration_minutes=contract.session_duration_minutes,
            format_online=contract.format_online,
            valid_from=contract.valid_from, valid_until=contract.valid_until,
            monthly_value=contract.monthly_value, billing_day=contract.billing_day,
            punctuality_discount_percent=contract.punctuality_discount_percent,
            interest_rate=contract.interest_rate, fine_rate=contract.fine_rate,
            cancellation_fee_percent=contract.cancellation_fee_percent,
            notice_days=contract.notice_days,
            jurisdiction_city=contract.jurisdiction_city or (tenant.address_city if tenant else None),
            notes=contract.notes, generated_on=today_sp(),
        )
        contract.pdf_path = pdf_path
    except Exception as exc:
        _log.warning("Falha ao regenerar PDF do contrato %s: %s", contract.id, exc)

    session.commit()
    session.refresh(contract)
    return build_contract_read(contract, student)


# ---------------------------------------------------------------------------
# PATCH /contracts/{id}/status
# ---------------------------------------------------------------------------

@router.patch("/{contract_id}/status", response_model=ContractRead)
def update_contract_status(contract_id: int, payload: ContractStatusUpdate, session: SessionDep, current_user: OwnerOrAdmin):
    return _handle(lambda: contract_service.update_contract_status(contract_id, current_user.tenant_id, payload, session))


# ---------------------------------------------------------------------------
# GET /contracts/{id}/download
# ---------------------------------------------------------------------------

@router.get("/{contract_id}/download")
def download_contract_pdf(contract_id: int, session: SessionDep, current_user: StaffUser):
    contract = _handle(lambda: contract_service.get_contract(contract_id, current_user.tenant_id, session))
    if not contract.pdf_path:
        raise HTTPException(status_code=404, detail="PDF ainda não foi gerado para este contrato.")
    pdf_file = _validate_pdf_path(contract.pdf_path)
    if not pdf_file.exists():
        raise HTTPException(status_code=404, detail="Arquivo PDF não encontrado no servidor.")
    safe_title = "".join(c for c in contract.title if c.isalnum() or c in " -_").strip()
    return FileResponse(path=str(pdf_file), media_type="application/pdf", filename=f"Contrato_{safe_title}.pdf")


# ---------------------------------------------------------------------------
# GET /contracts/{id}/download-original — arquivo original de contrato importado
# ---------------------------------------------------------------------------

@router.get("/{contract_id}/download-original")
def download_contract_original(contract_id: int, session: SessionDep, current_user: StaffUser):
    """Devolve o arquivo original que foi importado externamente (PDF assinado
    fora da plataforma). Só faz sentido para `source == 'imported'`. Mantemos
    endpoint separado de /download (que serve o PDF gerado internamente) pra
    não acoplar semânticas."""
    contract = _handle(lambda: contract_service.get_contract(contract_id, current_user.tenant_id, session))
    if contract.source != "imported" or not contract.imported_file_path:
        raise HTTPException(status_code=404, detail="Este contrato não tem arquivo original importado.")
    pdf_file = _validate_pdf_path(contract.imported_file_path)
    if not pdf_file.exists():
        raise HTTPException(status_code=404, detail="Arquivo original não encontrado no servidor.")
    # Preserva o nome do arquivo original quando disponível.
    safe_title = "".join(c for c in contract.title if c.isalnum() or c in " -_").strip()
    download_name = contract.imported_file_original_name or f"Contrato_{safe_title}.pdf"
    return FileResponse(path=str(pdf_file), media_type="application/pdf", filename=download_name)


# ---------------------------------------------------------------------------
# GET /contracts/{id}/download-signed — via assinada devolvida pelo DocuSeal
# ---------------------------------------------------------------------------

@router.get("/{contract_id}/download-signed")
def download_contract_signed(
    contract_id: int,
    session: SessionDep,
    current_user: StaffUser,
    audit: bool = Query(False, description="Baixa o log de auditoria em vez do contrato."),
):
    """Devolve o PDF assinado que o DocuSeal gerou (com a assinatura estampada).

    Separado de /download, que serve a via EM BRANCO gerada por nós e enviada
    para assinatura — os dois arquivos coexistem de propósito.

    `?audit=true` devolve o log de auditoria do DocuSeal (IP, data/hora e
    dispositivo do signatário), que é a peça que sustenta a validade da
    assinatura eletrônica nos termos da MP 2.200-2/2001.
    """
    contract = _handle(lambda: contract_service.get_contract(contract_id, current_user.tenant_id, session))
    if not contract.signed_pdf_path:
        raise HTTPException(status_code=404, detail="Este contrato ainda não foi assinado.")

    path = contract.signed_pdf_path
    if audit:
        # Convenção definida em _store_signed_documents: o log de auditoria
        # mora ao lado do assinado, trocando o sufixo _signed.pdf por _audit.pdf.
        path = path.replace("_signed.pdf", "_audit.pdf")

    pdf_file = _validate_pdf_path(path)
    if not pdf_file.exists():
        detail = (
            "Log de auditoria não encontrado no servidor."
            if audit else "Arquivo assinado não encontrado no servidor."
        )
        raise HTTPException(status_code=404, detail=detail)

    safe_title = "".join(c for c in contract.title if c.isalnum() or c in " -_").strip()
    prefix = "Auditoria" if audit else "Contrato_Assinado"
    return FileResponse(
        path=str(pdf_file),
        media_type="application/pdf",
        filename=f"{prefix}_{safe_title}.pdf",
    )


# ---------------------------------------------------------------------------
# POST /contracts/{id}/send — enviar para DocuSeal
# ---------------------------------------------------------------------------

@router.post("/{contract_id}/send", response_model=ContractRead)
def send_contract_for_signing(
    contract_id: int,
    session: SessionDep,
    current_user: OwnerOrAdmin,
    notify_email: bool = True,
    notify_whatsapp: bool = True,
):
    """
    Cria a submission no DocuSeal e notifica o aluno com o link.

    `notify_email`/`notify_whatsapp` (query params) permitem ao operador
    desligar um canal específico — útil para aluno sem WhatsApp, aluno que
    pediu só email, ou escolas com WAHA não pareado. Defaults preservam o
    comportamento anterior (envia ambos).

    Ao menos UM canal precisa estar ligado — caso contrário o contrato seria
    enviado ao DocuSeal e ficaria SENT sem o aluno ser notificado (silent loss).
    """
    if not notify_email and not notify_whatsapp:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Selecione pelo menos um canal (e-mail ou WhatsApp) para notificar o aluno.",
        )
    if not notify_email and not waha_service.is_available():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=WHATSAPP_UNAVAILABLE_MSG)

    # SELECT FOR UPDATE: garante que apenas uma requisição simultânea processa este contrato.
    # Previne envio duplicado para o DocuSeal caso dois requests cheguem ao mesmo tempo.
    contract = session.exec(
        select(Contract)
        .where(Contract.id == contract_id, Contract.tenant_id == current_user.tenant_id, Contract.is_active == True)
        .with_for_update()
    ).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contrato não encontrado.")

    if contract.status != ContractStatus.DRAFT:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Apenas contratos em rascunho podem ser enviados para assinatura.")
    if contract.docuseal_doc_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Este contrato já foi enviado para assinatura digital.")
    if not contract.pdf_path:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="PDF do contrato ainda não foi gerado.")

    student = _handle(lambda: get_student(contract.student_id, current_user.tenant_id, session))
    if not student.email:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="O aluno não tem e-mail cadastrado.")

    pdf_file = _validate_pdf_path(contract.pdf_path)
    if not pdf_file.exists():
        raise HTTPException(status_code=404, detail="Arquivo PDF não encontrado no servidor.")

    try:
        submission_id, sign_url, cloned_template_id = create_submission(
            signer_name=student.full_name,
            signer_email=student.email,
            pdf_path=pdf_file,
            contract_title=contract.title,
        )
    except Exception as exc:
        _log.error("DocuSeal create_submission falhou para contrato %s: %s", contract_id, exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Erro ao enviar contrato para assinatura: {exc}")

    contract.docuseal_doc_id = str(submission_id)
    contract.docuseal_sign_url = sign_url
    contract.docuseal_template_id = cloned_template_id
    contract.status = ContractStatus.SENT
    contract.updated_at = datetime.utcnow()
    session.add(contract)
    session.commit()
    session.refresh(contract)

    # Resposta serializada AGORA — antes de qualquer side-effect que possa
    # invalidar a session (rollback após FK violation no notification_logs,
    # etc.). Garante 200 + dados corretos mesmo se as notificações falharem.
    response = build_contract_read(contract, student)

    # Notifica o aluno com o link de assinatura (DocuSeal está com send_email=False;
    # o Bazarof envia email + WhatsApp brandeados). Best-effort: falha em um canal
    # não aborta o outro, e nenhum dos dois aborta a operação. O operador pode
    # desligar canais via query params (notify_email / notify_whatsapp).
    if notify_email:
        try:
            notification_service.send_contract_signature_request_email(
                contract_id=contract.id, tenant_id=current_user.tenant_id,
                user_id=current_user.id, session=session,
            )
        except Exception as exc:
            _log.warning("Falha ao enviar email de assinatura do contrato %s: %s", contract_id, exc)
            try: session.rollback()
            except Exception: pass  # noqa: BLE001
    # WhatsApp indisponível (sessão WAHA fora de WORKING) → pula o canal em vez
    # de gravar FAILED e segurar a requisição; o e-mail já carrega o link.
    if notify_whatsapp and student.phone and waha_service.is_available():
        try:
            notification_service.send_contract_signature_request_whatsapp(
                contract_id=contract.id, tenant_id=current_user.tenant_id,
                user_id=current_user.id, session=session,
            )
        except Exception as exc:
            _log.warning("Falha ao enviar WhatsApp de assinatura do contrato %s: %s", contract_id, exc)
            try: session.rollback()
            except Exception: pass  # noqa: BLE001

    return response


# ---------------------------------------------------------------------------
# POST /contracts/{id}/resend — reenvia link de assinatura existente
# ---------------------------------------------------------------------------

@router.post("/{contract_id}/resend", response_model=ContractRead)
def resend_contract_notification(
    contract_id: int,
    session: SessionDep,
    current_user: OwnerOrAdmin,
    notify_email: bool = True,
    notify_whatsapp: bool = True,
):
    """
    Reenvia ao aluno o link de assinatura já existente (sem criar nova submission
    no DocuSeal). Útil quando a notificação original falhou (SMTP/WAHA caídos) ou
    o aluno apagou o e-mail.

    Requer contrato SENT com `docuseal_sign_url` (já enviado ao DocuSeal). Cada
    chamada grava nova linha em `notification_logs` — visibilidade total.
    """
    if not notify_email and not notify_whatsapp:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Selecione pelo menos um canal (e-mail ou WhatsApp) para reenviar.",
        )

    contract = session.exec(
        select(Contract)
        .where(Contract.id == contract_id, Contract.tenant_id == current_user.tenant_id, Contract.is_active == True)
    ).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contrato não encontrado.")
    if not contract.docuseal_sign_url:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Contrato ainda não foi enviado para assinatura. Use /send primeiro.",
        )
    if contract.status not in (ContractStatus.SENT, ContractStatus.SIGNED, ContractStatus.ACTIVE):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Não é possível reenviar contrato em '{contract.status.value}'.",
        )

    # Defesa em profundidade: se o sign_url no banco ainda tem host antigo
    # (ex.: contrato legado pré-fix de rebrand), corrige in-place antes de
    # enviar o e-mail. Slug é estável; trocar só o host preserva o destino.
    from app.services.docuseal import _ensure_public_host
    fixed_url = _ensure_public_host(contract.docuseal_sign_url, contract.docuseal_sign_url.rsplit("/", 1)[-1] if "/" in contract.docuseal_sign_url else None)
    if fixed_url != contract.docuseal_sign_url:
        contract.docuseal_sign_url = fixed_url
        contract.updated_at = datetime.utcnow()
        session.add(contract)
        session.commit()
        session.refresh(contract)

    student = _handle(lambda: get_student(contract.student_id, current_user.tenant_id, session))

    # Valida AMBOS os canais antes de enviar qualquer um. Sem isso, marcar e-mail+WhatsApp
    # num aluno sem telefone manda o e-mail e depois aborta com 422 — operador clica de
    # novo achando que não enviou nada e o aluno recebe dois e-mails.
    if notify_email and not student.email:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="O aluno não tem e-mail cadastrado.")
    if notify_whatsapp and not student.phone:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="O aluno não tem telefone cadastrado.")
    if notify_whatsapp and not waha_service.is_available():
        if not notify_email:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=WHATSAPP_UNAVAILABLE_MSG)
        notify_whatsapp = False

    if notify_email:
        try:
            notification_service.send_contract_signature_request_email(
                contract_id=contract.id, tenant_id=current_user.tenant_id,
                user_id=current_user.id, session=session,
            )
        except Exception as exc:
            _log.warning("Falha ao reenviar email do contrato %s: %s", contract_id, exc)
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                pass

    if notify_whatsapp:
        try:
            notification_service.send_contract_signature_request_whatsapp(
                contract_id=contract.id, tenant_id=current_user.tenant_id,
                user_id=current_user.id, session=session,
            )
        except Exception as exc:
            _log.warning("Falha ao reenviar WhatsApp do contrato %s: %s", contract_id, exc)
            try:
                session.rollback()
            except Exception:  # noqa: BLE001
                pass

    session.refresh(contract)
    return build_contract_read(contract, student)


# ---------------------------------------------------------------------------
# GET /contracts/{id}/notifications — histórico de envios
# ---------------------------------------------------------------------------

@router.get("/{contract_id}/notifications")
def list_contract_notifications(
    contract_id: int,
    session: SessionDep,
    current_user: StaffUser,
):
    """
    Retorna o histórico de notificações de assinatura enviadas para este contrato
    (canal, status, destinatário, erro, timestamp). Usado pela UI para mostrar
    se o aluno recebeu o link.
    """
    contract = session.exec(
        select(Contract).where(Contract.id == contract_id, Contract.tenant_id == current_user.tenant_id)
    ).first()
    if not contract:
        raise HTTPException(status_code=404, detail="Contrato não encontrado.")

    from app.models.notification import NotificationLog, NotificationTemplate
    logs = session.exec(
        select(NotificationLog)
        .where(
            NotificationLog.tenant_id == current_user.tenant_id,
            NotificationLog.template == NotificationTemplate.CONTRACT_SIGNATURE_REQUEST,
            NotificationLog.ref_type == "contract",
            NotificationLog.ref_id == contract_id,
        )
        .order_by(NotificationLog.sent_at.desc())
    ).all()

    return [
        {
            "id": log.id,
            "channel": log.channel.value,
            "status": log.status.value,
            "recipient_email": log.recipient_email,
            "recipient_phone": log.recipient_phone,
            "error_detail": log.error_detail,
            "sent_at": log.sent_at.isoformat() if log.sent_at else None,
        }
        for log in logs
    ]


# ---------------------------------------------------------------------------
# DELETE /contracts/{id}  (mantém compat — só DRAFT/SENT)
# POST   /contracts/{id}/cancel  (soft cancel em qualquer status ativo)
# ---------------------------------------------------------------------------

@router.delete("/{contract_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_contract(contract_id: int, session: SessionDep, current_user: OwnerOrAdmin):
    """Compat: exclui contrato em DRAFT/SENT (soft via is_active=False). SIGNED/ACTIVE → 409."""
    _handle(lambda: contract_service.delete_contract(contract_id, current_user.tenant_id, session))


from app.schemas.lifecycle import CancelContractRequest
from app.services import lifecycle_service


@router.post("/{contract_id}/cancel", response_model=ContractRead)
def cancel_contract_endpoint(
    contract_id: int,
    body: CancelContractRequest,
    session: SessionDep,
    current_user: OwnerOrAdmin,
):
    """Cancela um contrato em qualquer status ativo (DRAFT/SENT/SIGNED/ACTIVE)."""
    contract = _handle(lambda: contract_service.get_contract(contract_id, current_user.tenant_id, session))
    if contract.status in (ContractStatus.CANCELLED, ContractStatus.EXPIRED):
        raise HTTPException(
            status_code=400,
            detail=f"Contrato já está em '{contract.status.value}'.",
        )
    lifecycle_service.cancel_contract_soft(
        contract,
        reason_category=body.reason_category,
        reason_text=body.reason_text,
        session=session,
    )
    session.commit()
    session.refresh(contract)
    student = session.get(Student, contract.student_id)
    return build_contract_read(contract, student)
