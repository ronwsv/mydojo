from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.models.support import TicketCategory, TicketStatus


class TicketStatusUpdate(BaseModel):
    status: TicketStatus
    reply: Optional[str] = Field(default=None, max_length=2000)


class SupportTicketCreate(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=5000)
    category: TicketCategory = TicketCategory.OTHER
    # URLs de imagens já enviadas via /support/tickets/upload-image. Máx 3 imagens
    # por ticket — limite UI; backend valida.
    image_urls: list[str] = Field(default_factory=list, max_length=3)


class SupportTicketRead(BaseModel):
    id: int
    tenant_id: Optional[int]
    tenant_name: Optional[str] = None
    created_by: int
    created_by_name: Optional[str] = None
    created_by_email: Optional[str] = None
    category: TicketCategory
    subject: str
    message: str
    status: TicketStatus
    image_urls: list[str] = Field(default_factory=list)
    created_at: datetime
    resolved_at: Optional[datetime] = None

    class Config:
        from_attributes = True
