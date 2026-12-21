"""
Serviço de agenda — lógica de negócio desacoplada do router.

Responsabilidades:
  - Validação de professor/aluno no tenant
  - Detecção de conflitos de horário (aulas e bloqueios)
  - Criação de aulas recorrentes com dedup de conflitos
  - Verificação de disponibilidade do professor
  - Cancelamento com propagação para série
"""

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.core.timezone import combine_sp_to_utc, day_end_utc, day_start_utc, from_utc_naive, to_utc
from app.models.schedule import AvailabilitySlot, Lesson, LessonStatus, LessonType, TimeBlock
from app.models.student import Student
from app.models.user import User, UserRole
from app.schemas.schedule import (
    ALLOWED_DURATIONS,
    AvailabilityCheck,
    BulkLessonCreateResponse,
    LessonCreate,
    LessonRead,
    LessonScope,
    RecurrenceApplyTo,
    RecurringLessonCreate,
    RecurringLessonCreateResponse,
    RescheduleResponse,
    TimeBlockCreateResponse,
)

logger = logging.getLogger(__name__)

_TEACHER_ROLES = {UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER}


# ---------------------------------------------------------------------------
# Erros de domínio
# ---------------------------------------------------------------------------

class ScheduleError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class ConflictError(ScheduleError):
    """Conflito de agenda. `reason` diz qual regra barrou, para a recorrência
    conseguir explicar ao professor o que corrigir (em vez de "conflito"):
    "lesson" | "block" | "availability" | "student" | "other"."""

    def __init__(self, message: str, reason: str = "other"):
        super().__init__(message, 409)
        self.reason = reason


# ---------------------------------------------------------------------------
# Helpers de busca e validação
# ---------------------------------------------------------------------------

def get_lesson(lesson_id: int, tenant_id: int, session: Session) -> Lesson:
    lesson = session.exec(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.tenant_id == tenant_id)
    ).first()
    if not lesson:
        raise ScheduleError("Aula não encontrada.", 404)
    return lesson


def validate_teacher_in_tenant(teacher_id: int, tenant_id: int, session: Session) -> User:
    teacher = session.exec(
        select(User).where(User.id == teacher_id, User.tenant_id == tenant_id, User.is_active == True)
    ).first()
    if not teacher:
        raise ScheduleError("Professor não encontrado neste tenant.", 404)
    if teacher.role not in _TEACHER_ROLES:
        raise ScheduleError("O usuário indicado não possui papel de professor.", 422)
    return teacher


def validate_student_in_tenant(student_id: int, tenant_id: int, session: Session) -> Student:
    student = session.exec(
        select(Student).where(
            Student.id == student_id, Student.tenant_id == tenant_id, Student.is_active == True
        )
    ).first()
    if not student:
        raise ScheduleError("Aluno não encontrado.", 404)
    return student


# ---------------------------------------------------------------------------
# Lógica de conflito de horário
# ---------------------------------------------------------------------------

def lesson_end(scheduled_at: datetime, duration_minutes: int) -> datetime:
    return scheduled_at + timedelta(minutes=duration_minutes)


def _slot_covers(
    teacher_id: int,
    tenant_id: int,
    scheduled_at: datetime,
    duration_minutes: int,
    session: Session,
) -> bool:
    """True se existe AvailabilitySlot ATIVO do professor cobrindo a aula.

    `scheduled_at` chega como UTC naive (como o banco salva). Convertemos
    para SP aware antes de extrair weekday/time — sem isso, aula 22h SP
    seg vira 01h UTC ter e o gate procura na terça (não acha) — gate
    inútil pra qualquer horário ≥ 21h SP. Ver app.core.timezone.

    Aulas que cruzam meia-noite (raro) são rejeitadas — nenhum slot
    diário consegue cobrir esse caso.
    """
    end_at_utc = lesson_end(scheduled_at, duration_minutes)
    start_sp = from_utc_naive(scheduled_at)
    end_sp = from_utc_naive(end_at_utc)

    if end_sp.date() != start_sp.date():
        return False

    return session.exec(
        select(AvailabilitySlot).where(
            AvailabilitySlot.teacher_id == teacher_id,
            AvailabilitySlot.tenant_id == tenant_id,
            AvailabilitySlot.weekday == start_sp.weekday(),
            AvailabilitySlot.is_active == True,
            AvailabilitySlot.start_time <= start_sp.time(),
            AvailabilitySlot.end_time >= end_sp.time(),
        )
    ).first() is not None


# ---------------------------------------------------------------------------
# Mensagens que o professor consegue resolver sozinho
# ---------------------------------------------------------------------------

_WEEKDAYS_PT = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

_SKIP_REASON_LABEL = {
    "availability": "fora da disponibilidade do professor",
    "lesson": "o professor já tem aula nesse horário",
    "block": "o professor tem um bloqueio nesse horário",
    "student": "o aluno já tem aula nesse horário",
}

# Mesmo motivo, para contagem: "2 em que o professor já tem aula".
_COUNT_REASON_LABEL = {
    "availability": "fora da disponibilidade do professor",
    "lesson": "em que o professor já tem aula",
    "block": "em que o professor tem bloqueio",
    "student": "em que o aluno já tem aula",
}

_MAX_DATES_IN_MESSAGE = 5


def _teacher_name(teacher_id: int, session: Session) -> str:
    teacher = session.get(User, teacher_id)
    return teacher.full_name if teacher and teacher.full_name else "o professor"


def _has_active_slots(teacher_id: int, tenant_id: int, session: Session) -> bool:
    return session.exec(
        select(AvailabilitySlot.id).where(
            AvailabilitySlot.teacher_id == teacher_id,
            AvailabilitySlot.tenant_id == tenant_id,
            AvailabilitySlot.is_active == True,
        )
    ).first() is not None


def _no_slots_message(name: str) -> str:
    return (
        f"{name} ainda não tem nenhum horário de disponibilidade cadastrado. "
        "Cadastre a disponibilidade do professor e agende de novo."
    )


