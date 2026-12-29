from datetime import date, datetime, time
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


class GroupClass(SQLModel, table=True):
    """
    Turma coletiva de artes marciais: N alunos, uma modalidade, um horário recorrente.
    Distinta de Lesson (aula 1:1 particular, acoplada a cobrança/notificação) — turma
    é o núcleo da frequência esportiva e, futuramente, do contador de aulas da graduação.
    modality guarda o .value de Modality como texto (validado no schema), seguindo o
    precedente de Certificate.belt — evita depender do tipo enum do Postgres no SQL cru.
    """

    __tablename__ = "group_classes"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)

    name: str
    modality: str                                   # valor de Modality (ex.: "jiu_jitsu")
    teacher_id: Optional[int] = Field(default=None, foreign_key="users.id", index=True)

    # Horário recorrente opcional. Null = turma sem dia/hora fixos (avulsa/flexível).
    weekday: Optional[int] = None                   # 0=Segunda … 6=Domingo (Weekday)
    start_time: Optional[time] = None

    is_active: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ClassEnrollment(SQLModel, table=True):
    """Matrícula de um aluno numa turma (roster). M2M aluno↔turma, uma linha por par."""

    __tablename__ = "class_enrollments"
    __table_args__ = (
        UniqueConstraint("class_id", "student_id", name="uq_enrollment_class_student"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    class_id: int = Field(foreign_key="group_classes.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Attendance(SQLModel, table=True):
    """
    Presença de um aluno numa turma numa data (uma linha da chamada).
    Unique (class_id, student_id, class_date): refazer a chamada do mesmo dia atualiza
    `present` em vez de duplicar. Fonte de verdade da frequência e do futuro requisito
    quantitativo de graduação (contagem de present=true por aluno).
    """

    __tablename__ = "attendances"
    __table_args__ = (
        UniqueConstraint("class_id", "student_id", "class_date", name="uq_attendance_class_student_date"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    class_id: int = Field(foreign_key="group_classes.id", index=True)
    student_id: int = Field(foreign_key="students.id", index=True)

    class_date: date = Field(index=True)
    present: bool = Field(default=True)
    recorded_by: int = Field(foreign_key="users.id")

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
