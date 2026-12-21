from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class ContractModality(SQLModel, table=True):
    __tablename__ = "contract_modalities"

    id: Optional[int] = Field(default=None, primary_key=True)
    tenant_id: int = Field(foreign_key="tenants.id", index=True)
    label: str
    is_active: bool = Field(default=True)
    sort_order: int = Field(default=0)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
