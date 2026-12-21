from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.financial import BillingType
from app.models.student import (
    ContractType,
    Language,
    LanguageLevel,
    StudentStatus,
)
from app.schemas import (
    TEXT_LINE_MAX,
    TEXT_LONG_MAX,
    TEXT_NAME_MAX,
    TEXT_PARAGRAPH_MAX,
    TEXT_SHORT_MAX,
    sanitize_text,
)


def _normalize_cpf_cnpj(v: Optional[str]) -> Optional[str]:
    """Normaliza CPF (11) ou CNPJ (14) — só dígitos.

    Aceita entrada formatada (`123.456.789-00`, `12.345.678/0001-90`) ou crua.
    Rejeita comprimento errado pra prevenir lixo no banco que depois quebra
    no Asaas (`HTTP 400 CPF/CNPJ inválido`). Não valida dígito verificador
    porque o frontend não exige e o Asaas faz na hora da cobrança — UX preferiu
    deixar o usuário corrigir um typo só na primeira fatura.

    None / vazio → None (campo opcional).
    """
    if v is None:
        return None
    digits = "".join(c for c in v if c.isdigit())
    if not digits:
        return None
    if len(digits) not in (11, 14):
        raise ValueError("CPF deve ter 11 dígitos ou CNPJ 14 dígitos.")
    return digits


def _is_valid_cpf_dv(digits: str) -> bool:
    """Valida dígitos verificadores de CPF (11 dígitos só).

    Algoritmo padrão da RFB. Não aceita sequências (111.111.111-11 etc).
    Devolve False pra qualquer entrada que não seja 11 dígitos exatos.
    """
    if len(digits) != 11 or digits == digits[0] * 11:
        return False
    def calc(slice_len: int) -> int:
        total = sum(int(digits[i]) * (slice_len + 1 - i) for i in range(slice_len))
        mod = (total * 10) % 11
        return 0 if mod == 10 else mod
    return calc(9) == int(digits[9]) and calc(10) == int(digits[10])


def _validate_cpf_strict(v: str) -> str:
    """Normaliza + valida DV. Usado nos schemas onde CPF é obrigatório
    (auto-cadastro público e StudentCreate). Levanta ValueError se inválido."""
    digits = "".join(c for c in (v or "") if c.isdigit())
    if len(digits) != 11 or not _is_valid_cpf_dv(digits):
        raise ValueError("CPF inválido — confira os dígitos.")
    return digits


# ---------------------------------------------------------------------------
# Aluno
# ---------------------------------------------------------------------------