def availability_message(
    teacher_id: int,
    tenant_id: int,
    scheduled_at: datetime,
    duration_minutes: int,
    session: Session,
) -> str:
    """Explica por que o horário não cabe na grade e o que fazer.

    Sempre contém a palavra "disponibilidade": a tela de agendamento usa isso
    para mostrar o link "Configurar disponibilidade".
    """
    name = _teacher_name(teacher_id, session)
    if not _has_active_slots(teacher_id, tenant_id, session):
        return _no_slots_message(name)
    start = from_utc_naive(scheduled_at)
    end = from_utc_naive(lesson_end(scheduled_at, duration_minutes))
    return (
        f"O horário de {_WEEKDAYS_PT[start.weekday()]} das {start:%H:%M} às {end:%H:%M} "
        f"está fora da disponibilidade cadastrada de {name}. "
        "Escolha um horário dentro da grade ou ajuste a disponibilidade do professor."
    )


def _skip_entry(lesson_dt: datetime, err: "ConflictError") -> str:
    """Linha de `skipped_conflicts`: data no horário de Brasília + motivo."""
    label = _SKIP_REASON_LABEL.get(err.reason, err.message.rstrip("."))
    return f"{from_utc_naive(lesson_dt):%d/%m/%Y %H:%M} — {label}"


def _nothing_created_error(
    skipped: list[tuple[datetime, "ConflictError"]],
    teacher_id: int,
    tenant_id: int,
    session: Session,
) -> "ConflictError":
    """Erro da recorrência quando NENHUMA aula foi criada, dizendo o motivo
    real e o que corrigir (antes: "todos os horários têm conflito" + datas
    em UTC, mesmo quando o problema era falta de disponibilidade)."""
    reasons = {err.reason for _, err in skipped}

    if reasons == {"availability"}:
        name = _teacher_name(teacher_id, session)
        if not _has_active_slots(teacher_id, tenant_id, session):
            return ConflictError("Nenhuma aula criada: " + _no_slots_message(name), reason="availability")
        combos: dict[tuple[int, str], str] = {}
        for lesson_dt, _ in skipped:
            sp = from_utc_naive(lesson_dt)
            combos[(sp.weekday(), f"{sp:%H:%M}")] = f"{_WEEKDAYS_PT[sp.weekday()]} às {sp:%H:%M}"
        horarios = [combos[k] for k in sorted(combos)]
        verbo = "está" if len(horarios) == 1 else "estão"
        return ConflictError(
            f"Nenhuma aula criada: {', '.join(horarios)} {verbo} fora da disponibilidade "
            f"cadastrada de {name}. Ajuste a disponibilidade do professor ou escolha outro horário.",
            reason="availability",
        )

    counts: dict[str, int] = {}
    for _, err in skipped:
        counts[err.reason] = counts.get(err.reason, 0) + 1
    motivos = "; ".join(
        f"{n} {_COUNT_REASON_LABEL.get(r, 'com conflito')}"
        for r, n in sorted(counts.items(), key=lambda kv: -kv[1])
    )
    datas = [_skip_entry(dt, err) for dt, err in skipped[:_MAX_DATES_IN_MESSAGE]]
    extra = f" (e mais {len(skipped) - _MAX_DATES_IN_MESSAGE})" if len(skipped) > _MAX_DATES_IN_MESSAGE else ""
    return ConflictError(
        f"Nenhuma aula criada. Motivos: {motivos}. Datas: {'; '.join(datas)}{extra}.",
        reason=max(counts, key=counts.get),
    )


def check_conflicts(
    teacher_id: int,
    tenant_id: int,
    scheduled_at: datetime,
    duration_minutes: int,
    session: Session,
    exclude_lesson_id: Optional[int] = None,
    group_id: Optional[int] = None,
    student_id: Optional[int] = None,
    skip_availability_check: bool = False,
) -> None:
    """
    Verifica conflitos de horário para o professor.

    Três checagens em ordem:
      1. Sobreposição com outra Lesson scheduled.
      2. Sobreposição com TimeBlock (férias, médico).
      3. NOVO: aula precisa cair dentro de um AvailabilitySlot ativo do
         professor. Antes este check só existia em /availability/check —
         permitindo que aulas nascessem fora da grade e desconfigurassem
         o cálculo de capacidade.

    `group_id`: quando preenchido, sobreposições com aulas do MESMO grupo
    são permitidas — caso de uso "aulas em grupo/dupla" onde N alunos
    compartilham slot + professor. Aula sem group_id (avulsa) continua
    sendo bloqueada por qualquer sobreposição.

    Lança ConflictError em qualquer falha.
    """
    end_at = lesson_end(scheduled_at, duration_minutes)

    conflict_query = select(Lesson).where(
        Lesson.teacher_id == teacher_id,
        Lesson.tenant_id == tenant_id,
        Lesson.status == LessonStatus.SCHEDULED,
        Lesson.scheduled_at < end_at,
    )
    if exclude_lesson_id is not None:
        conflict_query = conflict_query.where(Lesson.id != exclude_lesson_id)

    for candidate in session.exec(conflict_query).all():
        if lesson_end(candidate.scheduled_at, candidate.duration_minutes) > scheduled_at:
            # Aulas do MESMO grupo (dupla/turma) compartilham slot por design.
            # Só conflita se grupos diferentes (ou pelo menos um for avulso).
            if group_id is not None and candidate.group_id == group_id:
                continue
            raise ConflictError(
                f"Conflito de horário: já existe aula agendada para "
                f"{from_utc_naive(candidate.scheduled_at).strftime('%d/%m/%Y %H:%M')}.",
                reason="lesson",
            )

    block = session.exec(
        select(TimeBlock).where(
            TimeBlock.teacher_id == teacher_id,
            TimeBlock.tenant_id == tenant_id,
            TimeBlock.starts_at < end_at,
            TimeBlock.ends_at > scheduled_at,
        )
    ).first()
    if block:
        raise ConflictError(
            f"Conflito com bloqueio de horário: professor indisponível de "
            f"{from_utc_naive(block.starts_at).strftime('%d/%m/%Y %H:%M')} "
            f"até {from_utc_naive(block.ends_at).strftime('%d/%m/%Y %H:%M')}.",
            reason="block",
        )

    if not skip_availability_check and not _slot_covers(teacher_id, tenant_id, scheduled_at, duration_minutes, session):
        raise ConflictError(
            availability_message(teacher_id, tenant_id, scheduled_at, duration_minutes, session),
            reason="availability",
        )

    # Conflito por aluno: bloqueia agendar o mesmo aluno em dois horários sobrepostos.
    if student_id is not None:
        student_query = select(Lesson).where(
            Lesson.student_id == student_id,
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at < end_at,
        )
        if exclude_lesson_id is not None:
            student_query = student_query.where(Lesson.id != exclude_lesson_id)
        for sl in session.exec(student_query).all():
            if lesson_end(sl.scheduled_at, sl.duration_minutes) > scheduled_at:
                raise ConflictError(
                    f"Aluno já tem aula agendada às {from_utc_naive(sl.scheduled_at).strftime('%d/%m/%Y %H:%M')} neste horário.",
                    reason="student",
                )


