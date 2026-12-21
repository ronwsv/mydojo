"""
Módulo 4 — Agenda

Recursos:
  - Aulas: agendar, remarcar, cancelar, completar, recorrência semanal
  - Disponibilidade: janelas semanais fixas do professor
  - Bloqueios: intervalos de indisponibilidade (férias, compromissos)
  - Visão semanal: calendário agregado para o frontend

Regras de isolamento:
  - TEACHER só vê/opera suas próprias aulas e disponibilidade
  - OWNER/ADMIN vê e opera tudo do tenant
"""

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import func, select

from app.api.deps import CurrentUser, OwnerOrAdmin, SessionDep
from app.core.timezone import day_end_utc, day_start_utc, today_sp
from app.models.schedule import AvailabilitySlot, Lesson, LessonStatus, TimeBlock
from app.models.student import Student
from app.models.user import User, UserRole
from app.schemas.schedule import (
    AvailabilityCheck,
    AvailabilitySlotCreate,
    AvailabilitySlotRead,
    BulkLessonCreateResponse,
    CapacityTotals,
    GroupAddStudentBody,
    GroupLessonCreate,
    GroupRecurringCreate,
    SeriesAddStudentBody,
    SeriesAddStudentResponse,
    LessonCancelRequest,
    LessonComplete,
    LessonCreate,
    LessonGroupMember,
    LessonList,
    LessonRead,
    LessonRescheduleRequest,
    LessonRestoreBody,
    LessonScope,
    LessonUpdate,
    RecurrenceApplyTo,
    RecurringLessonCreate,
    RecurringLessonCreateResponse,
    RecurringLessonUpdate,
    RescheduleResponse,
    ScheduleCapacityResponse,
    TeacherCapacity,
    TimeBlockCreate,
    TimeBlockCreateResponse,
    TimeBlockRead,
    WeeklySchedule,
)
from app.schemas.pagination import Page
from app.services import schedule_service
from app.services.schedule_service import ConflictError, ScheduleError, _TEACHER_ROLES

logger = logging.getLogger(__name__)
router = APIRouter()


def _handle(fn):
    try:
        return fn()
    except ScheduleError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


def _assert_teacher_owns_lesson(lesson: Lesson, current_user) -> None:
    if current_user.role == UserRole.TEACHER and lesson.teacher_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Você só pode gerenciar suas próprias aulas.",
        )


# ---------------------------------------------------------------------------
# Aulas — listagem e calendário
# ---------------------------------------------------------------------------

@router.get("/lessons/", response_model=Page[LessonList])
def list_lessons(
    current_user: CurrentUser,
    session: SessionDep,
    student_id: Optional[int] = Query(default=None),
    teacher_id: Optional[int] = Query(default=None),
    lesson_status: Optional[LessonStatus] = Query(default=None, alias="status"),
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date] = Query(default=None),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    base_filter = [Lesson.tenant_id == current_user.tenant_id]
    if current_user.role == UserRole.TEACHER:
        base_filter.append(Lesson.teacher_id == current_user.id)
    elif teacher_id is not None:
        base_filter.append(Lesson.teacher_id == teacher_id)
    if student_id is not None:
        base_filter.append(Lesson.student_id == student_id)
    if lesson_status:
        base_filter.append(Lesson.status == lesson_status)
    if from_date:
        base_filter.append(Lesson.scheduled_at >= day_start_utc(from_date))
    if to_date:
        base_filter.append(Lesson.scheduled_at <= day_end_utc(to_date))

    total = session.exec(select(func.count(Lesson.id)).where(*base_filter)).one()
    items = session.exec(
        select(Lesson).where(*base_filter)
        .order_by(Lesson.scheduled_at).offset(skip).limit(limit)
    ).all()
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/week", response_model=WeeklySchedule)
def get_weekly_schedule(
    current_user: CurrentUser,
    session: SessionDep,
    week_start: Optional[date] = Query(default=None),
    teacher_id: Optional[int] = Query(default=None),
    include_cancelled: bool = Query(
        default=False,
        description="Quando True, inclui aulas CANCELLED na resposta. UI usa pra "
                    "toggle 'mostrar canceladas' que permite restaurar com novo horário.",
    ),
):
    if week_start is None:
        today = today_sp()
        week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    effective_teacher_id = current_user.id if current_user.role == UserRole.TEACHER else teacher_id

    week_start_dt = day_start_utc(week_start)
    week_end_dt = day_end_utc(week_end)

    lessons_query = select(Lesson).where(
        Lesson.tenant_id == current_user.tenant_id,
        Lesson.scheduled_at >= week_start_dt,
        Lesson.scheduled_at <= week_end_dt,
    )
    if not include_cancelled:
        lessons_query = lessons_query.where(Lesson.status != LessonStatus.CANCELLED)
    if effective_teacher_id is not None:
        lessons_query = lessons_query.where(Lesson.teacher_id == effective_teacher_id)

    blocks_query = select(TimeBlock).where(
        TimeBlock.tenant_id == current_user.tenant_id,
        TimeBlock.starts_at <= week_end_dt,
        TimeBlock.ends_at >= week_start_dt,
    )
    if effective_teacher_id is not None:
        blocks_query = blocks_query.where(TimeBlock.teacher_id == effective_teacher_id)

    return WeeklySchedule(
        week_start=week_start,
        week_end=week_end,
        lessons=session.exec(lessons_query.order_by(Lesson.scheduled_at)).all(),
        blocks=session.exec(blocks_query.order_by(TimeBlock.starts_at)).all(),
    )


