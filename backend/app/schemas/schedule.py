from datetime import date, datetime, time, timedelta, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, field_serializer, field_validator, model_validator

from app.models.schedule import LessonStatus, LessonType, Weekday
from app.schemas._datetime import fmt_utc_z as _fmt_utc


def _to_utc_naive(v: datetime) -> datetime:
    """Normaliza datetime (aware ou naive) para UTC naive."""
    if v.tzinfo is not None:
        v = v.astimezone(timezone.utc).replace(tzinfo=None)
    return v

ALLOWED_DURATIONS = {30, 45, 60}


# ---------------------------------------------------------------------------
# Aulas
# ---------------------------------------------------------------------------

class LessonCreate(BaseModel):
    student_id: Optional[int] = None
    student_ids: Optional[list[int]] = None
    teacher_id: int
    lesson_type: LessonType = LessonType.ONLINE
    scheduled_at: datetime
    duration_minutes: int = 60
    online_link: Optional[str] = None
    notes: Optional[str] = None
    # Aulas em grupo: N alunos no mesmo slot/professor compartilham group_id.
    # Default null = aula individual. UI envia o id da primeira aula do grupo
    # ao adicionar mais alunos no mesmo horário.
    group_id: Optional[int] = None

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, v: datetime) -> datetime:
        v_utc = _to_utc_naive(v)
        if v_utc < datetime.utcnow() - timedelta(hours=25):
            raise ValueError("Não é possível agendar aulas com mais de 24h no passado.")
        return v_utc.replace(second=0, microsecond=0)

    @model_validator(mode="after")
    def validate_students(self) -> "LessonCreate":
        has_single = self.student_id is not None
        has_multi = self.student_ids is not None and len(self.student_ids) > 0
        if not has_single and not has_multi:
            raise ValueError("Informe student_id ou student_ids.")
        if has_single and has_multi:
            raise ValueError("Use student_id ou student_ids, não ambos.")
        if has_multi and len(self.student_ids) < 1:
            raise ValueError("student_ids deve ter ao menos 1 aluno.")
        if has_multi:
            # Deduplica preservando ordem
            seen: set[int] = set()
            deduped: list[int] = []
            for sid in self.student_ids:
                if sid not in seen:
                    seen.add(sid)
                    deduped.append(sid)
            self.student_ids = deduped
        return self

    def resolved_student_ids(self) -> list[int]:
        if self.student_ids:
            return self.student_ids
        return [self.student_id]


class WeekdayTime(BaseModel):
    """Horário específico por dia da semana para agenda fixa flexível."""
    weekday: int    # 0=seg..6=dom
    start_time: time

    @field_validator("start_time")
    @classmethod
    def normalize(cls, v: time) -> time:
        return v.replace(second=0, microsecond=0)