# ---------------------------------------------------------------------------
# Criação de aula com múltiplos alunos (dupla / turma)
# ---------------------------------------------------------------------------

def create_lesson_bulk(
    body: LessonCreate,
    tenant_id: int,
    session: Session,
) -> BulkLessonCreateResponse:
    """Cria aula para 1 ou N alunos no mesmo slot/professor.

    Se student_ids tiver 1 aluno: cria aula individual (sem group_id).
    Se student_ids tiver 2+: cria N aulas compartilhando group_id (dupla/turma)
    em uma única transação.

    O group_id é sempre o id da primeira lesson criada na transação.
    """
    student_ids = body.resolved_student_ids()

    validate_teacher_in_tenant(body.teacher_id, tenant_id, session)
    for sid in student_ids:
        validate_student_in_tenant(sid, tenant_id, session)

    is_group = len(student_ids) > 1

    created: list[Lesson] = []
    # group_id provisório: será o id da 1ª aula, atribuído após flush
    temp_group_id: Optional[int] = None

    for sid in student_ids:
        check_conflicts(
            teacher_id=body.teacher_id,
            tenant_id=tenant_id,
            scheduled_at=body.scheduled_at,
            duration_minutes=body.duration_minutes,
            session=session,
            group_id=temp_group_id,
            student_id=sid,
        )
        lesson = Lesson(
            tenant_id=tenant_id,
            student_id=sid,
            teacher_id=body.teacher_id,
            lesson_type=body.lesson_type,
            scheduled_at=body.scheduled_at,
            duration_minutes=body.duration_minutes,
            online_link=body.online_link,
            notes=body.notes,
            group_id=temp_group_id,  # None até flush do primeiro
        )
        session.add(lesson)
        session.flush()

        if temp_group_id is None and is_group:
            temp_group_id = lesson.id
            lesson.group_id = lesson.id
            session.add(lesson)
        elif is_group:
            lesson.group_id = temp_group_id
            session.add(lesson)

        created.append(lesson)

    session.commit()
    for lesson in created:
        session.refresh(lesson)

    return BulkLessonCreateResponse(
        group_id=temp_group_id or created[0].id,
        created_count=len(created),
        lessons=created,
    )


# ---------------------------------------------------------------------------
# Criação de aulas recorrentes
# ---------------------------------------------------------------------------

def build_recurring_datetimes(body: RecurringLessonCreate) -> list[datetime]:
    """Gera a lista de datetimes da recorrência (UTC naive — pronto pra
    persistir no banco).

    Interpretação de fuso:
      - `start_date`, `end_date`: datas civis em São Paulo (sem ambiguidade).
      - `start_time`: hora de SP. Convertemos com `combine_sp_to_utc` para
        que recorrências criadas com horário >= 21h SP NÃO escorreguem pro
        dia anterior em UTC (bug do `localTimeToUTC` antigo do frontend).
      - `first_lesson_at`: já vem com offset do frontend (ISO aware) — só
        normalizamos pra UTC.

    Retorno: UTC naive (para manter consistência com o resto do código que
    usa `datetime.utcnow()`).
    """
    datetimes: list[datetime] = []

    if body.first_lesson_at is not None and body.weeks is not None:
        first_utc = to_utc(body.first_lesson_at).replace(tzinfo=None)
        for week in range(body.weeks):
            datetimes.append(first_utc + timedelta(weeks=week))
    else:
        weekdays = {int(day) for day in (body.weekdays or [])}
        current_date = body.start_date
        max_end_date = body.end_date

        if max_end_date is None and body.max_occurrences is not None:
            max_end_date = body.start_date + timedelta(days=366)

        # weekday_times permite horário diferente por dia (ex: sex 19h, sáb 8h).
        time_map = (
            {wt.weekday: wt.start_time for wt in body.weekday_times}
            if body.weekday_times
            else {}
        )

        while current_date and max_end_date and current_date <= max_end_date:
            wday = current_date.weekday()
            if wday in weekdays:
                # Usa horário específico do dia se existir, senão start_time global.
                t = time_map.get(wday, body.start_time)
                dt_utc_aware = combine_sp_to_utc(current_date, t)
                datetimes.append(dt_utc_aware.replace(tzinfo=None))
                if body.max_occurrences is not None and len(datetimes) >= body.max_occurrences:
                    break
            current_date = current_date + timedelta(days=1)

    return sorted(set(datetimes))