# ---------------------------------------------------------------------------
# Aulas — CRUD
# ---------------------------------------------------------------------------

@router.post("/lessons/", response_model=BulkLessonCreateResponse, status_code=status.HTTP_201_CREATED)
def create_lesson(body: LessonCreate, current_user: CurrentUser, session: SessionDep):
    """Cria aula para 1 ou mais alunos.

    Com student_id (singular): cria aula individual — retorno tem created_count=1.
    Com student_ids (lista): cria dupla/turma em transação única — todos compartilham
    group_id; retorno lista todas as lessons criadas.
    """
    if current_user.role == UserRole.TEACHER and body.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode criar aulas para si mesmo.")

    return _handle(lambda: schedule_service.create_lesson_bulk(body, current_user.tenant_id, session))


@router.post("/lessons/recurring", response_model=RecurringLessonCreateResponse, status_code=status.HTTP_201_CREATED)
def create_recurring_lessons(body: RecurringLessonCreate, current_user: CurrentUser, session: SessionDep):
    if current_user.role == UserRole.TEACHER and body.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode criar aulas para si mesmo.")
    return _handle(lambda: schedule_service.create_recurring_lessons(body, current_user.tenant_id, session))


@router.post("/lessons/group", response_model=list[LessonRead], status_code=status.HTTP_201_CREATED)
def create_group_lessons(body: GroupLessonCreate, current_user: CurrentUser, session: SessionDep):
    """Cria N lessons no mesmo slot/professor compartilhando group_id.

    Atômico: rollback se qualquer aluno falhar (conflito externo, validação).
    Usado pelo modal "Agendar aula" quando o professor marca 2+ alunos
    desde o início (dupla/turma).
    """
    if current_user.role == UserRole.TEACHER and body.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode criar aulas para si mesmo.")
    return _handle(lambda: schedule_service.create_group_lessons(
        student_ids=body.student_ids,
        teacher_id=body.teacher_id,
        tenant_id=current_user.tenant_id,
        lesson_type=body.lesson_type,
        scheduled_at=body.scheduled_at,
        duration_minutes=body.duration_minutes,
        online_link=body.online_link,
        notes=body.notes,
        session=session,
    ))


