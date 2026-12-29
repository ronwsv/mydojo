from datetime import date, datetime, time
from typing import List, Optional

from pydantic import BaseModel, field_validator

from app.models.student import Modality


def _weekday_ok(v: Optional[int]) -> Optional[int]:
    if v is not None and not (0 <= v <= 6):
        raise ValueError("weekday deve estar entre 0 (segunda) e 6 (domingo).")
    return v


class GroupClassCreate(BaseModel):
    name: str
    modality: Modality
    teacher_id: Optional[int] = None
    weekday: Optional[int] = None
    start_time: Optional[time] = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name não pode ser vazio.")
        return v

    @field_validator("weekday")
    @classmethod
    def weekday_range(cls, v: Optional[int]) -> Optional[int]:
        return _weekday_ok(v)


class GroupClassUpdate(BaseModel):
    name: Optional[str] = None
    modality: Optional[Modality] = None
    teacher_id: Optional[int] = None
    weekday: Optional[int] = None
    start_time: Optional[time] = None
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("name não pode ser vazio.")
        return v

    @field_validator("weekday")
    @classmethod
    def weekday_range(cls, v: Optional[int]) -> Optional[int]:
        return _weekday_ok(v)


class GroupClassRead(BaseModel):
    id: int
    tenant_id: int
    name: str
    modality: str
    teacher_id: Optional[int]
    weekday: Optional[int]
    start_time: Optional[time]
    is_active: bool
    student_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class RosterMember(BaseModel):
    student_id: int
    full_name: str
    belt: Optional[str] = None
    status: Optional[str] = None


class GroupClassDetail(GroupClassRead):
    roster: List[RosterMember] = []


class EnrollStudents(BaseModel):
    student_ids: List[int]

    @field_validator("student_ids")
    @classmethod
    def not_empty(cls, v: List[int]) -> List[int]:
        if not v:
            raise ValueError("Informe ao menos um aluno.")
        return list(dict.fromkeys(v))  # dedup preservando ordem


class AttendanceMark(BaseModel):
    student_id: int
    present: bool = True


class AttendanceBulk(BaseModel):
    class_date: date
    records: List[AttendanceMark]

    @field_validator("records")
    @classmethod
    def not_empty(cls, v: List[AttendanceMark]) -> List[AttendanceMark]:
        if not v:
            raise ValueError("Informe ao menos um registro de presença.")
        return v


class AttendanceRead(BaseModel):
    student_id: int
    present: bool

    model_config = {"from_attributes": True}


class ChamadaRead(BaseModel):
    class_id: int
    class_date: date
    records: List[AttendanceRead]