class RecurringLessonCreate(BaseModel):
    """
    Cria uma série de aulas recorrentes.

    Compatibilidade legada:
        - first_lesson_at + weeks

    Novo formato (agenda fixa):
        - weekdays + start_date + start_time + (end_date ou max_occurrences)
        - ou weekdays + start_date + weekday_times + (end_date ou max_occurrences)
          (weekday_times permite horário diferente por dia — ex: sex 19h e sáb 8h)

    Para criar turma recorrente (grupo + série), use student_ids com 2+ alunos.
    """
    student_id: Optional[int] = None
    student_ids: Optional[list[int]] = None
    teacher_id: int
    lesson_type: LessonType = LessonType.ONLINE
    first_lesson_at: Optional[datetime] = None
    duration_minutes: int = 60
    weeks: Optional[int] = None
    weekdays: Optional[list[Weekday]] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    start_time: Optional[time] = None
    weekday_times: Optional[list[WeekdayTime]] = None
    max_occurrences: Optional[int] = None
    online_link: Optional[str] = None

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("weeks")
    @classmethod
    def validate_weeks(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not 1 <= v <= 20:
            raise ValueError("O número de semanas deve ser entre 1 e 20.")
        return v

    @field_validator("max_occurrences")
    @classmethod
    def validate_max_occurrences(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not 1 <= v <= 120:
            raise ValueError("max_occurrences deve ser entre 1 e 120.")
        return v

    @field_validator("first_lesson_at")
    @classmethod
    def validate_first_lesson(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return v
        v_utc = _to_utc_naive(v)
        if v_utc < datetime.utcnow() - timedelta(hours=25):
            raise ValueError("A primeira aula não pode ter mais de 24h no passado.")
        return v_utc.replace(second=0, microsecond=0)

    @field_validator("weekdays")
    @classmethod
    def validate_weekdays(cls, v: Optional[list[Weekday]]) -> Optional[list[Weekday]]:
        if v is None:
            return v
        unique = sorted(set(v), key=int)
        if not unique:
            raise ValueError("Informe ao menos um dia da semana.")
        return unique

    @field_validator("start_time")
    @classmethod
    def normalize_start_time(cls, v: Optional[time]) -> Optional[time]:
        if v is None:
            return v
        return v.replace(second=0, microsecond=0)

    @model_validator(mode="after")
    def validate_mode(self) -> "RecurringLessonCreate":
        # Validação de alunos
        has_single = self.student_id is not None
        has_multi = self.student_ids is not None and len(self.student_ids) > 0
        if not has_single and not has_multi:
            raise ValueError("Informe student_id ou student_ids.")
        if has_single and has_multi:
            raise ValueError("Use student_id ou student_ids, não ambos.")
        if has_multi:
            seen: set[int] = set()
            deduped: list[int] = []
            for sid in self.student_ids:
                if sid not in seen:
                    seen.add(sid)
                    deduped.append(sid)
            self.student_ids = deduped

        # Validação de modo de recorrência
        legacy_mode = self.first_lesson_at is not None and self.weeks is not None
        fixed_mode = (
            self.weekdays is not None
            or self.start_date is not None
            or self.start_time is not None
            or self.weekday_times is not None
        )

        if legacy_mode and fixed_mode:
            raise ValueError("Use apenas um formato de recorrência por requisição.")

        if legacy_mode:
            return self

        if not fixed_mode:
            raise ValueError(
                "Informe first_lesson_at + weeks (legado) ou weekdays + start_date + (start_time ou weekday_times) + (end_date ou max_occurrences)."
            )

        if self.weekdays is None or self.start_date is None:
            raise ValueError("Para agenda fixa informe weekdays e start_date.")

        has_time = self.start_time is not None or self.weekday_times is not None
        if not has_time:
            raise ValueError("Para agenda fixa informe start_time (único) ou weekday_times (por dia).")

        if self.start_time is not None and self.weekday_times is not None:
            raise ValueError("Use start_time OU weekday_times, não ambos.")

        if self.weekday_times is not None:
            wt_days = {wt.weekday for wt in self.weekday_times}
            wd_days = {int(w) for w in self.weekdays}
            if wt_days != wd_days:
                raise ValueError("weekday_times deve ter exatamente um horário para cada dia em weekdays.")

        if self.end_date is None and self.max_occurrences is None:
            raise ValueError("Para agenda fixa informe end_date ou max_occurrences.")

        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date deve ser maior ou igual a start_date.")

        return self

    def resolved_student_ids(self) -> list[int]:
        if self.student_ids:
            return self.student_ids
        return [self.student_id]


class BulkLessonCreateResponse(BaseModel):
    """Resposta de criação de aula em grupo (múltiplos alunos, horário único)."""
    group_id: int
    created_count: int
    lessons: list["LessonRead"]


class RecurringLessonCreateResponse(BaseModel):
    recurrence_group_id: int
    created_count: int
    skipped_count: int
    skipped_conflicts: list[str]
    lessons: list["LessonRead"]


class RecurrenceApplyTo(str, Enum):
    THIS_LESSON = "this_lesson"
    THIS_AND_FUTURE = "this_and_future"


class RecurringLessonUpdate(BaseModel):
    apply_to: RecurrenceApplyTo = RecurrenceApplyTo.THIS_LESSON
    scheduled_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    lesson_type: Optional[LessonType] = None
    online_link: Optional[str] = None

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is not None:
            v_utc = _to_utc_naive(v)
            if v_utc < datetime.utcnow() - timedelta(hours=25):
                raise ValueError("Não é possível remarcar aula para mais de 24h no passado.")
            return v_utc.replace(second=0, microsecond=0)
        return v

    @model_validator(mode="after")
    def validate_payload(self) -> "RecurringLessonUpdate":
        if not any(
            field in self.model_fields_set
            for field in ("scheduled_at", "duration_minutes", "lesson_type", "online_link")
        ):
            raise ValueError("Informe ao menos um campo para atualização.")
        return self


class LessonUpdate(BaseModel):
    scheduled_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    lesson_type: Optional[LessonType] = None
    online_link: Optional[str] = None
    notes: Optional[str] = None
    # group_id NÃO é editável aqui — fluxo de criar grupo passa pelo
    # endpoint atômico POST /lessons/{id}/group/add-student, que faz a
    # mudança da aula original + criação da 2ª na mesma transação. Permitir
    # via PATCH abriria brecha pra setar group_id arbitrário (ex: id de
    # aula de outro tenant) e quebraria a invariante "aulas do mesmo grupo
    # compartilham slot + professor".

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is not None:
            v_utc = _to_utc_naive(v)
            if v_utc < datetime.utcnow() - timedelta(hours=25):
                raise ValueError("Não é possível remarcar aula para mais de 24h no passado.")
            return v_utc.replace(second=0, microsecond=0)
        return v


class LessonComplete(BaseModel):
    notes: Optional[str] = None
    status: LessonStatus = LessonStatus.COMPLETED

    @field_validator("status")
    @classmethod
    def validate_completion_status(cls, v: LessonStatus) -> LessonStatus:
        if v not in (LessonStatus.COMPLETED, LessonStatus.NO_SHOW):
            raise ValueError("Status de conclusão deve ser 'completed' ou 'no_show'.")
        return v


class LessonRead(BaseModel):
    id: int
    tenant_id: int
    student_id: int
    teacher_id: int
    lesson_type: LessonType
    status: LessonStatus
    scheduled_at: datetime
    duration_minutes: int
    online_link: Optional[str]
    notes: Optional[str]
    recurrence_group_id: Optional[int]
    group_id: Optional[int]
    cancelled_at: Optional[datetime]
    cancelled_by: Optional[int]
    cancellation_reason: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("scheduled_at", "cancelled_at", "created_at", "updated_at")
    def serialize_dt(self, v: Optional[datetime]) -> Optional[str]:
        return _fmt_utc(v)


class LessonList(BaseModel):
    id: int
    student_id: int
    teacher_id: int
    lesson_type: LessonType
    status: LessonStatus
    scheduled_at: datetime
    duration_minutes: int
    online_link: Optional[str]
    recurrence_group_id: Optional[int]
    group_id: Optional[int]

    model_config = {"from_attributes": True}

    @field_serializer("scheduled_at")
    def serialize_dt(self, v: datetime) -> str:
        return _fmt_utc(v)


class LessonScope(str, Enum):
    """Escopo de ações destrutivas (cancel / delete) sobre aulas.

    occurrence       — só esta aula (default, menos destrutivo)
    occurrence_group — toda a turma nesta data (mesmo group_id)
    student_forward  — só este aluno, daqui pra frente na série
    group_forward    — toda a turma, daqui pra frente
    series           — série inteira deste aluno (hard delete ou cancel all)
    """
    OCCURRENCE       = "occurrence"
    OCCURRENCE_GROUP = "occurrence_group"
    STUDENT_FORWARD  = "student_forward"
    GROUP_FORWARD    = "group_forward"
    SERIES           = "series"


class LessonCancelRequest(BaseModel):
    reason: Optional[str] = None
    cancel_series: bool = False   # Legado: True = student_forward. Usar scope preferido.
    scope: LessonScope = LessonScope.OCCURRENCE


class LessonGroupMember(BaseModel):
    """Membro de uma aula em grupo — dados mínimos pra UI do detalhe.

    Endpoint GET /lessons/{id}/group devolve uma lista destes representando
    todos os alunos no mesmo slot. Usado pelo modal de detalhe quando a
    aula tem group_id preenchido. Não inclui aulas canceladas.
    """
    lesson_id: int
    student_id: int
    student_name: str
    status: LessonStatus

    model_config = {"from_attributes": True}


class GroupAddStudentBody(BaseModel):
    """Body do POST /lessons/{id}/group/add-student.

    Endpoint atômico que (a) seta group_id na aula original se ainda for
    individual, e (b) cria nova Lesson no mesmo slot/professor com o
    mesmo group_id. Faz tudo numa única transação — evita estado
    intermediário quando o frontend fazia PATCH + POST sequencial.
    """
    student_id: int


class SeriesAddStudentBody(BaseModel):
    """Body do POST /lessons/{id}/series/add-student.

    Adiciona um aluno em TODAS as aulas futuras da série (recurrence_group_id).
    Útil quando a turma já está criada e um novo aluno entra no meio do
    semestre. Cada aula futura ganha uma nova Lesson com o aluno novo
    compartilhando o group_id daquele slot.

    Aulas que já têm o aluno (duplicata) ou que conflitam (slot ocupado
    com outra aula fora do grupo) são puladas.
    """
    student_id: int


class SeriesAddStudentResponse(BaseModel):
    """Resposta do POST /lessons/{id}/series/add-student."""
    added_count: int
    skipped_duplicate_count: int    # aluno já estava no slot
    skipped_conflict_count: int     # slot tem conflito externo (não do grupo)
    series_total: int                # total de slots da série


class GroupLessonCreate(BaseModel):
    """Body do POST /lessons/group — criar N aulas no mesmo slot atomicamente.

    Usado pelo modal "Agendar aula" quando o professor marca 2+ alunos
    desde o início (dupla/turma). Backend cria N lessons compartilhando
    group_id, em uma única transação. Se qualquer uma falhar, rollback.

    Diferente de /lessons/{id}/group/add-student que opera em aula já
    existente; aqui é "criar grupo do zero".

    Aceita 2-12 alunos (turmas grandes seriam outro modelo).
    """
    student_ids: list[int] = Field(..., min_length=2, max_length=12)
    teacher_id: int
    lesson_type: LessonType = LessonType.ONLINE
    scheduled_at: datetime
    duration_minutes: int = 60
    online_link: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("student_ids")
    @classmethod
    def validate_no_duplicates(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("Lista contém aluno duplicado.")
        return v

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, v: datetime) -> datetime:
        v_utc = _to_utc_naive(v)
        if v_utc < datetime.utcnow() - timedelta(hours=25):
            raise ValueError("Não é possível agendar aulas com mais de 24h no passado.")
        return v_utc.replace(second=0, microsecond=0)


class GroupRecurringCreate(BaseModel):
    """Body do POST /lessons/group/recurring — série recorrente em grupo.

    Combina RecurringLessonCreate (regras de recorrência) com a ideia de
    grupo: pro mesmo slot semanal, N alunos compartilham a aula. Backend
    gera (semanas × alunos) lessons, todas com mesmo recurrence_group_id E
    cada slot semanal com mesmo group_id entre os alunos daquela semana.

    Caso de uso: dupla toda terça 19h por 12 semanas — gera 24 lessons
    (2 alunos × 12 semanas), 12 group_ids distintos (um por semana), todas
    compartilhando 1 recurrence_group_id.

    Conflitos: aulas do mesmo group_id não conflitam entre si por design.
    Pula slots que conflitam com aulas FORA do grupo.
    """
    student_ids: list[int] = Field(..., min_length=2, max_length=12)
    teacher_id: int
    lesson_type: LessonType = LessonType.ONLINE
    duration_minutes: int = 60
    online_link: Optional[str] = None

    # Formato agenda fixa (mesmo de RecurringLessonCreate)
    weekdays: list[Weekday]
    start_date: date
    end_date: Optional[date] = None
    # Horário único pra todos os dias (caso comum: dupla terça e quinta 19h).
    start_time: Optional[time] = None
    # Horário por dia (alternativa a start_time): ex: dupla sex 19h e sáb 8h.
    # Quando preenchido, ignora start_time. Mesma semântica do
    # RecurringLessonCreate.weekday_times.
    weekday_times: Optional[list[WeekdayTime]] = None
    max_occurrences: Optional[int] = None

    @field_validator("student_ids")
    @classmethod
    def validate_no_duplicates(cls, v: list[int]) -> list[int]:
        if len(set(v)) != len(v):
            raise ValueError("Lista contém aluno duplicado.")
        return v

    @model_validator(mode="after")
    def validate_time_specification(self):
        has_start_time = self.start_time is not None
        has_weekday_times = self.weekday_times is not None and len(self.weekday_times) > 0
        if not has_start_time and not has_weekday_times:
            raise ValueError(
                "Informe start_time (único pra todos os dias) ou weekday_times "
                "(horário por dia)."
            )
        if has_start_time and has_weekday_times:
            raise ValueError("Informe apenas start_time OU weekday_times, não os dois.")
        return self

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("max_occurrences")
    @classmethod
    def validate_max_occurrences(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and not 1 <= v <= 120:
            raise ValueError("max_occurrences deve ser entre 1 e 120.")
        return v


class LessonRescheduleRequest(BaseModel):
    """Marca aula como RESCHEDULED e cria nova aula no novo horário."""
    new_scheduled_at: datetime
    duration_minutes: Optional[int] = None
    reason: Optional[str] = None

    @field_validator("new_scheduled_at")
    @classmethod
    def validate_new_at(cls, v: datetime) -> datetime:
        v_utc = _to_utc_naive(v)
        if v_utc < datetime.utcnow() - timedelta(hours=25):
            raise ValueError("Novo horário não pode ter mais de 24h no passado.")
        return v_utc.replace(second=0, microsecond=0)

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v


class RescheduleResponse(BaseModel):
    original: "LessonRead"
    new_lesson: "LessonRead"


class LessonRestoreBody(BaseModel):
    """Body do POST /lessons/{id}/restore-rescheduled.

    Restaura aula CANCELLED como SCHEDULED no novo horário. Preserva
    Lesson.id e vínculos (student, group_id, recurrence_group_id).
    Notificações futuras continuam apontando pra essa lesson.
    """
    scheduled_at: datetime
    duration_minutes: int = 60

    @field_validator("duration_minutes")
    @classmethod
    def validate_duration(cls, v: int) -> int:
        if v not in ALLOWED_DURATIONS:
            raise ValueError(f"Duração deve ser uma de: {sorted(ALLOWED_DURATIONS)} minutos.")
        return v

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, v: datetime) -> datetime:
        v_utc = _to_utc_naive(v)
        if v_utc < datetime.utcnow() - timedelta(hours=25):
            raise ValueError("Não é possível restaurar aula com mais de 24h no passado.")
        return v_utc.replace(second=0, microsecond=0)


# ---------------------------------------------------------------------------
# Visão de calendário semanal
# ---------------------------------------------------------------------------

class WeeklySchedule(BaseModel):
    week_start: date           # Segunda-feira da semana
    week_end: date             # Domingo da semana
    lessons: list[LessonList]
    blocks: list["TimeBlockRead"]


# ---------------------------------------------------------------------------
# Disponibilidade
# ---------------------------------------------------------------------------

class AvailabilitySlotCreate(BaseModel):
    teacher_id: int
    weekday: Weekday
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_time_range(self) -> "AvailabilitySlotCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time deve ser posterior a start_time.")
        delta = (
            datetime.combine(date.today(), self.end_time)
            - datetime.combine(date.today(), self.start_time)
        )
        if delta.total_seconds() < 1800:
            raise ValueError("O slot deve ter no mínimo 30 minutos.")
        return self


class AvailabilitySlotRead(BaseModel):
    id: int
    tenant_id: int
    teacher_id: int
    weekday: int
    start_time: time
    end_time: time
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AvailabilityCheck(BaseModel):
    """Resposta da verificação de disponibilidade num horário."""
    available: bool
    conflict_type: Optional[str] = None   # "lesson" | "block" | "outside_availability"
    conflict_detail: Optional[str] = None


# ---------------------------------------------------------------------------
# Bloqueios de horário
# ---------------------------------------------------------------------------

class TimeBlockCreate(BaseModel):
    teacher_id: int
    starts_at: datetime
    ends_at: datetime
    reason: Optional[str] = None

    @field_validator("starts_at", "ends_at", mode="before")
    @classmethod
    def normalize_tz(cls, v: datetime) -> datetime:
        if isinstance(v, datetime):
            return _to_utc_naive(v)
        return v

    @model_validator(mode="after")
    def validate_range(self) -> "TimeBlockCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at deve ser posterior a starts_at.")
        duration = self.ends_at - self.starts_at
        if duration.total_seconds() < 1800:
            raise ValueError("O bloqueio deve ter no mínimo 30 minutos.")
        return self


class TimeBlockRead(BaseModel):
    id: int
    tenant_id: int
    teacher_id: int
    starts_at: datetime
    ends_at: datetime
    reason: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}

    @field_serializer("starts_at", "ends_at", "created_at")
    def serialize_dt(self, v: datetime) -> str:
        return _fmt_utc(v)


