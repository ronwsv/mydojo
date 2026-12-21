"""
Serviço de alunos — lógica de negócio desacoplada do router.

Responsabilidades:
  - Serialização/desserialização de campos JSON (interests, tags)
  - Validação de limite de plano e dedup de e-mail
  - Criação de aluno e faturas no fluxo de matrícula (enroll)
  - Stats e health stats
  - Gestão de acesso ao portal do aluno
"""

import calendar
import json
import secrets
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from app.core.security import get_password_hash
from app.models.contract import Contract, ContractStatus
from app.models.financial import Invoice, InvoiceStatus, InvoiceType
from app.models.schedule import Lesson, LessonStatus
from app.models.student import (
    ContractType,
    Language,
    LanguageLevel,
    Student,
    StudentNote,
    StudentStatus,
)
from app.models.financial import BillingType
from app.models.tenant import Tenant
from app.schemas.student_portal import PortalAccessResponse
from app.schemas.students import (
    BirthdayStudent,
    EnrollRequest,
    EnrollResponse,
    EnrolledInvoice,
    StudentCreate,
    StudentHealthStats,
    StudentList,
    StudentRead,
    StudentNoteRead,
    StudentStats,
)


# ---------------------------------------------------------------------------
# Erros de domínio
# ---------------------------------------------------------------------------

class StudentError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# ---------------------------------------------------------------------------
# Serialização JSON (interests / tags)
# ---------------------------------------------------------------------------

def serialize_json_list(values: Optional[list[str]]) -> Optional[str]:
    return json.dumps(values, ensure_ascii=False) if values is not None else None


def deserialize_json_list(raw: Optional[str]) -> Optional[list[str]]:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []


def student_to_read(s: Student) -> StudentRead:
    data = {**s.__dict__, "interests": deserialize_json_list(s.interests)}
    data.pop("_sa_instance_state", None)
    return StudentRead(**data)


def student_to_list(s: Student, has_active_contract: bool) -> StudentList:
    data = {**s.__dict__, "has_active_contract": has_active_contract}
    data.pop("_sa_instance_state", None)
    return StudentList.model_validate(data)


def note_to_read(n: StudentNote) -> StudentNoteRead:
    data = {**n.__dict__, "tags": deserialize_json_list(n.tags)}
    data.pop("_sa_instance_state", None)
    return StudentNoteRead(**data)


def escape_like(term: str) -> str:
    """Escapa caracteres especiais de SQL LIKE para evitar wildcard injection."""
    return term.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")


# ---------------------------------------------------------------------------
# Busca de aluno
# ---------------------------------------------------------------------------

def get_student(
    student_id: int,
    tenant_id: int,
    session: Session,
    *,
    include_archived: bool = False,
) -> Student:
    """
    Por padrão só devolve aluno ativo. `include_archived=True` é usado por
    consumidores que precisam exibir histórico (ex: modal de fatura cancelada
    com aluno arquivado, relatórios, área do aluno após arquivamento).
    """
    query = select(Student).where(
        Student.id == student_id,
        Student.tenant_id == tenant_id,
    )
    if not include_archived:
        query = query.where(Student.is_active == True)  # noqa: E712
    student = session.exec(query).first()
    if not student:
        raise StudentError("Aluno não encontrado.", 404)
    return student


# ---------------------------------------------------------------------------
# Validações de plano e dedup
# ---------------------------------------------------------------------------

def check_student_limit(tenant_id: int, session: Session) -> None:
    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise StudentError("Tenant não encontrado.", 500)
    if tenant.max_students is None:
        return
    current_count = session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status != StudentStatus.INACTIVE,
        )
    ).one()
    if current_count >= tenant.max_students:
        raise StudentError(
            f"Limite de {tenant.max_students} alunos atingido para o plano atual. "
            "Faça upgrade do plano para adicionar mais alunos.",
            403,
        )


def check_email_unique(email: str, tenant_id: int, session: Session) -> None:
    existing = session.exec(
        select(Student).where(
            Student.tenant_id == tenant_id,
            Student.email == email,
            Student.is_active == True,
        )
    ).first()
    if existing:
        raise StudentError("Já existe um aluno com este e-mail neste tenant.", 409)


