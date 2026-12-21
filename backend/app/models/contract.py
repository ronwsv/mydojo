from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class ContractStatus(str, Enum):
    DRAFT = "draft"          # Gerado, ainda não enviado
    SENT = "sent"            # Enviado para assinatura
    SIGNED = "signed"        # Assinado pelo aluno
    ACTIVE = "active"        # Em vigor
    CANCELLED = "cancelled"  # Cancelado
    EXPIRED = "expired"      # Vencido


class Contract(SQLModel, table=True):
    """
    Contrato formal entre a escola e o aluno.
    Gerado a partir dos dados do Student; PDF salvo em disco.
    """

    __tablename__ = "contracts"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Multi-tenant (obrigatório)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    created_by: int = Field(foreign_key="users.id")

    # Identificação
    title: str  # ex: "Contrato Mensal — João Silva — Jan/2025"

    # Status do ciclo de vida
    status: ContractStatus = Field(default=ContractStatus.DRAFT)

    # Snapshot dos termos no momento da geração (financeiro)
    contract_type: str  # monthly | package | single
    monthly_value: Optional[float] = None
    lesson_value: Optional[float] = None
    package_lessons: Optional[int] = None
    billing_day: Optional[int] = None

    # Snapshot dos termos no momento da geração (PDF/serviço)
    # Preservados para que regenerações do PDF não alterem o conteúdo original.
    service_description: str = Field(default="Inglês")
    modality: Optional[str] = None           # label da modalidade (ex: "VIP – 1 aula semanal")
    teacher_name: Optional[str] = None       # professor(a) designado(a) (Anexo I)
    class_platform: Optional[str] = None     # plataforma (Google Meet/Zoom/Teams)
    class_weekday: Optional[str] = None       # dia da semana do Horário Reservado
    class_time: Optional[str] = None          # horário reservado (ex: "19:00")
    session_duration_minutes: int = Field(default=60)
    format_online: bool = Field(default=True)
    jurisdiction_city: Optional[str] = None
    punctuality_discount_percent: Optional[float] = None
    interest_rate: Optional[float] = None
    fine_rate: Optional[float] = None

    # Cláusula de rescisão
    cancellation_fee_percent: float = Field(default=30.0)  # % sobre meses restantes
    notice_days: int = Field(default=30)                    # aviso prévio mínimo

    # Vigência
    valid_from: date
    valid_until: Optional[date] = None  # None = indeterminado
    renewal_alert_days: int = Field(default=30)

    # Arquivo gerado
    pdf_path: Optional[str] = None  # caminho relativo em /uploads/contracts/

    # PDF assinado devolvido pelo DocuSeal (com a assinatura estampada).
    # Distinto de pdf_path, que guarda a versão EM BRANCO gerada por nós e é
    # o que vai pro DocuSeal. Preenchido pelo webhook ao concluir a assinatura.
    # O log de auditoria fica ao lado, com sufixo `_audit.pdf`.
    signed_pdf_path: Optional[str] = None

    # Integração DocuSeal (assinatura digital)
    docuseal_doc_id: Optional[str] = None
    docuseal_sign_url: Optional[str] = None
    docuseal_template_id: Optional[int] = None  # clone temporário; arquivado pós-assinatura
    signed_at: Optional[datetime] = None

    # Observações livres
    notes: Optional[str] = None

    # Cancelamento (auditoria)
    cancelled_at: Optional[datetime] = None
    cancel_reason_category: Optional[str] = Field(default=None, index=True)
    cancel_reason: Optional[str] = None

    # ------------------------------------------------------------------
    # Importação externa
    # ------------------------------------------------------------------
    # Diferencia contrato gerado pela plataforma vs importado de fora
    # (PDF já assinado externamente). Default 'internal' preserva
    # semântica de contratos pré-existentes na migração.
    # Valores válidos: "internal" | "imported".
    source: str = Field(default="internal", index=True)

    # Preenchidos só quando source == "imported".
    imported_at: Optional[datetime] = None
    imported_file_path: Optional[str] = None
    imported_file_original_name: Optional[str] = None

    # Partes "livres" do contrato externo — o internal sempre usa
    # tenant.name (escola) e student.full_name. Importados podem ter
    # razão social/CPF de quem assinou fora; registramos como texto.
    external_contractor_name: Optional[str] = None
    external_contractee_name: Optional[str] = None
    external_total_value: Optional[float] = None

    # Controle
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