def create_recurring_lessons(
    body: RecurringLessonCreate,
    tenant_id: int,
    session: Session,
) -> RecurringLessonCreateResponse:
    """Cria série recorrente para 1 ou N alunos.

    Com 1 aluno: comportamento original.
    Com N alunos (student_ids): cria grade alunos × datas. Todos os alunos
    de uma mesma data compartilham group_id; todos de um mesmo aluno
    compartilham recurrence_group_id. Conflitos em uma data são pulados
    para todos os alunos daquela data.
    """
    student_ids = body.resolved_student_ids()
    is_group = len(student_ids) > 1

    for sid in student_ids:
        validate_student_in_tenant(sid, tenant_id, session)
    validate_teacher_in_tenant(body.teacher_id, tenant_id, session)

    lesson_datetimes = build_recurring_datetimes(body)

    if not lesson_datetimes:
        raise ScheduleError(
            "A regra informada não gerou nenhuma ocorrência para criação.", 422
        )

    # Para grupo: per_student_created[sid] = [Lesson, ...]
    # Para individual: usa lista única.
    per_student_created: dict[int, list[Lesson]] = {sid: [] for sid in student_ids}
    skipped: list[tuple[datetime, ConflictError]] = []

    for lesson_dt in lesson_datetimes:
        # Verifica conflito para todos os alunos desta data. Se qualquer um
        # conflitar com o PROFESSOR (not group-member), pula a data inteira.
        date_group_id: Optional[int] = None  # group_id dos membros já criados nesta data

        date_ok = True
        for sid in student_ids:
            try:
                check_conflicts(
                    teacher_id=body.teacher_id,
                    tenant_id=tenant_id,
                    scheduled_at=lesson_dt,
                    duration_minutes=body.duration_minutes,
                    session=session,
                    group_id=date_group_id,
                    student_id=sid,
                )
            except ConflictError as err:
                # Registra a data uma vez (o break sai no 1º aluno que falha),
                # com o motivo, para a resposta explicar o que corrigir.
                skipped.append((lesson_dt, err))
                date_ok = False
                break

        if not date_ok:
            continue

        # Cria as aulas dos N alunos para esta data
        date_lessons: list[Lesson] = []
        for sid in student_ids:
            lesson = Lesson(
                tenant_id=tenant_id,
                student_id=sid,
                teacher_id=body.teacher_id,
                lesson_type=body.lesson_type,
                scheduled_at=lesson_dt,
                duration_minutes=body.duration_minutes,
                online_link=body.online_link,
                recurrence_group_id=None,
                group_id=date_group_id,
            )
            session.add(lesson)
            session.flush()

            if date_group_id is None and is_group:
                date_group_id = lesson.id
                lesson.group_id = lesson.id
                session.add(lesson)
            elif is_group:
                lesson.group_id = date_group_id
                session.add(lesson)

            date_lessons.append(lesson)
            per_student_created[sid].append(lesson)

    all_created = [l for lessons in per_student_created.values() for l in lessons]

    if not all_created:
        raise _nothing_created_error(skipped, body.teacher_id, tenant_id, session)

    skipped_conflicts = [_skip_entry(dt, err) for dt, err in skipped]

    # Atribui recurrence_group_id por aluno ANTES do commit para garantir
    # que o valor seja persistido (after-commit, SQLAlchemy expira os objetos).
    for sid in student_ids:
        lessons_for_student = per_student_created[sid]
        if lessons_for_student:
            rec_group_id = lessons_for_student[0].id
            for lesson in lessons_for_student:
                lesson.recurrence_group_id = rec_group_id
                session.add(lesson)

    session.commit()
    for lesson in all_created:
        session.refresh(lesson)

    # recurrence_group_id retornado = primeiro aluno (compatibilidade)
    first_student_lessons = per_student_created[student_ids[0]]
    recurrence_group_id = first_student_lessons[0].recurrence_group_id

    if skipped_conflicts:
        logger.info(
            "Recorrência criada com %d aulas; %d conflitos pulados: %s",
            len(all_created), len(skipped_conflicts), skipped_conflicts,
        )

    return RecurringLessonCreateResponse(
        recurrence_group_id=recurrence_group_id,
        created_count=len(all_created),
        skipped_count=len(skipped_conflicts),
        skipped_conflicts=skipped_conflicts,
        lessons=all_created,
    )


def create_group_lessons(
    student_ids: list[int],
    teacher_id: int,
    tenant_id: int,
    lesson_type: LessonType,
    scheduled_at: datetime,
    duration_minutes: int,
    online_link: Optional[str],
    notes: Optional[str],
    session: Session,
) -> list[Lesson]:
    """Cria N lessons no mesmo slot/professor compartilhando group_id.

    Atômico: se qualquer aluno falha (conflito externo, validação),
    rollback de todas. Por design, as N aulas do grupo não conflitam
    entre si — check_conflicts recebe group_id pra dispensar a colisão.

    Convenção do group_id: usa o id da primeira lesson criada (mesma
    convenção do endpoint /lessons/{id}/group/add-student). Garante
    referência estável independente de ordem de inserção.
    """
    validate_teacher_in_tenant(teacher_id, tenant_id, session)
    for sid in student_ids:
        validate_student_in_tenant(sid, tenant_id, session)

    # Primeiro: conflict check ANTES de criar — falha rápido se o slot
    # já tem outra aula (avulsa ou de outro grupo). group_id=None aqui
    # porque ainda não criamos; depois passamos o id real na 2ª+.
    check_conflicts(
        teacher_id=teacher_id,
        tenant_id=tenant_id,
        scheduled_at=scheduled_at,
        duration_minutes=duration_minutes,
        session=session,
    )

    created: list[Lesson] = []
    for sid in student_ids:
        lesson = Lesson(
            tenant_id=tenant_id,
            student_id=sid,
            teacher_id=teacher_id,
            lesson_type=lesson_type,
            scheduled_at=scheduled_at,
            duration_minutes=duration_minutes,
            online_link=online_link,
            notes=notes,
            # group_id provisório — atribuído após o flush da 1ª.
            group_id=None,
        )
        session.add(lesson)
        session.flush()
        created.append(lesson)

    # 1ª lesson vira o group_id de referência. Atribui a todas.
    group_id = created[0].id
    for lesson in created:
        lesson.group_id = group_id

    session.commit()
    for lesson in created:
        session.refresh(lesson)
    return created