class StudentCreate(BaseModel):
    full_name: str = Field(..., max_length=TEXT_NAME_MAX)
    # Campos exigidos pelo Asaas pra criar customer e emitir cobrança.
    # Antes opcionais — resultado: alunos eram criados sem CPF/email/endereço
    # e a cobrança falhava ou era criada incompleta. Agora obrigatórios em
    # TODOS os 3 fluxos de cadastro (POST /students, enroll, auto-cadastro).
    email: str = Field(..., max_length=TEXT_NAME_MAX)
    phone: str = Field(..., max_length=TEXT_SHORT_MAX)
    birth_date: Optional[date] = None
    cpf: str = Field(..., max_length=TEXT_SHORT_MAX)
    rg: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)

    # Endereço (complemento continua opcional — apto/sala não obriga)
    address_zip: str = Field(..., max_length=TEXT_SHORT_MAX)
    address_street: str = Field(..., max_length=TEXT_NAME_MAX)
    address_number: str = Field(..., max_length=TEXT_SHORT_MAX)
    address_neighborhood: str = Field(..., max_length=TEXT_NAME_MAX)
    address_complement: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    address_city: str = Field(..., max_length=TEXT_NAME_MAX)
    address_state: str = Field(..., max_length=TEXT_SHORT_MAX)

    # Responsável financeiro
    responsible_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    responsible_cpf: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    responsible_phone: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    responsible_email: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)

    language: Language = Language.ENGLISH
    level: LanguageLevel = LanguageLevel.A1

    contract_type: ContractType = ContractType.MONTHLY
    monthly_value: Optional[float] = None
    lesson_value: Optional[float] = None
    package_lessons: Optional[int] = None
    billing_day: int = 5
    weekly_frequency: Optional[int] = None

    # Configurações de cobrança
    default_interest_rate: Optional[float] = None
    default_fine_rate: Optional[float] = None
    default_discount_rate: Optional[float] = None
    default_discount_days: Optional[int] = None

    pedagogical_notes: Optional[str] = Field(default=None, max_length=TEXT_LONG_MAX)
    preferred_schedule: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    interests: Optional[list[str]] = Field(default=None, max_length=20)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if len(v) < 2:
            raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v

    @field_validator(
        "pedagogical_notes",
        "preferred_schedule",
        "responsible_name",
        "address_street",
        "address_complement",
        "address_neighborhood",
        "address_city",
    )
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)

    @field_validator("cpf")
    @classmethod
    def _validate_cpf_with_dv(cls, v: str) -> str:
        # Obrigatório agora: aplica DV. Sem DV, lixo do tipo "00000000000"
        # entrava no banco, virava customer Asaas inválido e cobrança falhava.
        return _validate_cpf_strict(v)

    @field_validator("responsible_cpf")
    @classmethod
    def _normalize_responsible_cpf(cls, v):
        # Responsável segue opcional + apenas normalização (sem DV) — pode ser
        # CNPJ de empresa e a validação de CNPJ é mais complexa; deixa pro Asaas
        # validar na hora da criação do customer secundário.
        return _normalize_cpf_cnpj(v)

    @field_validator("email")
    @classmethod
    def _validate_email_format(cls, v: str) -> str:
        # Regex básico — Asaas/SendGrid validam na hora do envio, aqui só
        # blindamos contra typo óbvio ("aluno@" sem domínio).
        import re
        v = v.strip()
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", v):
            raise ValueError("E-mail inválido.")
        return v

    @field_validator("phone")
    @classmethod
    def _validate_phone(cls, v: str) -> str:
        digits = "".join(c for c in v if c.isdigit())
        if len(digits) < 8:
            raise ValueError("Telefone deve ter pelo menos 8 dígitos.")
        return v

    @field_validator("address_zip")
    @classmethod
    def _validate_zip(cls, v: str) -> str:
        digits = "".join(c for c in v if c.isdigit())
        if len(digits) != 8:
            raise ValueError("CEP deve ter 8 dígitos.")
        return digits  # armazena só os dígitos pra consistência

    @field_validator("address_state")
    @classmethod
    def _normalize_uf(cls, v: str) -> str:
        v = v.strip().upper()
        if len(v) != 2:
            raise ValueError("UF deve ter 2 letras.")
        return v

    @field_validator("address_street", "address_number", "address_neighborhood", "address_city")
    @classmethod
    def _validate_required_address_field(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("Campo de endereço obrigatório.")
        return v

    @field_validator("billing_day")
    @classmethod
    def validate_billing_day(cls, v: int) -> int:
        if not 1 <= v <= 28:
            raise ValueError("Dia de cobrança deve ser entre 1 e 28.")
        return v

    @field_validator("monthly_value", "lesson_value")
    @classmethod
    def validate_positive_value(cls, v: Optional[float]) -> Optional[float]:
        if v is not None and v <= 0:
            raise ValueError("Valor deve ser maior que zero.")
        return v

    @field_validator("weekly_frequency")
    @classmethod
    def validate_weekly_frequency(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not 1 <= v <= 7:
            raise ValueError("Frequência semanal deve ser entre 1 e 7.")
        return v


class StudentUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    email: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    phone: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    avatar_url: Optional[str] = None
    birth_date: Optional[date] = None
    cpf: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    rg: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)

    # Endereço
    address_zip: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    address_street: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    address_number: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    address_neighborhood: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    address_complement: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    address_city: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    address_state: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)

    # Responsável financeiro
    responsible_name: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)
    responsible_cpf: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    responsible_phone: Optional[str] = Field(default=None, max_length=TEXT_SHORT_MAX)
    responsible_email: Optional[str] = Field(default=None, max_length=TEXT_NAME_MAX)

    language: Optional[Language] = None
    level: Optional[LanguageLevel] = None

    contract_type: Optional[ContractType] = None
    monthly_value: Optional[float] = None
    lesson_value: Optional[float] = None
    package_lessons: Optional[int] = None
    billing_day: Optional[int] = None
    weekly_frequency: Optional[int] = None

    # Configurações de cobrança
    default_interest_rate: Optional[float] = None
    default_fine_rate: Optional[float] = None
    default_discount_rate: Optional[float] = None
    default_discount_days: Optional[int] = None

    status: Optional[StudentStatus] = None
    pedagogical_notes: Optional[str] = Field(default=None, max_length=TEXT_LONG_MAX)
    preferred_schedule: Optional[str] = Field(default=None, max_length=TEXT_LINE_MAX)
    interests: Optional[list[str]] = Field(default=None, max_length=20)

    @field_validator("billing_day")
    @classmethod
    def validate_billing_day(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not 1 <= v <= 28:
            raise ValueError("Dia de cobrança deve ser entre 1 e 28.")
        return v

    @field_validator(
        "full_name",
        "pedagogical_notes",
        "preferred_schedule",
        "responsible_name",
        "address_street",
        "address_complement",
        "address_neighborhood",
        "address_city",
    )
    @classmethod
    def _strip_html(cls, v):
        return sanitize_text(v)

    @field_validator("cpf", "responsible_cpf")
    @classmethod
    def _normalize_cpf(cls, v):
        return _normalize_cpf_cnpj(v)

    @field_validator("address_state")
    @classmethod
    def _normalize_uf(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip().upper()
        return v[:2] if v else None


class StudentRead(BaseModel):
    id: int
    tenant_id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    avatar_url: Optional[str]
    birth_date: Optional[date]
    cpf: Optional[str]
    rg: Optional[str] = None

    # Endereço
    address_zip: Optional[str]
    address_street: Optional[str]
    address_number: Optional[str]
    address_neighborhood: Optional[str]
    address_complement: Optional[str]
    address_city: Optional[str]
    address_state: Optional[str]

    # Responsável financeiro
    responsible_name: Optional[str]
    responsible_cpf: Optional[str]
    responsible_phone: Optional[str]
    responsible_email: Optional[str]

    language: Language
    level: LanguageLevel
    level_updated_at: Optional[datetime]
    contract_type: ContractType
    monthly_value: Optional[float]
    lesson_value: Optional[float]
    package_lessons: Optional[int]
    billing_day: int
    weekly_frequency: Optional[int]

    # Configurações de cobrança
    default_interest_rate: Optional[float]
    default_fine_rate: Optional[float]
    default_discount_rate: Optional[float]
    default_discount_days: Optional[int]

    status: StudentStatus
    start_date: Optional[date]
    pedagogical_notes: Optional[str]
    preferred_schedule: Optional[str]
    interests: Optional[list[str]]
    is_active: bool
    # Arquivamento / lifecycle
    archived_at: Optional[datetime] = None
    archive_reason_category: Optional[str] = None
    archive_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class StudentList(BaseModel):
    """Versão resumida para listagens — evita over-fetching."""
    id: int
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    responsible_name: Optional[str]
    responsible_phone: Optional[str]
    language: Language
    level: LanguageLevel
    status: StudentStatus
    contract_type: ContractType
    monthly_value: Optional[float]
    lesson_value: Optional[float]
    start_date: Optional[date]
    has_active_contract: bool = False
    # Exposto para a UI distinguir inativos "pendentes de ativação" de
    # "arquivados" — o endpoint /students já filtra is_active=True por padrão,
    # mas getStudent(id) pode trazer arquivados (?include_archived=true) que
    # caem em fluxos como o atalho "Ativar →".
    is_active: bool = True

    model_config = {"from_attributes": True}


class StudentStats(BaseModel):
    total: int
    active: int
    paused: int
    defaulters: int
    inactive: int


class StudentHealthStats(BaseModel):
    """Indicadores de saúde operacional da base de alunos."""
    total: int               # Total de alunos cadastrados ativos
    without_enrollment: int  # Sem matrícula (start_date is null)
    active: int              # Com status = active
    without_schedule: int    # Ativos sem aula agendada nos próximos 30 dias
    without_contract: int = 0  # Ativos com matrícula mas sem contrato ativo/pendente


# ---------------------------------------------------------------------------
# Notas pós-aula
# ---------------------------------------------------------------------------

class StudentNoteCreate(BaseModel):
    content: str = Field(..., max_length=TEXT_LONG_MAX)
    tags: Optional[list[str]] = Field(default=None, max_length=20)
    lesson_date: Optional[date] = None

    @field_validator("content")
    @classmethod
    def validate_content(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("Conteúdo da nota não pode ser vazio.")
        return v


class StudentNoteRead(BaseModel):
    id: int
    student_id: int
    created_by: int
    content: str
    tags: Optional[list[str]]
    lesson_date: Optional[date]
    created_at: datetime

    model_config = {"from_attributes": True}


class LevelUpdateRequest(BaseModel):
    level: LanguageLevel


class StudentMaterialCreate(BaseModel):
    title: str = Field(..., max_length=TEXT_NAME_MAX)
    url: str
    description: Optional[str] = Field(default=None, max_length=TEXT_PARAGRAPH_MAX)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        v = sanitize_text(v).strip()
        if not v:
            raise ValueError("Título não pode ser vazio.")
        return v

    @field_validator("description")
    @classmethod
    def _strip_html_desc(cls, v):
        return sanitize_text(v)

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        # Allowlist de protocolos (http/https) + tamanho máximo.
        # Bloqueia XSS via javascript:alert(1) renderizado em <a href>.
        from app.schemas import validate_safe_url
        return validate_safe_url(v)


class StudentMaterialRead(BaseModel):
    id: int
    student_id: int
    created_by: int
    title: str
    url: str
    description: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class StudentPortalMaterialRead(BaseModel):
    """Resposta para o portal do aluno — omite campos internos (created_by, student_id)."""
    id: int
    title: str
    url: str
    description: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Matrícula (wizard de nova matrícula)
# ---------------------------------------------------------------------------

class BirthdayStudent(BaseModel):
    id: int
    full_name: str
    birth_date: date
    phone: Optional[str]
    responsible_name: Optional[str]
    responsible_phone: Optional[str]

    model_config = {"from_attributes": True}


class EnrollRequest(BaseModel):
    """
    Wizard de nova matrícula: cria (ou reutiliza) um aluno e gera as faturas
    iniciais em uma única operação atômica.

    Campos de aluno: preenchidos quando student_id é None (novo aluno).
    Campos de matrícula e mensalidades: sempre obrigatórios.
    """

    # --- Etapa 1: Aluno -------------------------------------------------
    student_id: Optional[int] = None   # Se preenchido, usa aluno existente

    # Dados pessoais (novo aluno)
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    birth_date: Optional[date] = None
    cpf: Optional[str] = None
    rg: Optional[str] = None

    # Endereço (novo aluno)
    address_zip: Optional[str] = None
    address_street: Optional[str] = None
    address_number: Optional[str] = None
    address_neighborhood: Optional[str] = None
    address_complement: Optional[str] = None
    address_city: Optional[str] = None
    address_state: Optional[str] = None

    # Responsável financeiro (opcional — para menores ou 3ºs)
    responsible_name: Optional[str] = None
    responsible_cpf: Optional[str] = None
    responsible_phone: Optional[str] = None
    responsible_email: Optional[str] = None

    language: Language = Language.ENGLISH
    level: LanguageLevel = LanguageLevel.A1

    # --- Etapa 2: Matrícula ---------------------------------------------
    start_date: date
    weekly_frequency: int = 2
    contract_type: ContractType = ContractType.MONTHLY
    monthly_value: Optional[float] = None
    lesson_value: Optional[float] = None
    package_lessons: Optional[int] = None
    billing_day: int = 5
    pedagogical_notes: Optional[str] = None

    # --- Etapa 3: Mensalidades ------------------------------------------
    first_due_date: date
    billing_type: BillingType = BillingType.PIX
    num_invoices: int = 1               # Quantas faturas gerar (meses)
    default_interest_rate: Optional[float] = None
    default_fine_rate: Optional[float] = None
    default_discount_rate: Optional[float] = None
    default_discount_days: Optional[int] = None

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if len(v) < 2:
                raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v

    @field_validator("billing_day")
    @classmethod
    def validate_billing_day(cls, v: int) -> int:
        if not 1 <= v <= 28:
            raise ValueError("Dia de cobrança deve ser entre 1 e 28.")
        return v

    @field_validator("cpf", "responsible_cpf")
    @classmethod
    def _normalize_cpf(cls, v):
        return _normalize_cpf_cnpj(v)

    @field_validator("address_state")
    @classmethod
    def _normalize_uf(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip().upper()
        return v[:2] if v else None

    @field_validator("num_invoices")
    @classmethod
    def validate_num_invoices(cls, v: int) -> int:
        if not 1 <= v <= 24:
            raise ValueError("Número de faturas deve ser entre 1 e 24.")
        return v

    @field_validator("weekly_frequency")
    @classmethod
    def validate_weekly_frequency(cls, v: int) -> int:
        if not 1 <= v <= 7:
            raise ValueError("Frequência semanal deve ser entre 1 e 7.")
        return v

    @model_validator(mode="after")
    def _validate_new_student_billing_fields(self):
        """Aluno novo (student_id is None) → exige TODOS os campos pra Asaas.

        Aluno existente (student_id preenchido) pula tudo — os dados dele já
        estão no banco. Frontend (wizard passo 1) já bloqueia o avanço sem
        esses campos, esta é a defesa em profundidade contra clientes que
        chamam a API direto.
        """
        if self.student_id is not None:
            return self  # reutilizando aluno existente, nada a checar
        missing: list[str] = []
        if not (self.full_name or "").strip():
            missing.append("nome")
        if not (self.email or "").strip():
            missing.append("e-mail")
        if not (self.phone or "").strip():
            missing.append("telefone")
        if not (self.cpf or "").strip():
            missing.append("CPF")
        if not (self.address_zip or "").strip():
            missing.append("CEP")
        if not (self.address_street or "").strip():
            missing.append("rua")
        if not (self.address_number or "").strip():
            missing.append("número")
        if not (self.address_neighborhood or "").strip():
            missing.append("bairro")
        if not (self.address_city or "").strip():
            missing.append("cidade")
        if not (self.address_state or "").strip():
            missing.append("UF")
        if missing:
            raise ValueError(
                f"Campos obrigatórios faltando pra novo aluno: {', '.join(missing)}."
            )
        # CPF DV — só aplica se CPF veio preenchido (já checado acima)
        digits = "".join(c for c in (self.cpf or "") if c.isdigit())
        if not _is_valid_cpf_dv(digits):
            raise ValueError("CPF inválido — confira os dígitos.")
        return self


class EnrolledInvoice(BaseModel):
    id: int
    due_date: date
    amount: float
    reference_month: Optional[str]


class EnrollResponse(BaseModel):
    student: StudentRead
    invoices_created: list[EnrolledInvoice]
    message: str
