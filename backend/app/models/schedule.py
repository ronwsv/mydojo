from datetime import date, datetime, time
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


class LessonType(str, Enum):
    PRESENTIAL = "presential"       # Presencial
    ONLINE = "online"               # Online (Meet/Zoom)
    CONVERSATION = "conversation"   # Conversation class
    TRIAL = "trial"                 # Aula experimental (captação)


class LessonStatus(str, Enum):
    SCHEDULED   = "scheduled"    # Agendada (futura)
    COMPLETED   = "completed"    # Realizada
    CANCELLED   = "cancelled"    # Cancelada
    NO_SHOW     = "no_show"      # Aluno não compareceu
    RESCHEDULED = "rescheduled"  # Falta com remarcação solicitada (laranja)


class Weekday(int, Enum):
    MONDAY = 0
    TUESDAY = 1
    WEDNESDAY = 2
    THURSDAY = 3
    FRIDAY = 4
    SATURDAY = 5
    SUNDAY = 6


class Lesson(SQLModel, table=True):
    """
    Aula agendada entre um professor e um aluno.
    Aulas recorrentes compartilham o mesmo recurrence_group_id.
    Cancelamento é soft: status = CANCELLED.
    """

    __tablename__ = "lessons"

    id: Optional[int] = Field(default=None, primary_key=True)

    # Multi-tenant + vínculos
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    teacher_id: int = Field(foreign_key="users.id", index=True)

    # Dados da aula
    lesson_type: LessonType = Field(default=LessonType.ONLINE)
    status: LessonStatus = Field(default=LessonStatus.SCHEDULED, index=True)

    # Horário
    scheduled_at: datetime = Field(index=True)   # Data + hora de início
    duration_minutes: int = Field(default=60)    # 30, 45 ou 60

    # Online
    online_link: Optional[str] = None           # Google Meet / Zoom URL

    # Conteúdo / notas do professor (preenchido ao completar)
    notes: Optional[str] = None

    # Recorrência: aulas da mesma série compartilham este ID
    recurrence_group_id: Optional[int] = Field(default=None, index=True)

    # Aulas em grupo / dupla: N lessons no MESMO slot compartilham este ID.
    # Mantém modelo 1:1 (uma fatura, uma notificação, um histórico por aluno)
    # mas permite o professor agendar várias no mesmo horário sem conflito.
    # check_conflicts() ignora colisões entre aulas do mesmo group_id.
    # Null = aula individual (default).
    group_id: Optional[int] = Field(default=None, index=True)

    # Cancelamento
    cancelled_at: Optional[datetime] = None
    cancelled_by: Optional[int] = Field(default=None, foreign_key="users.id")
    cancellation_reason: Optional[str] = None

    # Controle
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class AvailabilitySlot(SQLModel, table=True):
    """
    Janela de disponibilidade semanal recorrente do professor.
    Ex: toda terça das 14h às 20h.
    Usado para detectar conflitos e exibir horários livres no site vitrine.
    """

    __tablename__ = "availability_slots"
    __table_args__ = (
        # Impede dois slots do mesmo professor no mesmo dia/hora
        UniqueConstraint("teacher_id", "weekday", "start_time", name="uq_availability_teacher_day_time"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    teacher_id: int = Field(foreign_key="users.id", index=True)

    weekday: int           # 0=Segunda … 6=Domingo (Weekday enum)
    start_time: time       # Ex: 14:00
    end_time: time         # Ex: 20:00

    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class TimeBlock(SQLModel, table=True):
    """
    Bloqueio de horário do professor (férias, compromisso, etc.).
    Impede agendamentos no intervalo definido.
    """

    __tablename__ = "time_blocks"

    id: Optional[int] = Field(default=None, primary_key=True)

    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    teacher_id: int = Field(foreign_key="users.id", index=True)

    starts_at: datetime
    ends_at: datetime
    reason: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