@router.post("/lessons/group/recurring", response_model=RecurringLessonCreateResponse, status_code=status.HTTP_201_CREATED)
def create_recurring_group_lessons(body: GroupRecurringCreate, current_user: CurrentUser, session: SessionDep):
    """Cria série recorrente em grupo: (semanas × alunos) lessons.

    Combina recorrência semanal com aula em grupo. Pro mesmo slot semanal,
    N alunos compartilham group_id. Todas as lessons (todas as semanas e
    todos os alunos) compartilham 1 recurrence_group_id.

    Exemplo: dupla terça 19h × 4 semanas = 8 lessons.
    """
    if current_user.role == UserRole.TEACHER and body.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode criar aulas para si mesmo.")
    return _handle(lambda: schedule_service.create_recurring_group_lessons(body, current_user.tenant_id, session))


@router.get("/lessons/{lesson_id}", response_model=LessonRead)
def get_lesson(lesson_id: int, current_user: CurrentUser, session: SessionDep):
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)
    return lesson


@router.get("/lessons/{lesson_id}/group", response_model=list[LessonGroupMember])
def list_group_members(lesson_id: int, current_user: CurrentUser, session: SessionDep):
    """Lista todos os alunos da MESMA aula em grupo (mesmo group_id).

    Retorna lista vazia se a aula não pertence a um grupo. Filtra aulas
    CANCELLED — quem foi removido do grupo não aparece. COMPLETED/NO_SHOW
    permanecem (histórico do grupo após a aula). UI usa pra mostrar
    participantes no modal de detalhe — cada um com seus próprios botões
    de Completar/No-show/Cancelar individualmente.
    """
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)

    if not lesson.group_id:
        return []

    rows = session.exec(
        select(Lesson, Student.full_name)
        .join(Student, Lesson.student_id == Student.id)
        .where(
            Lesson.tenant_id == current_user.tenant_id,
            Lesson.group_id == lesson.group_id,
            Lesson.status != LessonStatus.CANCELLED,
        )
        .order_by(Lesson.id)
    ).all()

    return [
        LessonGroupMember(
            lesson_id=l.id,
            student_id=l.student_id,
            student_name=name,
            status=l.status,
        )
        for l, name in rows
    ]