def safe_flush_student(student: Student, session: Session) -> None:
    """session.flush() com tratamento da race de email duplicado.

    Defesa em profundidade: além do check_email_unique (TOCTOU vulnerável),
    o UNIQUE INDEX parcial em (tenant_id, email) WHERE is_active=true
    (ver database.py) garante atomicidade no banco. Se 2 requests passarem
    pelo check_email_unique simultaneamente, o segundo INSERT explode com
    IntegrityError aqui e devolvemos 409 igual ao check faria.
    """
    session.add(student)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise StudentError("Já existe um aluno com este e-mail neste tenant.", 409)


# ---------------------------------------------------------------------------
# Criação de aluno
# ---------------------------------------------------------------------------

def build_student_from_body(body, tenant_id: int, extra: Optional[dict] = None) -> Student:
    """Constrói um Student a partir de qualquer body com campos de aluno."""
    fields = [
        "full_name", "email", "phone", "birth_date", "cpf",
        "address_zip", "address_street", "address_number", "address_neighborhood",
        "address_complement", "address_city", "address_state",
        "responsible_name", "responsible_cpf", "responsible_phone", "responsible_email",
        "language", "level", "contract_type", "monthly_value", "lesson_value",
        "package_lessons", "billing_day", "weekly_frequency",
        "default_interest_rate", "default_fine_rate", "default_discount_rate",
        "default_discount_days", "pedagogical_notes", "preferred_schedule",
    ]
    kwargs = {f: getattr(body, f, None) for f in fields}
    if hasattr(body, "interests"):
        kwargs["interests"] = serialize_json_list(body.interests)
    if hasattr(body, "start_date"):
        kwargs["start_date"] = body.start_date
    if extra:
        kwargs.update(extra)
    return Student(tenant_id=tenant_id, **{k: v for k, v in kwargs.items() if v is not None or k in ("email",)})


def create_student(body: StudentCreate, tenant_id: int, session: Session) -> StudentRead:
    check_student_limit(tenant_id, session)
    if body.email:
        check_email_unique(body.email, tenant_id, session)

    student = Student(
        tenant_id=tenant_id,
        full_name=body.full_name,
        email=body.email,
        phone=body.phone,
        birth_date=body.birth_date,
        cpf=body.cpf,
        rg=body.rg,
        address_zip=body.address_zip,
        address_street=body.address_street,
        address_number=body.address_number,
        address_neighborhood=body.address_neighborhood,
        address_complement=body.address_complement,
        address_city=body.address_city,
        address_state=body.address_state,
        responsible_name=body.responsible_name,
        responsible_cpf=body.responsible_cpf,
        responsible_phone=body.responsible_phone,
        responsible_email=body.responsible_email,
        language=body.language,
        level=body.level,
        contract_type=body.contract_type,
        monthly_value=body.monthly_value,
        lesson_value=body.lesson_value,
        package_lessons=body.package_lessons,
        billing_day=body.billing_day,
        weekly_frequency=body.weekly_frequency,
        default_interest_rate=body.default_interest_rate,
        default_fine_rate=body.default_fine_rate,
        default_discount_rate=body.default_discount_rate,
        default_discount_days=body.default_discount_days,
        pedagogical_notes=body.pedagogical_notes,
        preferred_schedule=body.preferred_schedule,
        interests=serialize_json_list(body.interests),
    )
    safe_flush_student(student, session)
    session.commit()
    session.refresh(student)
    return student_to_read(student)


# ---------------------------------------------------------------------------
# Fluxo de matrícula (enroll)
# ---------------------------------------------------------------------------

def _invoice_amount(body: EnrollRequest) -> float:
    if body.contract_type == ContractType.MONTHLY:
        return body.monthly_value or 0.0
    elif body.contract_type == ContractType.PACKAGE:
        return round((body.lesson_value or 0.0) * (body.package_lessons or 1), 2)
    return body.lesson_value or 0.0


