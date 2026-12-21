"""Schemas Pydantic para endpoints de encerramento de vínculo."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_serializer, field_validator, model_validator

from app.models.lifecycle import TerminationReason
from app.schemas._datetime import fmt_utc_z


def _trim_or_none(v):
    """Normaliza strings: '   ' → None, 'foo  ' → 'foo'. Não-string passa direto."""
    if v is None:
        return None
    stripped = str(v).strip()
    return stripped or None


class TerminateStudentRequest(BaseModel):
    """Payload do POST /students/{id}/terminate.

    `reason_text` é obrigatório apenas se `reason_category == OUTRO`.
    Os flags `cancel_*` permitem desmarcar partes da cascata no modal
    (ex: arquivar aluno mas manter cobrança pendente vigente).

    `cancel_lesson_ids`: lista explícita das aulas a cancelar — None ou []
    significa "não cancelar aula nenhuma" (caso aviso prévio com aulas a
    cumprir). O frontend monta a lista a partir das `future_lessons` do
    summary, com tudo marcado por default.
    """

    reason_category: TerminationReason
    reason_text: Optional[str] = Field(default=None, max_length=500)
    cancel_invoices: bool = True
    cancel_contracts: bool = True
    cancel_lesson_ids: Optional[list[int]] = None
    archive_student: bool = True

    @field_validator("reason_text", mode="before")
    @classmethod
    def _trim(cls, v):
        return _trim_or_none(v)

    @model_validator(mode="after")
    def _require_text_for_outro(self):
        if self.reason_category == TerminationReason.OUTRO and not self.reason_text:
            raise ValueError("reason_text é obrigatório quando reason_category='outro'")
        return self


class TerminationResultResponse(BaseModel):
    invoices_cancelled: int
    invoices_pending_asaas: int
    contracts_cancelled: int
    lessons_cancelled: int = 0
    student_archived: bool
    asaas_errors: list[str] = []


class FutureLessonItem(BaseModel):
    """Aula futura mostrada no preview do encerramento (uma linha do modal)."""
    id: int
    scheduled_at: datetime
    duration_minutes: int
    lesson_type: str
    recurrence_group_id: Optional[int] = None

    @field_serializer("scheduled_at")
    def serialize_scheduled_at(self, v: datetime) -> str:
        return fmt_utc_z(v) or ""


class LifecycleSummaryResponse(BaseModel):
    student_id: int
    student_name: str
    is_active: bool
    pending_invoices_count: int
    pending_invoices_total: float
    active_contracts_count: int
    future_lessons: list[FutureLessonItem] = []


class CancelInvoiceRequest(BaseModel):
    """Payload opcional para POST /invoices/{id}/cancel (mantém compat com body vazio)."""

    reason_category: Optional[TerminationReason] = None
    reason_text: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason_text", mode="before")
    @classmethod
    def _trim(cls, v):
        return _trim_or_none(v)


class CancelContractRequest(BaseModel):
    """Payload do POST /contracts/{id}/cancel."""

    reason_category: TerminationReason
    reason_text: Optional[str] = Field(default=None, max_length=500)

    @field_validator("reason_text", mode="before")
    @classmethod
    def _trim(cls, v):
        return _trim_or_none(v)

    @model_validator(mode="after")
    def _require_text_for_outro(self):
        if self.reason_category == TerminationReason.OUTRO and not self.reason_text:
            raise ValueError("reason_text é obrigatório quando reason_category='outro'")
        return self