@router.post("/lessons/{lesson_id}/group/add-student", response_model=LessonRead, status_code=status.HTTP_201_CREATED)
def add_student_to_group(
    lesson_id: int,
    body: GroupAddStudentBody,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Adiciona aluno ao grupo da aula (atomico).

    Funciona em 2 modos:
      1. Aula original ainda individual (group_id IS NULL) → seta
         group_id = own.id E cria nova Lesson, na mesma transação.
      2. Aula já é grupo → só cria nova Lesson com mesmo group_id.

    Rejeita se:
      - Aula pertence a série recorrente (recurrence_group_id IS NOT NULL).
        Transformar a 1ª em grupo dessincronizaria as demais ocorrências.
        Solução: o professor desvincula da série primeiro, depois agrega.
      - Aula não está SCHEDULED.
      - Aluno já está no grupo (membro ativo, não cancelado).
      - Aluno é o próprio student_id da aula original.

    Único endpoint = sem janela de inconsistência (sem PATCH+POST
    sequencial separados) e sem brecha pra setar group_id arbitrário.
    """
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)

    if lesson.status != LessonStatus.SCHEDULED:
        raise HTTPException(status_code=400, detail=f"Aula com status '{lesson.status}' não aceita novos alunos.")
    if body.student_id == lesson.student_id:
        raise HTTPException(status_code=400, detail="Aluno já está nesta aula.")

    # Validações de domínio: aluno existe no tenant
    schedule_service.validate_student_in_tenant(body.student_id, current_user.tenant_id, session)

    # Determina o group_id: se aula é individual, vira o id da própria
    # (convenção: "o primeiro vira o group_id"). Se já é grupo, usa o existente.
    is_first_addition = lesson.group_id is None
    group_id = lesson.id if is_first_addition else lesson.group_id

    # Defesa: aluno já no grupo (ativo)?
    if not is_first_addition:
        existing = session.exec(
            select(Lesson).where(
                Lesson.tenant_id == current_user.tenant_id,
                Lesson.group_id == group_id,
                Lesson.student_id == body.student_id,
                Lesson.status != LessonStatus.CANCELLED,
            )
        ).first()
        if existing:
            raise HTTPException(status_code=409, detail="Aluno já está neste grupo.")

    # Conflito de horário: passamos group_id pra ignorar a própria aula
    # original (e demais membros já cadastrados).
    _handle(lambda: schedule_service.check_conflicts(
        teacher_id=lesson.teacher_id,
        tenant_id=current_user.tenant_id,
        scheduled_at=lesson.scheduled_at,
        duration_minutes=lesson.duration_minutes,
        session=session,
        group_id=group_id,
    ))

    # Transação atômica: na 1ª adição, marca a aula original como grupo
    # ANTES de criar a nova. Se a criação falhar, rollback desfaz tudo.
    if is_first_addition:
        lesson.group_id = group_id
        lesson.updated_at = datetime.utcnow()
        session.add(lesson)

    new_lesson = Lesson(
        tenant_id=current_user.tenant_id,
        student_id=body.student_id,
        teacher_id=lesson.teacher_id,
        lesson_type=lesson.lesson_type,
        scheduled_at=lesson.scheduled_at,
        duration_minutes=lesson.duration_minutes,
        online_link=lesson.online_link,
        group_id=group_id,
    )
    session.add(new_lesson)
    session.commit()
    session.refresh(new_lesson)
    return new_lesson


@router.post(
    "/lessons/{lesson_id}/series/add-student",
    response_model=SeriesAddStudentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_student_to_series(
    lesson_id: int,
    body: SeriesAddStudentBody,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Adiciona aluno em TODAS as aulas futuras da série recorrente.

    Caso de uso: turma já existe (terça/quinta 19h × 12 semanas) e novo
    aluno entra no meio do semestre. Cria 1 lesson dele em cada slot
    futuro compartilhando o group_id daquele slot. Se a série era
    individual, promove pra grupo automaticamente.

    Retorna contadores (added/skipped_duplicate/skipped_conflict/total)
    pra UI mostrar feedback claro sem precisar refetch.
    """
    # Valida ownership via get_lesson; service em seguida revalida tenant.
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)

    result = _handle(lambda: schedule_service.add_student_to_series(
        anchor_lesson_id=lesson_id,
        student_id=body.student_id,
        tenant_id=current_user.tenant_id,
        session=session,
    ))
    return SeriesAddStudentResponse(**result)


@router.patch("/lessons/{lesson_id}", response_model=LessonRead)
def update_lesson(lesson_id: int, body: LessonUpdate, current_user: CurrentUser, session: SessionDep):
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)

    if lesson.status != LessonStatus.SCHEDULED:
        raise HTTPException(status_code=400, detail=f"Não é possível alterar uma aula com status '{lesson.status}'.")

    update_data = body.model_dump(exclude_unset=True)
    new_scheduled_at = update_data.get("scheduled_at", lesson.scheduled_at)
    new_duration = update_data.get("duration_minutes", lesson.duration_minutes)

    if "scheduled_at" in update_data or "duration_minutes" in update_data:
        _handle(lambda: schedule_service.check_conflicts(
            teacher_id=lesson.teacher_id,
            tenant_id=current_user.tenant_id,
            scheduled_at=new_scheduled_at,
            duration_minutes=new_duration,
            session=session,
            exclude_lesson_id=lesson.id,
            group_id=lesson.group_id,
        ))

    for field, value in update_data.items():
        setattr(lesson, field, value)
    lesson.updated_at = datetime.utcnow()
    session.add(lesson)
    session.commit()
    session.refresh(lesson)
    return lesson