def create_recurring_group_lessons(
    body: "GroupRecurringCreate",
    tenant_id: int,
    session: Session,
) -> RecurringLessonCreateResponse:
    """Cria série recorrente em grupo: (semanas × alunos) lessons.

    Cada slot semanal tem N alunos compartilhando o mesmo group_id daquela
    semana. Todas as lessons (de todas as semanas e todos os alunos)
    compartilham 1 recurrence_group_id.

    Conflito em uma semana cancela aquela semana inteira (não cria nenhum
    aluno daquele slot) e pula pra próxima — não bloqueia a série toda.

    Exemplo: dupla terça 19h por 4 semanas → 8 lessons (2 alunos × 4
    semanas), 4 group_ids distintos, 1 recurrence_group_id.
    """
    validate_teacher_in_tenant(body.teacher_id, tenant_id, session)
    for sid in body.student_ids:
        validate_student_in_tenant(sid, tenant_id, session)

    # Reusa o gerador de datetimes da recorrência normal — same shape.
    # weekday_times (horário por dia) é passado adiante quando preenchido;
    # gerador sabe lidar com ele OU com start_time único.
    recurring_shim = RecurringLessonCreate(
        student_id=body.student_ids[0],   # ignorado pelo gerador
        teacher_id=body.teacher_id,
        weekdays=body.weekdays,
        start_date=body.start_date,
        end_date=body.end_date,
        start_time=body.start_time,
        weekday_times=body.weekday_times,
        max_occurrences=body.max_occurrences,
    )
    lesson_datetimes = build_recurring_datetimes(recurring_shim)

    if not lesson_datetimes:
        raise ScheduleError(
            "A regra informada não gerou nenhuma ocorrência para criação.", 422
        )

    created: list[Lesson] = []
    skipped: list[tuple[datetime, ConflictError]] = []

    for lesson_dt in lesson_datetimes:
        # Conflict check antes de criar QUALQUER aluno desse slot. Se o
        # slot conflita com aula externa, pula a semana inteira.
        try:
            check_conflicts(
                teacher_id=body.teacher_id,
                tenant_id=tenant_id,
                scheduled_at=lesson_dt,
                duration_minutes=body.duration_minutes,
                session=session,
            )
        except ConflictError as err:
            skipped.append((lesson_dt, err))
            continue

        # Cria N lessons (uma por aluno) no slot. group_id da semana
        # será o id da primeira lesson dessa semana.
        week_lessons: list[Lesson] = []
        for sid in body.student_ids:
            lesson = Lesson(
                tenant_id=tenant_id,
                student_id=sid,
                teacher_id=body.teacher_id,
                lesson_type=body.lesson_type,
                scheduled_at=lesson_dt,
                duration_minutes=body.duration_minutes,
                online_link=body.online_link,
            )
            session.add(lesson)
            session.flush()
            week_lessons.append(lesson)

        # Mesmo group_id pra todos os alunos dessa semana.
        week_group_id = week_lessons[0].id
        for lesson in week_lessons:
            lesson.group_id = week_group_id
        created.extend(week_lessons)

    if not created:
        raise _nothing_created_error(skipped, body.teacher_id, tenant_id, session)

    skipped_conflicts = [_skip_entry(dt, err) for dt, err in skipped]

    # recurrence_group_id compartilhado entre TODAS as aulas (de todas as
    # semanas e todos os alunos). Usa o id da primeira lesson criada.
    recurrence_group_id = created[0].id
    for lesson in created:
        lesson.recurrence_group_id = recurrence_group_id

    session.commit()
    for lesson in created:
        session.refresh(lesson)

    if skipped_conflicts:
        logger.info(
            "Recorrência em grupo criada: %d aulas; %d slots pulados: %s",
            len(created), len(skipped_conflicts), skipped_conflicts,
        )

    return RecurringLessonCreateResponse(
        recurrence_group_id=recurrence_group_id,
        created_count=len(created),
        skipped_count=len(skipped_conflicts),
        skipped_conflicts=skipped_conflicts,
        lessons=created,
    )


def add_student_to_series(
    anchor_lesson_id: int,
    student_id: int,
    tenant_id: int,
    session: Session,
) -> dict:
    """Adiciona um aluno em todas as aulas FUTURAS de uma série recorrente.

    Caso de uso: turma já criada (terça/quinta 19h × 12 semanas) e novo
    aluno entra no meio do semestre. Em vez de abrir cada aula e adicionar
    individualmente, este endpoint cria a lesson dele em cada slot futuro
    da série compartilhando o group_id daquele slot.

    Pula slots onde:
      - O aluno já está participando (skipped_duplicate).
      - O slot conflita com aula externa ao grupo (skipped_conflict).

    Retorna contadores pra UI mostrar feedback claro.
    """
    anchor = get_lesson(anchor_lesson_id, tenant_id, session)
    if not anchor.recurrence_group_id:
        raise ScheduleError(
            "Esta aula não pertence a uma série recorrente.", 422
        )
    validate_student_in_tenant(student_id, tenant_id, session)

    # Pega todas as aulas SCHEDULED futuras da série, agrupadas por slot.
    # Inclui a anchor mesmo se for "hoje" — limite é scheduled_at >= anchor.
    series_lessons = session.exec(
        select(Lesson).where(
            Lesson.recurrence_group_id == anchor.recurrence_group_id,
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at >= anchor.scheduled_at,
        ).order_by(Lesson.scheduled_at)
    ).all()

    if not series_lessons:
        raise ScheduleError(
            "Nenhuma aula futura encontrada na série.", 404
        )

    # Agrupa por (scheduled_at, group_id) — cada slot é uma entrada única.
    # Se a série não tinha group_id (foi avulsa antes), tratamos cada lesson
    # como seu próprio "grupo" — adicionar aluno transforma em dupla.
    slots: dict[datetime, dict] = {}
    for lesson in series_lessons:
        if lesson.scheduled_at in slots:
            # Slot já registrado (provavelmente já é grupo). Acumula
            # student_ids existentes pra dedup.
            slots[lesson.scheduled_at]["existing_student_ids"].add(lesson.student_id)
            slots[lesson.scheduled_at]["lessons"].append(lesson)
            # Garante que group_id está setado se ALGUMA lesson do slot tem.
            if lesson.group_id and not slots[lesson.scheduled_at]["group_id"]:
                slots[lesson.scheduled_at]["group_id"] = lesson.group_id
        else:
            slots[lesson.scheduled_at] = {
                "lessons": [lesson],
                "group_id": lesson.group_id,
                "duration_minutes": lesson.duration_minutes,
                "teacher_id": lesson.teacher_id,
                "lesson_type": lesson.lesson_type,
                "online_link": lesson.online_link,
                "existing_student_ids": {lesson.student_id},
            }

    added: list[Lesson] = []
    skipped_duplicate = 0
    skipped_conflict = 0
    series_total = len(slots)

    for slot_dt, info in slots.items():
        # Dedup: aluno já está no slot
        if student_id in info["existing_student_ids"]:
            skipped_duplicate += 1
            continue

        # Conflito externo: passa group_id pra ignorar membros do próprio
        # grupo. Se não tinha group_id, passa None e qualquer aula no slot
        # vai dar conflito (não esperado porque já achamos lesson no slot).
        try:
            check_conflicts(
                teacher_id=info["teacher_id"],
                tenant_id=tenant_id,
                scheduled_at=slot_dt,
                duration_minutes=info["duration_minutes"],
                session=session,
                exclude_lesson_id=info["lessons"][0].id,  # exclui a anchor da série
                group_id=info["group_id"],
            )
        except ConflictError:
            skipped_conflict += 1
            continue

        # Se o slot ainda não tem group_id (série de individual), promove
        # todas as lessons existentes pra grupo usando id da 1ª como ref.
        if not info["group_id"]:
            new_group_id = info["lessons"][0].id
            for existing in info["lessons"]:
                existing.group_id = new_group_id
                session.add(existing)
            info["group_id"] = new_group_id

        new_lesson = Lesson(
            tenant_id=tenant_id,
            student_id=student_id,
            teacher_id=info["teacher_id"],
            lesson_type=info["lesson_type"],
            scheduled_at=slot_dt,
            duration_minutes=info["duration_minutes"],
            online_link=info["online_link"],
            group_id=info["group_id"],
            recurrence_group_id=anchor.recurrence_group_id,
        )
        session.add(new_lesson)
        added.append(new_lesson)

    session.commit()
    for lesson in added:
        session.refresh(lesson)

    return {
        "added_count": len(added),
        "skipped_duplicate_count": skipped_duplicate,
        "skipped_conflict_count": skipped_conflict,
        "series_total": series_total,
    }


