from datetime import date, datetime
from enum import Enum
from typing import TYPE_CHECKING, List, Optional

from sqlmodel import Field, Relationship, SQLModel

from app.core.timezone import today_sp

if TYPE_CHECKING:
    from app.models.user import User


class Modality(str, Enum):
    JIU_JITSU = "jiu_jitsu"
    JUDO = "judo"
    KARATE = "karate"
    MUAY_THAI = "muay_thai"
    TAEKWONDO = "taekwondo"
    BOXE = "boxe"
    MMA = "mma"
    KUNG_FU = "kung_fu"
    CAPOEIRA = "capoeira"
    OTHER = "other"


class Belt(str, Enum):
    # shortcut: lista única de cores para todas as artes; trocar por tabela de graduação configurável por escola
    BRANCA = "branca"
    CINZA = "cinza"
    AMARELA = "amarela"
    LARANJA = "laranja"
    VERDE = "verde"
    AZUL = "azul"
    ROXA = "roxa"
    VERMELHA = "vermelha"
    MARROM = "marrom"
    PRETA = "preta"


class ContractType(str, Enum):
    MONTHLY = "monthly"    # Mensalidade fixa
    PACKAGE = "package"    # Pacote de aulas (ex: 8 aulas por R$600)
    SINGLE = "single"      # Aula avulsa


class StudentStatus(str, Enum):
    ACTIVE = "active"          # Ativo e em dia
    PAUSED = "paused"          # Pausa temporária
    DEFAULTER = "defaulter"    # Inadimplente
    INACTIVE = "inactive"      # Inativo / encerrado


class Student(SQLModel, table=True):
    """
    Aluno vinculado a um tenant da plataforma MyDojo.
    Isolamento total por tenant_id — nunca expor dados entre tenants.
    """

    __tablename__ = "students"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Multi-tenant (obrigatório, nunca Optional em produção)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    # Dados básicos
    full_name: str = Field(index=True)
    email: Optional[str] = Field(default=None, index=True)
    phone: Optional[str] = None
    avatar_url: Optional[str] = None
    birth_date: Optional[date] = None

    # Modalidade e graduação
    modality: Modality = Field(default=Modality.JIU_JITSU)
    belt: Belt = Field(default=Belt.BRANCA)
    belt_updated_at: Optional[datetime] = None  # Para rastrear evolução

    # Contrato
    contract_type: ContractType = Field(default=ContractType.MONTHLY)
    monthly_value: Optional[float] = None   # Para MONTHLY
    lesson_value: Optional[float] = None    # Para PACKAGE / SINGLE
    package_lessons: Optional[int] = None   # Qtd de aulas no pacote
    billing_day: int = Field(default=5)     # Dia do mês para cobrança (1-28)

    # Status
    status: StudentStatus = Field(default=StudentStatus.ACTIVE, index=True)
    # today_sp() — entre 21h e 00h SP, datetime.utcnow().date() já é "amanhã"
    # e aluno cadastrado à noite ficava com start_date errado.
    start_date: Optional[date] = Field(default_factory=today_sp)

    # Pedagogia e preferências (texto livre)
    pedagogical_notes: Optional[str] = None
    preferred_schedule: Optional[str] = None
    interests: Optional[str] = None  # JSON serializado: ["negócios", "viagens"]

    # Dados cadastrais para cobrança (Asaas exige CPF/endereço para boleto/PIX)
    cpf: Optional[str] = None                     # CPF do aluno (11 dígitos sem formatação)
    rg: Optional[str] = None                      # RG do aluno (identificação no contrato)
    address_zip: Optional[str] = None             # CEP
    address_street: Optional[str] = None          # Rua/Logradouro
    address_number: Optional[str] = None          # Número
    address_neighborhood: Optional[str] = None    # Bairro
    address_complement: Optional[str] = None      # Complemento
    address_city: Optional[str] = None            # Cidade
    address_state: Optional[str] = None           # UF (2 letras)

    # Responsável financeiro (para menores ou quando outra pessoa paga)
    responsible_name: Optional[str] = None
    responsible_cpf: Optional[str] = None         # CPF ou CNPJ do responsável
    responsible_phone: Optional[str] = None
    responsible_email: Optional[str] = None

    # Configurações padrão de cobrança (usadas na geração de faturas)
    weekly_frequency: Optional[int] = None        # Aulas por semana (1-7)
    default_interest_rate: Optional[float] = None # Juros mensais em % (ex: 1.0 = 1%)
    default_fine_rate: Optional[float] = None     # Multa em % (ex: 2.0 = 2%)
    default_discount_rate: Optional[float] = None # Desconto antecipado em %
    default_discount_days: Optional[int] = None   # Dias antes do vencimento para desconto

    # Integração com gateway de pagamento (preenchido no Módulo 3)
    asaas_customer_id: Optional[str] = Field(default=None, unique=True)

    # Área do aluno (Módulo 10)
    hashed_password: Optional[str] = None          # None = sem acesso ao portal
    last_login: Optional[datetime] = None

    # Arquivamento (auditoria do encerramento de vínculo)
    archived_at: Optional[datetime] = None
    archive_reason_category: Optional[str] = Field(default=None, index=True)
    archive_reason: Optional[str] = None

    # Controle
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    # Relacionamentos
    notes: List["StudentNote"] = Relationship(back_populates="student")
    materials: List["StudentMaterial"] = Relationship(back_populates="student")


class StudentNote(SQLModel, table=True):
    """
    Nota rápida pós-aula vinculada a um aluno.
    Suporta tags livres: gramática, pronúncia, dever_de_casa, etc.
    """

    __tablename__ = "student_notes"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Isolamento multi-tenant (index para queries por tenant)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    created_by: int = Field(foreign_key="users.id")  # Usuário que criou a nota

    # Conteúdo
    content: str
    tags: Optional[str] = None        # JSON serializado: ["gramática", "pronúncia"]
    lesson_date: Optional[date] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)

    # Relacionamentos
    student: Optional["Student"] = Relationship(back_populates="notes")


class StudentMaterial(SQLModel, table=True):
    """Link externo (Google Drive, PDF, vídeo, etc.) compartilhado pelo professor com o aluno."""

    __tablename__ = "student_materials"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    created_by: int = Field(foreign_key="users.id")

    title: str
    url: str
    description: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)

    # Relacionamentos
    student: Optional["Student"] = Relationship(back_populates="materials")