@router.patch("/lessons/{lesson_id}/series", response_model=list[LessonRead])
def update_lesson_series(lesson_id: int, body: RecurringLessonUpdate, current_user: CurrentUser, session: SessionDep):
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)

    if lesson.status != LessonStatus.SCHEDULED:
        raise HTTPException(status_code=400, detail=f"Não é possível alterar uma aula com status '{lesson.status}'.")

    update_data = body.model_dump(exclude_unset=True)
    update_data.pop("apply_to", None)

    if body.apply_to == RecurrenceApplyTo.THIS_LESSON:
        new_scheduled_at = update_data.get("scheduled_at", lesson.scheduled_at)
        new_duration = update_data.get("duration_minutes", lesson.duration_minutes)

        if "scheduled_at" in update_data or "duration_minutes" in update_data:
            _handle(lambda: schedule_service.check_conflicts(
                teacher_id=lesson.teacher_id,
                tenant_id=current_user.tenant_id,
                scheduled_at=new_scheduled_at,
                duration_minutes=new_duration,
                session=session,
                exclude_lesson_id=lesson.id,
                group_id=lesson.group_id,
            ))

        for field, value in update_data.items():
            setattr(lesson, field, value)
        lesson.updated_at = datetime.utcnow()
        session.add(lesson)
        session.commit()
        session.refresh(lesson)
        return [lesson]

    if not lesson.recurrence_group_id:
        raise HTTPException(status_code=422, detail="Esta aula não pertence a uma série recorrente.")

    targets = session.exec(
        select(Lesson).where(
            Lesson.recurrence_group_id == lesson.recurrence_group_id,
            Lesson.tenant_id == current_user.tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at >= lesson.scheduled_at,
        ).order_by(Lesson.scheduled_at)
    ).all()

    if not targets:
        raise HTTPException(status_code=404, detail="Nenhuma aula futura encontrada na série.")

    schedule_delta: Optional[timedelta] = None
    if "scheduled_at" in update_data:
        schedule_delta = update_data["scheduled_at"] - lesson.scheduled_at

    for target in targets:
        new_scheduled_at = target.scheduled_at + schedule_delta if schedule_delta else target.scheduled_at
        new_duration = update_data.get("duration_minutes", target.duration_minutes)

        if schedule_delta is not None or "duration_minutes" in update_data:
            _handle(lambda: schedule_service.check_conflicts(
                teacher_id=target.teacher_id,
                tenant_id=current_user.tenant_id,
                scheduled_at=new_scheduled_at,
                duration_minutes=new_duration,
                session=session,
                exclude_lesson_id=target.id,
                group_id=target.group_id,
            ))

        if schedule_delta:
            target.scheduled_at = new_scheduled_at
        for field, value in update_data.items():
            if field != "scheduled_at":
                setattr(target, field, value)
        target.updated_at = datetime.utcnow()
        session.add(target)

    session.commit()
    for target in targets:
        session.refresh(target)
    return targets


@router.post("/lessons/{lesson_id}/complete", response_model=LessonRead)
def complete_lesson(lesson_id: int, body: LessonComplete, current_user: CurrentUser, session: SessionDep):
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)

    if lesson.status != LessonStatus.SCHEDULED:
        raise HTTPException(status_code=400, detail=f"Apenas aulas SCHEDULED podem ser concluídas. Status atual: '{lesson.status}'.")
    if lesson.scheduled_at > datetime.utcnow():
        raise HTTPException(status_code=400, detail="Não é possível concluir uma aula que ainda não ocorreu.")

    lesson.status = body.status
    if body.notes is not None:
        lesson.notes = body.notes
    lesson.updated_at = datetime.utcnow()
    session.add(lesson)
    session.commit()
    session.refresh(lesson)
    return lesson


@router.post("/lessons/{lesson_id}/cancel", response_model=LessonRead)
def cancel_lesson(lesson_id: int, body: LessonCancelRequest, current_user: CurrentUser, session: SessionDep):
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)
    return _handle(lambda: schedule_service.cancel_lesson(
        lesson_id=lesson_id,
        tenant_id=current_user.tenant_id,
        cancelled_by=current_user.id,
        reason=body.reason,
        cancel_series=body.cancel_series,
        session=session,
        skip_time_check=current_user.role in (UserRole.OWNER, UserRole.ADMIN),
        scope=body.scope,
    ))