# ---------------------------------------------------------------------------
# Cancelamento com propagação para série
# ---------------------------------------------------------------------------

def cancel_lesson(
    lesson_id: int,
    tenant_id: int,
    cancelled_by: int,
    reason: Optional[str],
    cancel_series: bool,
    session: Session,
    skip_time_check: bool = False,
    scope: "LessonScope" = None,
) -> Lesson:
    """Cancela aula(s) de acordo com o escopo informado.

    scope (preferido sobre cancel_series):
      occurrence       — só esta aula
      occurrence_group — toda a turma nesta data (mesmo group_id)
      student_forward  — este aluno, daqui pra frente na série
      group_forward    — toda a turma, daqui pra frente
      series           — série inteira deste aluno

    cancel_series=True é legado e equivale a student_forward.
    """
    from app.schemas.schedule import LessonScope as _Scope

    lesson = get_lesson(lesson_id, tenant_id, session)

    if lesson.status != LessonStatus.SCHEDULED:
        raise ScheduleError(
            f"Apenas aulas SCHEDULED podem ser canceladas. Status atual: '{lesson.status}'."
        )

    now = datetime.utcnow()

    if not skip_time_check and lesson.scheduled_at - now < timedelta(hours=1):
        raise ScheduleError(
            "Cancelamento não permitido com menos de 1 hora de antecedência."
        )

    # Resolve escopo efetivo
    if scope is None:
        effective_scope = _Scope.STUDENT_FORWARD if cancel_series else _Scope.OCCURRENCE
    else:
        effective_scope = scope

    def _cancel(l: Lesson) -> None:
        l.status = LessonStatus.CANCELLED
        l.cancelled_at = now
        l.cancelled_by = cancelled_by
        l.cancellation_reason = reason
        l.updated_at = now
        session.add(l)

    _cancel(lesson)

    if effective_scope == _Scope.OCCURRENCE_GROUP and lesson.group_id:
        # Cancela todos os alunos do mesmo grupo nesta data
        group_mates = session.exec(
            select(Lesson).where(
                Lesson.group_id == lesson.group_id,
                Lesson.tenant_id == tenant_id,
                Lesson.status == LessonStatus.SCHEDULED,
                Lesson.id != lesson.id,
                Lesson.scheduled_at == lesson.scheduled_at,
            )
        ).all()
        for mate in group_mates:
            _cancel(mate)

    elif effective_scope == _Scope.STUDENT_FORWARD and lesson.recurrence_group_id:
        # Cancela este aluno daqui pra frente na série
        future = session.exec(
            select(Lesson).where(
                Lesson.recurrence_group_id == lesson.recurrence_group_id,
                Lesson.tenant_id == tenant_id,
                Lesson.status == LessonStatus.SCHEDULED,
                Lesson.scheduled_at > lesson.scheduled_at,
            )
        ).all()
        for future_lesson in future:
            _cancel(future_lesson)

    elif effective_scope == _Scope.GROUP_FORWARD and lesson.group_id and lesson.recurrence_group_id:
        # Cancela toda a turma daqui pra frente.
        # group_id é único por data, então não podemos filtrar por group_id nas datas futuras.
        # Estratégia: encontra os alunos que compartilham o mesmo horário desta data
        # (mesmo group_id atual) e cancela os futuros de cada série individual.
        companion_student_ids = session.exec(
            select(Lesson.student_id).where(
                Lesson.group_id == lesson.group_id,
                Lesson.tenant_id == tenant_id,
            )
        ).all()

        for companion_sid in companion_student_ids:
            # Encontra a série (recurrence_group_id) do companheiro para datas futuras
            companion_series = session.exec(
                select(Lesson).where(
                    Lesson.student_id == companion_sid,
                    Lesson.teacher_id == lesson.teacher_id,
                    Lesson.tenant_id == tenant_id,
                    Lesson.status == LessonStatus.SCHEDULED,
                    Lesson.scheduled_at > lesson.scheduled_at,
                    Lesson.recurrence_group_id.is_not(None),
                )
            ).all()
            for cl in companion_series:
                _cancel(cl)

    elif effective_scope == _Scope.SERIES and lesson.recurrence_group_id:
        # Cancela toda a série deste aluno (passado + futuro)
        all_series = session.exec(
            select(Lesson).where(
                Lesson.recurrence_group_id == lesson.recurrence_group_id,
                Lesson.tenant_id == tenant_id,
                Lesson.status == LessonStatus.SCHEDULED,
                Lesson.id != lesson.id,
            )
        ).all()
        for sl in all_series:
            _cancel(sl)

    session.commit()
    session.refresh(lesson)
    return lesson


