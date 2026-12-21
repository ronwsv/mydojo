from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_validator


class ContractModalityCreate(BaseModel):
    label: str
    is_active: bool = True
    sort_order: int = 0

    @field_validator("label")
    @classmethod
    def label_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("label não pode ser vazio.")
        return v


class ContractModalityUpdate(BaseModel):
    label: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None

    @field_validator("label")
    @classmethod
    def label_not_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("label não pode ser vazio.")
        return v


class ContractModalityRead(BaseModel):
    id: int
    tenant_id: int
    label: str
    is_active: bool
    sort_order: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