def enroll_student(body: EnrollRequest, tenant_id: int, session: Session) -> EnrollResponse:
    # Etapa 1: Aluno
    if body.student_id is not None:
        student = get_student(body.student_id, tenant_id, session)
    else:
        if not body.full_name:
            raise StudentError("full_name é obrigatório ao criar um novo aluno.", 422)
        check_student_limit(tenant_id, session)
        if body.email:
            check_email_unique(body.email, tenant_id, session)

        student = Student(
            tenant_id=tenant_id,
            full_name=body.full_name,
            email=body.email,
            phone=body.phone,
            birth_date=body.birth_date,
            cpf=body.cpf,
            rg=body.rg,
            address_zip=body.address_zip,
            address_street=body.address_street,
            address_number=body.address_number,
            address_neighborhood=body.address_neighborhood,
            address_complement=body.address_complement,
            address_city=body.address_city,
            address_state=body.address_state,
            responsible_name=body.responsible_name,
            responsible_cpf=body.responsible_cpf,
            responsible_phone=body.responsible_phone,
            responsible_email=body.responsible_email,
            language=body.language,
            level=body.level,
            contract_type=body.contract_type,
            monthly_value=body.monthly_value,
            lesson_value=body.lesson_value,
            package_lessons=body.package_lessons,
            billing_day=body.billing_day,
            weekly_frequency=body.weekly_frequency,
            start_date=body.start_date,
            default_interest_rate=body.default_interest_rate,
            default_fine_rate=body.default_fine_rate,
            default_discount_rate=body.default_discount_rate,
            default_discount_days=body.default_discount_days,
            pedagogical_notes=body.pedagogical_notes,
        )
        safe_flush_student(student, session)

    # Atualiza configurações de contrato no aluno reutilizado
    if body.student_id is not None:
        student.contract_type = body.contract_type
        if body.monthly_value is not None:
            student.monthly_value = body.monthly_value
        if body.lesson_value is not None:
            student.lesson_value = body.lesson_value
        if body.package_lessons is not None:
            student.package_lessons = body.package_lessons
        student.billing_day = body.billing_day
        student.weekly_frequency = body.weekly_frequency
        if body.default_interest_rate is not None:
            student.default_interest_rate = body.default_interest_rate
        if body.default_fine_rate is not None:
            student.default_fine_rate = body.default_fine_rate
        if body.default_discount_rate is not None:
            student.default_discount_rate = body.default_discount_rate
        if body.default_discount_days is not None:
            student.default_discount_days = body.default_discount_days
        if body.pedagogical_notes:
            student.pedagogical_notes = body.pedagogical_notes
        student.start_date = body.start_date
        student.status = StudentStatus.ACTIVE
        student.updated_at = datetime.utcnow()
        session.add(student)
        session.flush()

    # Etapa 2: Faturas
    invoice_amount = _invoice_amount(body)
    created_invoices: list[Invoice] = []

    for i in range(body.num_invoices):
        fd = body.first_due_date
        month = (fd.month - 1 + i) % 12 + 1
        year = fd.year + (fd.month - 1 + i) // 12
        max_day = calendar.monthrange(year, month)[1]
        invoice_due = date(year, month, min(fd.day, max_day))
        reference_month = f"{year:04d}-{month:02d}"

        if body.contract_type == ContractType.MONTHLY:
            # Dedup ignora canceladas — não bloqueia recriar mensalidade
            # de um mês cuja fatura anterior foi cancelada.
            existing_inv = session.exec(
                select(Invoice).where(
                    Invoice.student_id == student.id,
                    Invoice.reference_month == reference_month,
                    Invoice.invoice_type == InvoiceType.MONTHLY,
                    Invoice.status != InvoiceStatus.CANCELLED,
                )
            ).first()
            if existing_inv:
                continue

        invoice = Invoice(
            tenant_id=tenant_id,
            student_id=student.id,
            amount=round(invoice_amount, 2),
            description=f"Mensalidade {reference_month}",
            invoice_type=InvoiceType.MONTHLY if body.contract_type == ContractType.MONTHLY else InvoiceType.MANUAL,
            billing_type=body.billing_type,
            due_date=invoice_due,
            reference_month=reference_month,
            status=InvoiceStatus.PENDING,
        )
        session.add(invoice)
        created_invoices.append(invoice)

    session.commit()
    session.refresh(student)
    for inv in created_invoices:
        session.refresh(inv)

    return EnrollResponse(
        student=student_to_read(student),
        invoices_created=[
            EnrolledInvoice(id=inv.id, due_date=inv.due_date, amount=inv.amount, reference_month=inv.reference_month)
            for inv in created_invoices
        ],
        message=f"Matrícula realizada com sucesso. {len(created_invoices)} fatura(s) gerada(s).",
    )