def restore_lesson_rescheduled(
    lesson_id: int,
    tenant_id: int,
    scheduled_at: datetime,
    duration_minutes: int,
    session: Session,
) -> Lesson:
    """Restaura uma aula CANCELLED como SCHEDULED em um novo horário.

    Caso de uso: aluno cancelou a aula de hoje mas vai remarcar pra
    amanhã. O professor cancela (vira CANCELLED), depois acessa a aula
    cancelada na agenda (toggle "mostrar canceladas") e clica
    "Restaurar com novo horário".

    Preserva a mesma Lesson.id — histórico de notificações, vínculo com
    aluno, group_id, recurrence_group_id continuam intactos. Apenas
    status volta pra SCHEDULED, scheduled_at vira o novo valor, e os
    metadados de cancelamento são zerados.

    Valida conflito no novo horário antes de salvar. Respeita group_id
    pra que aulas em grupo possam ser restauradas no mesmo slot juntas.
    """
    lesson = get_lesson(lesson_id, tenant_id, session)

    if lesson.status != LessonStatus.CANCELLED:
        raise ScheduleError(
            f"Apenas aulas CANCELLED podem ser restauradas. Status atual: '{lesson.status}'."
        )

    if duration_minutes not in ALLOWED_DURATIONS:
        raise ScheduleError(
            f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos."
        )

    # Conflito no NOVO horário, passando group_id pra ignorar membros do
    # próprio grupo (se a aula era em grupo, restaurar não deve dar conflito
    # com os outros que também estão sendo restaurados no mesmo slot).
    check_conflicts(
        teacher_id=lesson.teacher_id,
        tenant_id=tenant_id,
        scheduled_at=scheduled_at,
        duration_minutes=duration_minutes,
        session=session,
        exclude_lesson_id=lesson.id,
        group_id=lesson.group_id,
    )

    lesson.status = LessonStatus.SCHEDULED
    lesson.scheduled_at = scheduled_at
    lesson.duration_minutes = duration_minutes
    lesson.cancelled_at = None
    lesson.cancelled_by = None
    lesson.cancellation_reason = None
    lesson.updated_at = datetime.utcnow()
    session.add(lesson)
    session.commit()
    session.refresh(lesson)
    return lesson


# ---------------------------------------------------------------------------
# Remarcação de aulas (no_show → rescheduled + nova aula)
# ---------------------------------------------------------------------------

def reschedule_lesson(
    lesson_id: int,
    tenant_id: int,
    new_scheduled_at: datetime,
    duration_minutes: Optional[int],
    reason: Optional[str],
    session: Session,
) -> RescheduleResponse:
    """Marca aula como RESCHEDULED e cria nova aula no novo horário.

    Fluxo do professor: marcar falta → clicar "Remarcar aula" → escolher
    nova data/hora → aula original fica laranja (RESCHEDULED) + nova aula
    azul (SCHEDULED) é criada imediatamente com os mesmos student/teacher/type.

    skip_availability_check=True: remarcação não exige slot de disponibilidade
    cadastrado — professores sem grade não ficam bloqueados de remarcar aulas.
    O conflito de horário com outras aulas ainda é verificado.
    """
    lesson = get_lesson(lesson_id, tenant_id, session)

    if lesson.status not in (LessonStatus.NO_SHOW, LessonStatus.SCHEDULED):
        raise ScheduleError(
            f"Apenas aulas NO_SHOW ou SCHEDULED podem ser remarcadas. Status atual: '{lesson.status}'.",
            400,
        )

    new_dur = duration_minutes if duration_minutes is not None else lesson.duration_minutes
    if new_dur not in ALLOWED_DURATIONS:
        raise ScheduleError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")

    # Valida que o professor ainda está ativo no tenant antes de criar a nova aula.
    validate_teacher_in_tenant(lesson.teacher_id, tenant_id, session)

    check_conflicts(
        teacher_id=lesson.teacher_id,
        tenant_id=tenant_id,
        scheduled_at=new_scheduled_at,
        duration_minutes=new_dur,
        session=session,
        student_id=lesson.student_id,
        skip_availability_check=True,
    )

    # Marca original como remarcada
    now = datetime.utcnow()
    lesson.status = LessonStatus.RESCHEDULED
    lesson.cancellation_reason = reason
    lesson.updated_at = now
    session.add(lesson)

    # Cria nova aula
    new_lesson = Lesson(
        tenant_id=tenant_id,
        student_id=lesson.student_id,
        teacher_id=lesson.teacher_id,
        lesson_type=lesson.lesson_type,
        scheduled_at=new_scheduled_at,
        duration_minutes=new_dur,
        online_link=lesson.online_link,
    )
    session.add(new_lesson)
    session.commit()
    session.refresh(lesson)
    session.refresh(new_lesson)

    return RescheduleResponse(
        original=LessonRead.model_validate(lesson),
        new_lesson=LessonRead.model_validate(new_lesson),
    )


# ---------------------------------------------------------------------------
# Verificação de disponibilidade
# ---------------------------------------------------------------------------

def check_availability(
    teacher_id: int,
    tenant_id: int,
    scheduled_at: datetime,
    duration_minutes: int,
    session: Session,
) -> AvailabilityCheck:
    end_at = lesson_end(scheduled_at, duration_minutes)

    # 1. Conflito com aula existente
    candidates = session.exec(
        select(Lesson).where(
            Lesson.teacher_id == teacher_id,
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at < end_at,
        )
    ).all()
    for candidate in candidates:
        if lesson_end(candidate.scheduled_at, candidate.duration_minutes) > scheduled_at:
            return AvailabilityCheck(
                available=False,
                conflict_type="lesson",
                conflict_detail=f"Aula agendada às {from_utc_naive(candidate.scheduled_at).strftime('%H:%M')}.",
            )

    # 2. Conflito com bloqueio
    block = session.exec(
        select(TimeBlock).where(
            TimeBlock.teacher_id == teacher_id,
            TimeBlock.tenant_id == tenant_id,
            TimeBlock.starts_at < end_at,
            TimeBlock.ends_at > scheduled_at,
        )
    ).first()
    if block:
        return AvailabilityCheck(
            available=False,
            conflict_type="block",
            conflict_detail=f"Professor bloqueado: {block.reason or 'indisponível'}.",
        )

    # 3. Verifica slot de disponibilidade cadastrado (com fix de timezone via
    # _slot_covers — antes este bloco comparava UTC naive com SP literal e
    # rejeitava aulas legítimas ≥ 21h SP por causa do dia mudar em UTC).
    if not _slot_covers(teacher_id, tenant_id, scheduled_at, duration_minutes, session):
        return AvailabilityCheck(
            available=False,
            conflict_type="outside_availability",
            conflict_detail=availability_message(teacher_id, tenant_id, scheduled_at, duration_minutes, session),
        )

    return AvailabilityCheck(available=True)


