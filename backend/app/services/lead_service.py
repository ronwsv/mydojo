"""
Serviço de CRM — lógica de negócio de leads desacoplada do router.

Responsabilidades:
  - CRUD de leads com isolamento multi-tenant
  - Criação automática de lead a partir de ContactMessage do site
  - Conversão de lead em aluno via enroll_student()
"""

from datetime import datetime

from sqlmodel import Session, select

from app.models.lead import Lead, LeadSource, LeadStage
from app.models.site import ContactMessage
from app.schemas.crm import LeadCreate, LeadConvertRequest, LeadUpdate
from app.schemas.students import EnrollRequest
from app.services import student_service


# ---------------------------------------------------------------------------
# Erros de domínio
# ---------------------------------------------------------------------------

class LeadError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# ---------------------------------------------------------------------------
# Busca
# ---------------------------------------------------------------------------

def get_lead(lead_id: int, tenant_id: int, session: Session) -> Lead:
    lead = session.exec(
        select(Lead).where(
            Lead.id == lead_id,
            Lead.tenant_id == tenant_id,
            Lead.is_active == True,
        )
    ).first()
    if not lead:
        raise LeadError("Lead não encontrado.", status_code=404)
    return lead


# ---------------------------------------------------------------------------
# Criação manual
# ---------------------------------------------------------------------------

def create_lead(body: LeadCreate, tenant_id: int, user_id: int, session: Session) -> Lead:
    lead = Lead(
        tenant_id=tenant_id,
        full_name=body.full_name,
        email=body.email,
        phone=body.phone,
        stage=body.stage,
        source=body.source,
        language=body.language,
        notes=body.notes,
        created_by=user_id,
    )
    session.add(lead)
    session.commit()
    session.refresh(lead)
    return lead


# ---------------------------------------------------------------------------
# Atualização
# ---------------------------------------------------------------------------

def update_lead(lead: Lead, body: LeadUpdate, session: Session) -> Lead:
    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(lead, field, value)
    lead.updated_at = datetime.utcnow()
    session.add(lead)
    session.commit()
    session.refresh(lead)
    return lead


# ---------------------------------------------------------------------------
# Arquivamento (soft delete)
# ---------------------------------------------------------------------------

def archive_lead(lead: Lead, session: Session) -> None:
    lead.is_active = False
    lead.updated_at = datetime.utcnow()
    session.add(lead)
    session.commit()


# ---------------------------------------------------------------------------
# Criação automática a partir de ContactMessage (site vitrine)
# ---------------------------------------------------------------------------

def create_lead_from_contact(msg: ContactMessage, session: Session) -> Lead:
    """
    Cria um Lead com stage=NOVO e source=SITE a partir de uma ContactMessage.
    Chamado automaticamente pelo endpoint POST /site/contact.
    """
    lead = Lead(
        tenant_id=msg.tenant_id,
        full_name=msg.name,
        email=msg.email,
        phone=msg.phone,
        stage=LeadStage.NOVO,
        source=LeadSource.SITE,
        notes=msg.message,
        contact_message_id=msg.id,
        created_by=None,
    )
    session.add(lead)
    session.commit()
    session.refresh(lead)
    return lead


# ---------------------------------------------------------------------------
# Conversão Lead → Aluno
# ---------------------------------------------------------------------------

def convert_to_student(lead: Lead, body: LeadConvertRequest, tenant_id: int, user_id: int, session: Session):
    """
    Converte um Lead em Aluno via enroll_student().
    Atualiza o lead com stage=FECHADO e converted_student_id.
    Retorna EnrollResponse.
    """
    if lead.stage == LeadStage.FECHADO:
        raise LeadError("Este lead já foi convertido em aluno.")

    enroll_req = EnrollRequest(
        full_name=lead.full_name,
        email=lead.email,
        phone=lead.phone,
        language=lead.language or "english",
        level=body.level,
        start_date=body.start_date,
        weekly_frequency=body.weekly_frequency,
        contract_type=body.contract_type,
        monthly_value=body.monthly_value,
        lesson_value=body.lesson_value,
        package_lessons=body.package_lessons,
        billing_day=body.billing_day,
        first_due_date=body.first_due_date,
        billing_type=body.billing_type,
        num_invoices=body.num_invoices,
    )

    result = student_service.enroll_student(enroll_req, tenant_id, session)

    lead.stage = LeadStage.FECHADO
    lead.converted_student_id = result.student.id
    lead.updated_at = datetime.utcnow()
    session.add(lead)
    session.commit()

    return result
