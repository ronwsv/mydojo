from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator

from app.models.student import Modality


# ---------------------------------------------------------------------------
# Escada de graduação (ranks)
# ---------------------------------------------------------------------------

class RankCreate(BaseModel):
    modality: Modality
    name: str
    order: int
    max_degrees: int = 0
    min_classes: Optional[int] = None
    min_months: Optional[int] = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name não pode ser vazio.")
        return v

    @field_validator("order", "max_degrees")
    @classmethod
    def non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("deve ser >= 0.")
        return v

    @field_validator("min_classes", "min_months")
    @classmethod
    def non_negative_opt(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("deve ser >= 0.")
        return v


class RankUpdate(BaseModel):
    name: Optional[str] = None
    order: Optional[int] = None
    max_degrees: Optional[int] = None
    min_classes: Optional[int] = None
    min_months: Optional[int] = None
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("name não pode ser vazio.")
        return v


class RankRead(BaseModel):
    id: int
    tenant_id: int
    modality: str
    name: str
    order: int
    max_degrees: int
    min_classes: Optional[int]
    min_months: Optional[int]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Histórico e promoção
# ---------------------------------------------------------------------------

class GraduationRead(BaseModel):
    id: int
    student_id: int
    modality: str
    rank_name: str
    rank_order: int
    degree: int
    graduated_on: date
    approved_by: int
    notes: Optional[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class CurrentRank(BaseModel):
    rank_name: str
    rank_order: int
    degree: int
    graduated_on: date


class GraduationHistory(BaseModel):
    student_id: int
    modality: str
    current: Optional[CurrentRank] = None
    history: List[GraduationRead] = []


class PromoteRequest(BaseModel):
    modality: Modality
    rank_id: int                                    # rank de destino (da escada configurada)
    degree: int = 0
    graduated_on: Optional[date] = None             # default: hoje (no endpoint)
    notes: Optional[str] = None

    @field_validator("degree")
    @classmethod
    def non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("degree deve ser >= 0.")
        return v


class Eligibility(BaseModel):
    """Progresso QUANTITATIVO rumo ao próximo rank. Não decide a promoção."""
    student_id: int
    student_name: Optional[str] = None
    modality: str
    current: Optional[CurrentRank] = None
    next_rank_name: Optional[str] = None
    classes_counted: int = 0                        # presenças desde a última graduação
    min_classes: Optional[int] = None
    classes_remaining: Optional[int] = None
    months_in_current: Optional[int] = None
    min_months: Optional[int] = None
    quantitative_met: bool = False                  # requisitos quantitativos batidos
    note: str = "Requisito quantitativo não promove automaticamente — a aprovação do mestre é final."