@router.post("/lessons/{lesson_id}/restore-rescheduled", response_model=LessonRead)
def restore_lesson_rescheduled(
    lesson_id: int,
    body: LessonRestoreBody,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Restaura aula CANCELLED como SCHEDULED em novo horário.

    Caso de uso: professor cancela aula de hoje, aluno depois remarca
    pra outro dia. Em vez de criar nova lesson (perde histórico),
    restaura a mesma com o novo scheduled_at.
    """
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)
    return _handle(lambda: schedule_service.restore_lesson_rescheduled(
        lesson_id=lesson_id,
        tenant_id=current_user.tenant_id,
        scheduled_at=body.scheduled_at,
        duration_minutes=body.duration_minutes,
        session=session,
    ))


@router.post("/lessons/{lesson_id}/reschedule", response_model=RescheduleResponse, status_code=status.HTTP_201_CREATED)
def reschedule_lesson(
    lesson_id: int,
    body: LessonRescheduleRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """Marca aula como RESCHEDULED (laranja) e cria nova aula agendada.

    Disponível para aulas com status NO_SHOW ou SCHEDULED.
    A aula original recebe status RESCHEDULED; a nova é criada como SCHEDULED
    com os mesmos student/teacher/tipo da original.
    """
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))
    _assert_teacher_owns_lesson(lesson, current_user)
    return _handle(lambda: schedule_service.reschedule_lesson(
        lesson_id=lesson_id,
        tenant_id=current_user.tenant_id,
        new_scheduled_at=body.new_scheduled_at,
        duration_minutes=body.duration_minutes,
        reason=body.reason,
        session=session,
    ))


@router.delete("/lessons/{lesson_id}", status_code=204)
def delete_lesson(
    lesson_id: int,
    current_user: OwnerOrAdmin,
    session: SessionDep,
    scope: LessonScope = Query(default=LessonScope.OCCURRENCE),
):
    """Hard delete de aula(s). OWNER/ADMIN only.

    scope=occurrence      → deleta só esta aula (default)
    scope=series          → deleta toda a série (recurrence_group_id)
    scope=occurrence_group → deleta todos da turma nesta data
    scope=group_forward   → deleta turma daqui pra frente
    """
    lesson = _handle(lambda: schedule_service.get_lesson(lesson_id, current_user.tenant_id, session))

    if scope == LessonScope.OCCURRENCE:
        session.delete(lesson)

    elif scope == LessonScope.SERIES and lesson.recurrence_group_id:
        targets = session.exec(
            select(Lesson).where(
                Lesson.recurrence_group_id == lesson.recurrence_group_id,
                Lesson.tenant_id == current_user.tenant_id,
            )
        ).all()
        for t in targets:
            session.delete(t)

    elif scope == LessonScope.OCCURRENCE_GROUP and lesson.group_id:
        targets = session.exec(
            select(Lesson).where(
                Lesson.group_id == lesson.group_id,
                Lesson.tenant_id == current_user.tenant_id,
                Lesson.scheduled_at == lesson.scheduled_at,
            )
        ).all()
        for t in targets:
            session.delete(t)

    elif scope == LessonScope.GROUP_FORWARD and lesson.group_id:
        targets = session.exec(
            select(Lesson).where(
                Lesson.group_id == lesson.group_id,
                Lesson.tenant_id == current_user.tenant_id,
                Lesson.scheduled_at >= lesson.scheduled_at,
            )
        ).all()
        for t in targets:
            session.delete(t)

    else:
        session.delete(lesson)

    session.commit()


# ---------------------------------------------------------------------------
# Disponibilidade
# ---------------------------------------------------------------------------

@router.get("/availability/check", response_model=AvailabilityCheck)
def check_availability(
    current_user: CurrentUser,
    session: SessionDep,
    teacher_id: int = Query(...),
    scheduled_at: datetime = Query(...),
    duration_minutes: int = Query(default=60),
):
    if duration_minutes not in {30, 45, 60}:
        raise HTTPException(status_code=400, detail="Duração inválida.")
    if current_user.role == UserRole.TEACHER and teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode verificar sua própria disponibilidade.")

    _handle(lambda: schedule_service.validate_teacher_in_tenant(teacher_id, current_user.tenant_id, session))
    return schedule_service.check_availability(teacher_id, current_user.tenant_id, scheduled_at, duration_minutes, session)


@router.get("/availability/", response_model=list[AvailabilitySlotRead])
def list_availability(
    current_user: CurrentUser,
    session: SessionDep,
    teacher_id: Optional[int] = Query(default=None),
):
    query = select(AvailabilitySlot).where(
        AvailabilitySlot.tenant_id == current_user.tenant_id,
        AvailabilitySlot.is_active == True,
    )
    if current_user.role == UserRole.TEACHER:
        query = query.where(AvailabilitySlot.teacher_id == current_user.id)
    elif teacher_id is not None:
        query = query.where(AvailabilitySlot.teacher_id == teacher_id)
    return session.exec(query.order_by(AvailabilitySlot.weekday, AvailabilitySlot.start_time)).all()


@router.post("/availability/", response_model=AvailabilitySlotRead, status_code=status.HTTP_201_CREATED)
def create_availability(body: AvailabilitySlotCreate, current_user: CurrentUser, session: SessionDep):
    if current_user.role == UserRole.TEACHER and body.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode definir sua própria disponibilidade.")

    _handle(lambda: schedule_service.validate_teacher_in_tenant(body.teacher_id, current_user.tenant_id, session))

    slot = AvailabilitySlot(
        tenant_id=current_user.tenant_id,
        teacher_id=body.teacher_id,
        weekday=body.weekday,
        start_time=body.start_time,
        end_time=body.end_time,
    )
    session.add(slot)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Já existe um slot de disponibilidade para este dia e horário.")
    session.refresh(slot)
    return slot


@router.delete("/availability/{slot_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_availability(slot_id: int, current_user: CurrentUser, session: SessionDep):
    slot = session.exec(
        select(AvailabilitySlot).where(
            AvailabilitySlot.id == slot_id,
            AvailabilitySlot.tenant_id == current_user.tenant_id,
        )
    ).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Slot não encontrado.")
    if current_user.role == UserRole.TEACHER and slot.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")
    session.delete(slot)
    session.commit()


# ---------------------------------------------------------------------------
# Bloqueios de horário
# ---------------------------------------------------------------------------

@router.get("/blocks/", response_model=list[TimeBlockRead])
def list_blocks(
    current_user: CurrentUser,
    session: SessionDep,
    teacher_id: Optional[int] = Query(default=None),
    from_date: Optional[date] = Query(default=None),
    to_date: Optional[date] = Query(default=None),
):
    query = select(TimeBlock).where(TimeBlock.tenant_id == current_user.tenant_id)
    if current_user.role == UserRole.TEACHER:
        query = query.where(TimeBlock.teacher_id == current_user.id)
    elif teacher_id is not None:
        query = query.where(TimeBlock.teacher_id == teacher_id)
    if from_date:
        query = query.where(TimeBlock.ends_at >= day_start_utc(from_date))
    if to_date:
        query = query.where(TimeBlock.starts_at <= day_end_utc(to_date))
    return session.exec(query.order_by(TimeBlock.starts_at)).all()


@router.post("/blocks/", response_model=TimeBlockCreateResponse, status_code=status.HTTP_201_CREATED)
def create_block(body: TimeBlockCreate, current_user: CurrentUser, session: SessionDep):
    if current_user.role == UserRole.TEACHER and body.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Professor só pode criar bloqueios para si mesmo.")

    _handle(lambda: schedule_service.validate_teacher_in_tenant(body.teacher_id, current_user.tenant_id, session))

    block, affected_count = schedule_service.create_time_block(
        teacher_id=body.teacher_id,
        tenant_id=current_user.tenant_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        reason=body.reason,
        session=session,
    )
    return TimeBlockCreateResponse(**block.model_dump(), affected_lessons_count=affected_count)


@router.delete("/blocks/{block_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_block(block_id: int, current_user: CurrentUser, session: SessionDep):
    block = session.exec(
        select(TimeBlock).where(TimeBlock.id == block_id, TimeBlock.tenant_id == current_user.tenant_id)
    ).first()
    if not block:
        raise HTTPException(status_code=404, detail="Bloqueio não encontrado.")
    if current_user.role == UserRole.TEACHER and block.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")
    session.delete(block)
    session.commit()


# ---------------------------------------------------------------------------
# Capacidade produtiva
# ---------------------------------------------------------------------------

@router.get("/capacity", response_model=ScheduleCapacityResponse)
def get_capacity(
    current_user: CurrentUser,
    session: SessionDep,
    from_date: date = Query(...),
    to_date: date = Query(...),
    teacher_id: Optional[int] = Query(default=None),
    slot_minutes: int = Query(default=60),
):
    if to_date < from_date:
        raise HTTPException(status_code=400, detail="to_date deve ser >= from_date.")
    if (to_date - from_date).days > 31:
        raise HTTPException(status_code=400, detail="Período máximo de 31 dias.")

    if current_user.role == UserRole.TEACHER:
        target_ids = [current_user.id]
        name_map = {current_user.id: current_user.full_name}
    elif teacher_id is not None:
        user = session.get(User, teacher_id)
        target_ids = [teacher_id]
        name_map = {teacher_id: user.full_name if user else f"Prof. #{teacher_id}"}
    else:
        teachers = session.exec(
            select(User).where(
                User.tenant_id == current_user.tenant_id,
                User.is_active == True,
                User.role.in_(list(_TEACHER_ROLES)),
            )
        ).all()
        target_ids = [t.id for t in teachers]
        name_map = {t.id: t.full_name for t in teachers}

    teacher_results = schedule_service.compute_capacity(
        teacher_ids=target_ids,
        teacher_names=name_map,
        tenant_id=current_user.tenant_id,
        from_date=from_date,
        to_date=to_date,
        slot_minutes=slot_minutes,
        session=session,
    )

    totals_cap = sum(r["capacity_total"] for r in teacher_results)
    totals_occ = sum(r["occupied"] for r in teacher_results)
    totals_blk = sum(r["blocked"] for r in teacher_results)
    totals_avl = totals_cap - totals_occ - totals_blk
    totals_denom = totals_cap - totals_blk
    totals_rate = round(totals_occ / totals_denom, 4) if totals_denom > 0 else None

    # Receita potencial = slots livres × ticket médio dos alunos ativos.
    # Considera só alunos com monthly_value configurado (pacotes/avulsas ficam
    # de fora porque não geram receita recorrente previsível).
    student_rows = session.exec(
        select(Student.monthly_value, Student.weekly_frequency).where(
            Student.tenant_id == current_user.tenant_id,
            Student.is_active == True,
            Student.monthly_value.is_not(None),  # type: ignore[union-attr]
            Student.monthly_value > 0,
        )
    ).all()
    if student_rows:
        avg_monthly = sum(s.monthly_value for s in student_rows) / len(student_rows)
        avg_weekly = sum((s.weekly_frequency or 1) for s in student_rows) / len(student_rows)
        # ~4 semanas/mês × frequência semanal = aulas/mês típicas por aluno
        revenue_per_hour = avg_monthly / max(1.0, 4 * avg_weekly)
        revenue_potential = round(revenue_per_hour * totals_avl, 2)
    else:
        avg_monthly = 0.0
        revenue_per_hour = 0.0
        revenue_potential = 0.0

    return ScheduleCapacityResponse(
        from_date=from_date,
        to_date=to_date,
        slot_minutes=slot_minutes,
        teachers=[TeacherCapacity(**r) for r in teacher_results],
        totals=CapacityTotals(
            capacity_total=totals_cap,
            occupied=totals_occ,
            blocked=totals_blk,
            available=totals_avl,
            occupation_rate=totals_rate,
            revenue_potential=revenue_potential,
            ticket_average_monthly=round(avg_monthly, 2),
            revenue_per_hour=round(revenue_per_hour, 2),
        ),
    )