# ---------------------------------------------------------------------------
# Stats e health
# ---------------------------------------------------------------------------

def get_student_stats(tenant_id: int, session: Session) -> StudentStats:
    rows = session.exec(
        select(Student.status, func.count(Student.id))
        .where(Student.tenant_id == tenant_id, Student.is_active == True)
        .group_by(Student.status)
    ).all()
    counts: dict[str, int] = {row[0]: row[1] for row in rows}
    return StudentStats(
        total=sum(counts.values()),
        active=counts.get(StudentStatus.ACTIVE, 0),
        paused=counts.get(StudentStatus.PAUSED, 0),
        defaulters=counts.get(StudentStatus.DEFAULTER, 0),
        inactive=counts.get(StudentStatus.INACTIVE, 0),
    )


def get_health_stats(tenant_id: int, session: Session) -> StudentHealthStats:
    now = datetime.utcnow()
    horizon = now + timedelta(days=30)

    total = session.exec(
        select(func.count(Student.id)).where(Student.tenant_id == tenant_id, Student.is_active == True)
    ).one() or 0

    without_enrollment = session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.start_date.is_(None),  # type: ignore[union-attr]
        )
    ).one() or 0

    active_count = session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.ACTIVE,
        )
    ).one() or 0

    scheduled_ids = select(Lesson.student_id).where(
        Lesson.tenant_id == tenant_id,
        Lesson.status == LessonStatus.SCHEDULED,
        Lesson.scheduled_at >= now,
        Lesson.scheduled_at <= horizon,
    ).distinct()

    with_schedule = session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.ACTIVE,
            Student.id.in_(scheduled_ids),
        )
    ).one() or 0

    has_contract_sub = (
        select(Contract.id)
        .where(
            Contract.student_id == Student.id,
            Contract.tenant_id == tenant_id,
            Contract.status.in_([ContractStatus.SENT, ContractStatus.SIGNED, ContractStatus.ACTIVE]),
        )
        .exists()
    )

    without_contract = session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.start_date.is_not(None),  # type: ignore[union-attr]
            Student.status == StudentStatus.ACTIVE,
            ~has_contract_sub,
        )
    ).one() or 0

    return StudentHealthStats(
        total=total,
        without_enrollment=without_enrollment,
        active=active_count,
        without_schedule=max(0, active_count - with_schedule),
        without_contract=without_contract,
    )


# ---------------------------------------------------------------------------
# Portal do aluno
# ---------------------------------------------------------------------------

def set_portal_access(
    student_id: int, tenant_id: int, password: Optional[str], session: Session
) -> PortalAccessResponse:
    student = get_student(student_id, tenant_id, session)

    if not student.email:
        raise StudentError(
            "O aluno precisa ter um e-mail cadastrado para acessar o portal.", 422
        )

    raw_password = password if password else secrets.token_urlsafe(12)
    student.hashed_password = get_password_hash(raw_password)
    student.updated_at = datetime.utcnow()
    session.add(student)
    session.commit()
    return PortalAccessResponse(student_id=student.id, temp_password=raw_password)


def revoke_portal_access(student_id: int, tenant_id: int, session: Session) -> None:
    student = get_student(student_id, tenant_id, session)
    if not student.hashed_password:
        raise StudentError("Este aluno não possui acesso ao portal.")
    student.hashed_password = None
    student.updated_at = datetime.utcnow()
    session.add(student)
    session.commit()
