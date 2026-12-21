from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlmodel import select, func

from app.api.deps import CurrentUser, OwnerOrAdmin, SessionDep
from app.models.contract import Contract, ContractStatus
from app.models.student import (
    ContractType,
    Language,
    LanguageLevel,
    Student,
    StudentMaterial,
    StudentNote,
    StudentStatus,
)
from app.models.user import UserRole
from app.schemas.pagination import Page
from app.schemas.student_portal import PortalAccessResponse, PortalAccessSetRequest
from app.schemas.students import (
    BirthdayStudent,
    EnrollRequest,
    EnrollResponse,
    LevelUpdateRequest,
    StudentCreate,
    StudentHealthStats,
    StudentList,
    StudentMaterialCreate,
    StudentMaterialRead,
    StudentNoteCreate,
    StudentNoteRead,
    StudentRead,
    StudentStats,
    StudentUpdate,
)
from app.services import notification_service, student_service
from app.services.student_service import StudentError, student_to_read, student_to_list, note_to_read, serialize_json_list, escape_like

router = APIRouter()


def _handle(fn):
    try:
        return fn()
    except StudentError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ---------------------------------------------------------------------------
# Listagem e busca
# ---------------------------------------------------------------------------

@router.get("/", response_model=Page[StudentList])
def list_students(
    current_user: CurrentUser,
    session: SessionDep,
    search: Optional[str] = Query(default=None),
    status_filter: Optional[StudentStatus] = Query(default=None, alias="status"),
    language: Optional[Language] = Query(default=None),
    level: Optional[LanguageLevel] = Query(default=None),
    contract_type: Optional[ContractType] = Query(default=None),
    archived: bool = Query(
        default=False,
        description=(
            "Quando True, lista APENAS alunos arquivados (is_active=False). "
            "Caso contrário, lista apenas ativos (comportamento padrão)."
        ),
    ),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    has_contract_sub = (
        select(func.count(Contract.id))
        .where(
            Contract.student_id == Student.id,
            Contract.tenant_id == current_user.tenant_id,
            Contract.status.in_([ContractStatus.SENT, ContractStatus.SIGNED, ContractStatus.ACTIVE]),
        )
        .correlate(Student)
        .scalar_subquery()
    )

    # `archived=True` inverte o filtro padrão pra mostrar APENAS arquivados.
    # Sem isso, a UI não tem como recuperar alunos que o professor arquivou
    # — ficavam órfãos no banco, sem caminho de reativação.
    base_filter = [
        Student.tenant_id == current_user.tenant_id,
        Student.is_active == (False if archived else True),
    ]
    if search:
        escaped = escape_like(search.lower())
        term = f"%{escaped}%"
        base_filter.append(
            (func.lower(Student.full_name).like(term, escape="\\"))
            | (func.lower(Student.email).like(term, escape="\\"))
            | (func.lower(Student.phone).like(term, escape="\\"))
        )
    if status_filter:
        base_filter.append(Student.status == status_filter)
    if language:
        base_filter.append(Student.language == language)
    if level:
        base_filter.append(Student.level == level)
    if contract_type:
        base_filter.append(Student.contract_type == contract_type)

    query = select(Student, (has_contract_sub > 0).label("has_active_contract")).where(*base_filter)
    total = session.exec(select(func.count(Student.id)).where(*base_filter)).one()
    rows = session.execute(query.order_by(Student.full_name).offset(skip).limit(limit)).all()
    items = [student_to_list(s, bool(has_contract)) for s, has_contract in rows]
    return Page(items=items, total=total, skip=skip, limit=limit)


# ---------------------------------------------------------------------------
# Stats e health
# ---------------------------------------------------------------------------

@router.get("/stats", response_model=StudentStats)
def get_stats(current_user: CurrentUser, session: SessionDep):
    return student_service.get_student_stats(current_user.tenant_id, session)


@router.get("/health", response_model=StudentHealthStats)
def get_health_stats(current_user: CurrentUser, session: SessionDep):
    return student_service.get_health_stats(current_user.tenant_id, session)


# ---------------------------------------------------------------------------
# Aniversariantes
# ---------------------------------------------------------------------------

@router.get("/birthdays", response_model=list[BirthdayStudent])
def list_birthdays(
    current_user: CurrentUser,
    session: SessionDep,
    month: Optional[int] = Query(default=None, ge=1, le=12),
):
    from app.core.timezone import today_sp
    target_month = month if month is not None else today_sp().month
    return session.exec(
        select(Student).where(
            Student.tenant_id == current_user.tenant_id,
            Student.is_active == True,
            Student.birth_date.isnot(None),  # type: ignore[union-attr]
            func.extract("month", Student.birth_date) == target_month,
        ).order_by(func.extract("day", Student.birth_date))
    ).all()


# ---------------------------------------------------------------------------
# CRUD individual
# ---------------------------------------------------------------------------

@router.post("/", response_model=StudentRead, status_code=status.HTTP_201_CREATED)
def create_student(body: StudentCreate, current_user: CurrentUser, session: SessionDep):
    return _handle(lambda: student_service.create_student(body, current_user.tenant_id, session))


@router.post("/enroll", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED)
def enroll_student(body: EnrollRequest, current_user: CurrentUser, session: SessionDep):
    import logging
    _log = logging.getLogger(__name__)
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas OWNER ou ADMIN podem realizar matrículas.")
    result = _handle(lambda: student_service.enroll_student(body, current_user.tenant_id, session))
    try:
        notification_service.send_welcome_email(
            student_id=result.student.id,
            tenant_id=current_user.tenant_id,
            user_id=current_user.id,
            session=session,
        )
    except Exception as exc:
        _log.warning("Falha ao enviar boas-vindas para aluno %d: %s", result.student.id, exc)
    return result


@router.get("/{student_id}", response_model=StudentRead)
def get_student(
    student_id: int,
    current_user: CurrentUser,
    session: SessionDep,
    include_archived: bool = False,
):
    """
    `?include_archived=true` permite ler alunos arquivados — necessário para
    telas de histórico (ex: modal de fatura cancelada). Operações de escrita
    (PATCH, archive, notes...) continuam rejeitando arquivados.
    """
    student = _handle(
        lambda: student_service.get_student(
            student_id, current_user.tenant_id, session, include_archived=include_archived,
        )
    )
    return student_to_read(student)


@router.patch("/{student_id}", response_model=StudentRead)
def update_student(student_id: int, body: StudentUpdate, current_user: OwnerOrAdmin, session: SessionDep):
    """Edição de dados do aluno. Restrita a OWNER/ADMIN — TEACHER vê o cadastro
    via /students/{id}/lifecycle-summary mas não altera dados sensíveis (CPF,
    endereço, billing_day) ou contratuais (valor mensal, modelo). UI esconde
    o botão Editar pra TEACHER, e este guard fecha o vetor de PATCH direto."""
    student = _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    update_data = body.model_dump(exclude_unset=True)

    if "interests" in update_data:
        update_data["interests"] = serialize_json_list(update_data["interests"])
    if "level" in update_data and update_data["level"] != student.level:
        update_data["level_updated_at"] = datetime.utcnow()

    for field, value in update_data.items():
        setattr(student, field, value)
    student.updated_at = datetime.utcnow()
    session.add(student)
    session.commit()
    session.refresh(student)
    return student_to_read(student)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_student(student_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    """Arquiva o aluno (soft) sem mexer em faturas/contratos. Mantido para compatibilidade.

    Para encerramento completo com cascata, use POST /{student_id}/terminate.
    """
    student = _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    student.is_active = False
    student.status = StudentStatus.INACTIVE
    student.archived_at = datetime.utcnow()
    student.updated_at = datetime.utcnow()
    session.add(student)
    session.commit()


# ---------------------------------------------------------------------------
# Encerrar vínculo (cascata) / Reativar / Resumo do ciclo de vida
# ---------------------------------------------------------------------------

from app.schemas.lifecycle import (
    LifecycleSummaryResponse,
    TerminateStudentRequest,
    TerminationResultResponse,
)
from app.services import lifecycle_service


@router.get("/{student_id}/lifecycle-summary", response_model=LifecycleSummaryResponse)
def get_lifecycle_summary(student_id: int, current_user: OwnerOrAdmin, session: SessionDep):
    """Preview do impacto de encerrar o vínculo: quantas faturas/contratos serão afetados."""
    try:
        summary = lifecycle_service.lifecycle_summary(
            student_id, current_user.tenant_id, session=session
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return LifecycleSummaryResponse(**summary)


@router.post("/{student_id}/terminate", response_model=TerminationResultResponse)
async def terminate_student_endpoint(
    student_id: int,
    body: TerminateStudentRequest,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Encerra o vínculo do aluno em uma única transação (cobranças + contratos + arquivar).

    Idempotente: chamar duas vezes não duplica nada. Falhas no Asaas vão para
    PENDING_CANCEL e são retentadas pela task periódica.
    """
    try:
        result = await lifecycle_service.terminate_student(
            student_id, current_user.tenant_id,
            reason_category=body.reason_category,
            reason_text=body.reason_text,
            cancel_invoices=body.cancel_invoices,
            cancel_contracts=body.cancel_contracts,
            cancel_lesson_ids=body.cancel_lesson_ids,
            archive_student=body.archive_student,
            session=session,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return TerminationResultResponse(**result.to_dict())


@router.post("/{student_id}/reactivate", response_model=StudentRead)
def reactivate_student_endpoint(
    student_id: int,
    current_user: OwnerOrAdmin,
    session: SessionDep,
):
    """Reverte o arquivamento. Não reabre faturas/contratos cancelados."""
    try:
        student = lifecycle_service.reactivate_student(
            student_id, current_user.tenant_id, session=session
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return student_to_read(student)


# ---------------------------------------------------------------------------
# Nível de idioma
# ---------------------------------------------------------------------------

@router.patch("/{student_id}/level", response_model=StudentRead)
def update_level(student_id: int, body: LevelUpdateRequest, current_user: CurrentUser, session: SessionDep):
    student = _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    if student.level == body.level:
        raise HTTPException(status_code=400, detail=f"Aluno já está no nível {body.level}.")
    student.level = body.level
    student.level_updated_at = datetime.utcnow()
    student.updated_at = datetime.utcnow()
    session.add(student)
    session.commit()
    session.refresh(student)
    return student_to_read(student)


# ---------------------------------------------------------------------------
# Notas pós-aula
# ---------------------------------------------------------------------------

@router.get("/{student_id}/notes", response_model=list[StudentNoteRead])
def list_notes(
    student_id: int,
    current_user: CurrentUser,
    session: SessionDep,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=20, ge=1, le=100),
):
    _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    notes = session.exec(
        select(StudentNote)
        .where(StudentNote.student_id == student_id, StudentNote.tenant_id == current_user.tenant_id)
        .order_by(StudentNote.created_at.desc())  # type: ignore[attr-defined]
        .offset(skip).limit(limit)
    ).all()
    return [note_to_read(n) for n in notes]


@router.post("/{student_id}/notes", response_model=StudentNoteRead, status_code=status.HTTP_201_CREATED)
def create_note(student_id: int, body: StudentNoteCreate, current_user: CurrentUser, session: SessionDep):
    _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    note = StudentNote(
        tenant_id=current_user.tenant_id,
        student_id=student_id,
        created_by=current_user.id,
        content=body.content,
        tags=serialize_json_list(body.tags),
        lesson_date=body.lesson_date,
    )
    session.add(note)
    session.commit()
    session.refresh(note)
    return note_to_read(note)


@router.delete("/{student_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(student_id: int, note_id: int, current_user: CurrentUser, session: SessionDep):
    note = session.exec(
        select(StudentNote).where(
            StudentNote.id == note_id,
            StudentNote.student_id == student_id,
            StudentNote.tenant_id == current_user.tenant_id,
        )
    ).first()
    if not note:
        raise HTTPException(status_code=404, detail="Nota não encontrada.")
    if note.created_by != current_user.id and current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas o autor da nota ou um administrador pode removê-la.")
    session.delete(note)
    session.commit()


# ---------------------------------------------------------------------------
# Materiais (links externos compartilhados pelo professor)
# ---------------------------------------------------------------------------

@router.get("/{student_id}/materials", response_model=list[StudentMaterialRead])
def list_materials(student_id: int, current_user: CurrentUser, session: SessionDep):
    _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    materials = session.exec(
        select(StudentMaterial)
        .where(StudentMaterial.student_id == student_id, StudentMaterial.tenant_id == current_user.tenant_id)
        .order_by(StudentMaterial.created_at.desc())
    ).all()
    return materials


@router.post("/{student_id}/materials", response_model=StudentMaterialRead, status_code=status.HTTP_201_CREATED)
def create_material(student_id: int, body: StudentMaterialCreate, current_user: CurrentUser, session: SessionDep):
    _handle(lambda: student_service.get_student(student_id, current_user.tenant_id, session))
    material = StudentMaterial(
        tenant_id=current_user.tenant_id,
        student_id=student_id,
        created_by=current_user.id,
        title=body.title,
        url=body.url,
        description=body.description,
    )
    session.add(material)
    session.commit()
    session.refresh(material)
    return material


@router.delete("/{student_id}/materials/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(student_id: int, material_id: int, current_user: CurrentUser, session: SessionDep):
    material = session.exec(
        select(StudentMaterial).where(
            StudentMaterial.id == material_id,
            StudentMaterial.student_id == student_id,
            StudentMaterial.tenant_id == current_user.tenant_id,
        )
    ).first()
    if not material:
        raise HTTPException(status_code=404, detail="Material não encontrado.")
    session.delete(material)
    session.commit()


# ---------------------------------------------------------------------------
# Portal do aluno
# ---------------------------------------------------------------------------

@router.post("/{student_id}/portal-access", response_model=PortalAccessResponse)
def set_portal_access(student_id: int, body: PortalAccessSetRequest, current_user: CurrentUser, session: SessionDep):
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas OWNER ou ADMIN podem gerenciar o acesso ao portal.")
    return _handle(lambda: student_service.set_portal_access(student_id, current_user.tenant_id, body.password, session))


@router.delete("/{student_id}/portal-access", status_code=status.HTTP_204_NO_CONTENT)
def revoke_portal_access(student_id: int, current_user: CurrentUser, session: SessionDep):
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas OWNER ou ADMIN podem revogar o acesso ao portal.")
    _handle(lambda: student_service.revoke_portal_access(student_id, current_user.tenant_id, session))