class TimeBlockCreateResponse(TimeBlockRead):
    """Resposta de criação de bloqueio — inclui contagem de aulas afetadas."""
    affected_lessons_count: int = 0


# ---------------------------------------------------------------------------
# Capacidade produtiva
# ---------------------------------------------------------------------------

class TeacherCapacity(BaseModel):
    teacher_id: int
    teacher_name: str
    capacity_total: int
    occupied: int
    blocked: int
    available: int
    occupation_rate: Optional[float]  # None se capacity_total - blocked == 0


class CapacityTotals(BaseModel):
    capacity_total: int
    occupied: int
    blocked: int
    available: int
    occupation_rate: Optional[float]
    # Receita potencial: quanto pode ser ganho preenchendo os slots livres com
    # base no ticket médio dos alunos ativos.
    revenue_potential: float = 0.0
    ticket_average_monthly: float = 0.0   # mensalidade média dos alunos ativos
    revenue_per_hour: float = 0.0         # ticket / (4 × weekly_frequency média)


class ScheduleCapacityResponse(BaseModel):
    from_date: date
    to_date: date
    slot_minutes: int
    teachers: list[TeacherCapacity]
    totals: CapacityTotals


# Necessário para as forward references
WeeklySchedule.model_rebuild()
TimeBlockCreateResponse.model_rebuild()
BulkLessonCreateResponse.model_rebuild()
RecurringLessonCreateResponse.model_rebuild()
RescheduleResponse.model_rebuild()