# ---------------------------------------------------------------------------
# Criação de bloqueio com contagem de aulas afetadas
# ---------------------------------------------------------------------------

def create_time_block(
    teacher_id: int,
    tenant_id: int,
    starts_at: datetime,
    ends_at: datetime,
    reason: Optional[str],
    session: Session,
) -> tuple[TimeBlock, int]:
    """Cria bloqueio e retorna (block, affected_lessons_count)."""
    candidates = session.exec(
        select(Lesson).where(
            Lesson.teacher_id == teacher_id,
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at < ends_at,
        )
    ).all()
    affected_count = sum(
        1 for l in candidates
        if lesson_end(l.scheduled_at, l.duration_minutes) > starts_at
    )

    if affected_count:
        logger.warning(
            "Bloqueio criado com %d aulas SCHEDULED no intervalo (%s a %s) para teacher_id=%d",
            affected_count, starts_at, ends_at, teacher_id,
        )

    block = TimeBlock(
        tenant_id=tenant_id,
        teacher_id=teacher_id,
        starts_at=starts_at,
        ends_at=ends_at,
        reason=reason,
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    return block, affected_count


# ---------------------------------------------------------------------------
# Capacidade produtiva
# ---------------------------------------------------------------------------

def compute_capacity(
    teacher_ids: list[int],
    teacher_names: dict[int, str],
    tenant_id: int,
    from_date: date,
    to_date: date,
    slot_minutes: int,
    session: Session,
) -> list[dict]:
    """
    Calcula capacidade produtiva por professor no período.

    Para cada professor, itera cada dia do período, quebra os AvailabilitySlots
    em slots de slot_minutes e classifica cada slot como:
      - bloqueado  → coberto por TimeBlock
      - ocupado    → há Lesson scheduled ou completed no horário
      - disponível → nenhuma das anteriores

    Taxa de ocupação = ocupados / (capacidade_total - bloqueados).
    Retorna lista de dicts prontos para TeacherCapacity.

    REGRA DE NEGÓCIO (não regredir):
    Esta função usa EXCLUSIVAMENTE AvailabilitySlot (disponibilidade INDIVIDUAL
    do professor) como base de capacidade. NÃO usar Tenant.business_hours aqui —
    business_hours é apenas referência operacional da escola. Se a escola opera
    08-20 e dois professores só fazem 08-12, calcular capacidade por business_hours
    inflaria 16h de capacidade fictícia que ninguém atende. Cada professor define
    sua própria grade; a escola apenas a abriga.

    TODO(duração-variável): hoje uma aula com duration > slot_minutes marca só
    o primeiro slot como ocupado. Quando houver aulas de duração variável,
    refatorar para interval-overlap entre (scheduled_at, +duration) e cada slot.
    """
    if not teacher_ids:
        return []

    from_dt = day_start_utc(from_date)
    to_dt   = day_end_utc(to_date)

    # --- slots de disponibilidade semanal (grade) ---
    slots = session.exec(
        select(AvailabilitySlot).where(
            AvailabilitySlot.tenant_id == tenant_id,
            AvailabilitySlot.teacher_id.in_(teacher_ids),
            AvailabilitySlot.is_active == True,
        )
    ).all()

    # índice: (teacher_id, weekday) → [(start_time, end_time), ...]
    slot_index: dict[tuple[int, int], list[tuple]] = {}
    for s in slots:
        key = (s.teacher_id, s.weekday)
        slot_index.setdefault(key, []).append((s.start_time, s.end_time))

    # --- aulas no período (scheduled ou completed) ---
    lessons = session.exec(
        select(Lesson.teacher_id, Lesson.scheduled_at).where(
            Lesson.tenant_id == tenant_id,
            Lesson.teacher_id.in_(teacher_ids),
            Lesson.status.in_([LessonStatus.SCHEDULED, LessonStatus.COMPLETED]),
            Lesson.scheduled_at >= from_dt,
            Lesson.scheduled_at <= to_dt,
        )
    ).all()
    occupied_set: set[tuple[int, datetime]] = {
        (tid, sat.replace(second=0, microsecond=0)) for tid, sat in lessons
    }

    # --- bloqueios no período ---
    blocks = session.exec(
        select(TimeBlock).where(
            TimeBlock.tenant_id == tenant_id,
            TimeBlock.teacher_id.in_(teacher_ids),
            TimeBlock.starts_at < to_dt,
            TimeBlock.ends_at > from_dt,
        )
    ).all()
    block_index: dict[int, list[TimeBlock]] = {}
    for b in blocks:
        block_index.setdefault(b.teacher_id, []).append(b)

    # --- classificar por professor ---
    results = []
    slot_delta = timedelta(minutes=slot_minutes)

    for tid in teacher_ids:
        cap = occ = blk = 0
        current = from_date
        teacher_blocks = block_index.get(tid, [])

        while current <= to_date:
            weekday = current.weekday()
            for (start_t, end_t) in slot_index.get((tid, weekday), []):
                t = start_t
                while True:
                    slot_end_dt = datetime.combine(current, t) + slot_delta
                    if slot_end_dt.time() > end_t:
                        break
                    # converte SP → UTC naive para comparar com Lesson.scheduled_at
                    slot_utc = combine_sp_to_utc(current, t).replace(tzinfo=None)
                    slot_key = slot_utc.replace(second=0, microsecond=0)
                    cap += 1
                    if any(b.starts_at <= slot_key < b.ends_at for b in teacher_blocks):
                        blk += 1
                    elif (tid, slot_key) in occupied_set:
                        occ += 1
                    t = slot_end_dt.time()
            current += timedelta(days=1)

        denom = cap - blk
        rate = round(occ / denom, 4) if denom > 0 else None
        results.append({
            "teacher_id": tid,
            "teacher_name": teacher_names.get(tid, f"Prof. #{tid}"),
            "capacity_total": cap,
            "occupied": occ,
            "blocked": blk,
            "available": cap - occ - blk,
            "occupation_rate": rate,
        })

    return results
