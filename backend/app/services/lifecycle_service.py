"""Encerramento de vínculo de aluno (cascata: faturas → contratos → arquivar aluno).

Orquestra três operações que historicamente eram feitas em 3 telas separadas:
  - cancelar todas as faturas PENDING/OVERDUE do aluno (com retry no Asaas)
  - cancelar todos os contratos ainda vigentes (DRAFT/SENT/SIGNED/ACTIVE)
  - arquivar o aluno (is_active=False, status=INACTIVE)

A operação é idempotente: chamar duas vezes não duplica nada — itens já
em estado-alvo são pulados (count=0 nos respectivos campos do resultado).

Falhas no Asaas não abortam: as faturas afetadas vão para PENDING_CANCEL e
ficam aguardando retry pela task Celery `retry_pending_cancel_invoices`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from sqlalchemy import update as sa_update
from sqlmodel import Session, select

from app.models.contract import Contract, ContractStatus
from app.models.financial import Invoice, InvoiceStatus
from app.models.lifecycle import TerminationReason
from app.models.schedule import Lesson, LessonStatus
from app.models.student import Student, StudentStatus
from app.models.tenant import Tenant
from app.services.payment_gateway import AsaasError, AsaasNotConfiguredError, asaas_for

_log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result DTO (retornado pelo endpoint /terminate e pelo /retry)
# ---------------------------------------------------------------------------

@dataclass
class TerminationResult:
    invoices_cancelled: int = 0           # Confirmadas (CANCELLED)
    invoices_pending_asaas: int = 0       # Locais cancelaram, Asaas ainda não confirmou (PENDING_CANCEL)
    contracts_cancelled: int = 0
    lessons_cancelled: int = 0
    student_archived: bool = False
    asaas_errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "invoices_cancelled": self.invoices_cancelled,
            "invoices_pending_asaas": self.invoices_pending_asaas,
            "contracts_cancelled": self.contracts_cancelled,
            "lessons_cancelled": self.lessons_cancelled,
            "student_archived": self.student_archived,
            "asaas_errors": self.asaas_errors,
        }


# ---------------------------------------------------------------------------
# Helpers (compartilhados com endpoints individuais de cancel)
# ---------------------------------------------------------------------------

_SENTINEL = object()


async def cancel_invoice_with_asaas(
    invoice: Invoice,
    tenant: Tenant,
    *,
    reason_category=_SENTINEL,
    reason_text=_SENTINEL,
    session: Session,
) -> tuple[bool, Optional[str]]:
    """Cancela uma fatura local + tenta no Asaas.

    Retorna `(asaas_confirmed, error_message)`:
      - `asaas_confirmed=True`: status final = CANCELLED.
      - `asaas_confirmed=False`: status final = PENDING_CANCEL (retry depois).

    `reason_category`/`reason_text` omitidos preservam os valores anteriores
    da fatura (útil em retries). Passar `None` explicitamente limpa o campo.

    Já deve ter sido validado pelo caller que `invoice.status` é cancelável
    (PENDING / OVERDUE / PENDING_CANCEL para retry).
    """
    now = datetime.utcnow()
    if invoice.cancelled_at is None:
        invoice.cancelled_at = now
    if reason_category is not _SENTINEL:
        invoice.cancel_reason_category = reason_category.value if reason_category else None
    if reason_text is not _SENTINEL:
        invoice.cancel_reason = reason_text.strip() if reason_text else None
    invoice.updated_at = now

    # Sem Asaas: cancelamento puramente local. Status final é CANCELLED.
    if not invoice.asaas_payment_id or not tenant.asaas_api_key_enc:
        invoice.status = InvoiceStatus.CANCELLED
        session.add(invoice)
        return (True, None)

    # Increment atômico do contador via UPDATE — evita race entre o endpoint manual
    # e a task Celery de retry executando simultaneamente sobre a mesma invoice.
    session.execute(
        sa_update(Invoice)
        .where(Invoice.id == invoice.id)
        .values(asaas_cancel_attempts=Invoice.asaas_cancel_attempts + 1)
    )
    session.refresh(invoice)
    try:
        await asaas_for(tenant).cancel_payment(invoice.asaas_payment_id)
    except AsaasNotConfiguredError as exc:
        # Tenant perdeu conexão Asaas no meio do caminho — trata como local.
        invoice.status = InvoiceStatus.CANCELLED
        invoice.asaas_last_error = f"asaas não configurado: {exc}"
        session.add(invoice)
        return (True, None)
    except AsaasError as exc:
        invoice.status = InvoiceStatus.PENDING_CANCEL
        invoice.asaas_last_error = str(exc)[:500]
        session.add(invoice)
        _log.warning(
            "Falha ao cancelar invoice=%d no Asaas (tentativa %d): %s",
            invoice.id, invoice.asaas_cancel_attempts, exc,
        )
        return (False, invoice.asaas_last_error)
    except Exception as exc:  # rede, timeout etc.
        invoice.status = InvoiceStatus.PENDING_CANCEL
        invoice.asaas_last_error = f"{type(exc).__name__}: {exc}"[:500]
        session.add(invoice)
        _log.warning("Erro inesperado cancelando invoice=%d no Asaas: %s", invoice.id, exc)
        return (False, invoice.asaas_last_error)

    # Sucesso
    invoice.status = InvoiceStatus.CANCELLED
    invoice.asaas_last_error = None
    session.add(invoice)
    return (True, None)


def cancel_contract_soft(
    contract: Contract,
    *,
    reason_category: Optional[TerminationReason] = None,
    reason_text: Optional[str] = None,
    session: Session,
) -> None:
    """Marca contrato como CANCELLED (soft). Arquiva template DocuSeal se aplicável.

    Permite cancelar em qualquer status ativo (DRAFT, SENT, SIGNED, ACTIVE).
    Não é hard-delete: hist. preservado para auditoria/relatórios.
    """
    if contract.status == ContractStatus.CANCELLED:
        return

    # Se há submissão DocuSeal pendente (template clonado), arquiva.
    # Falhas são logadas internamente em archive_cloned_template_for_contract — não abortam.
    if contract.docuseal_doc_id or contract.docuseal_template_id:
        try:
            from app.services.docuseal import archive_cloned_template_for_contract
            archive_cloned_template_for_contract(
                docuseal_doc_id=contract.docuseal_doc_id or "",
                template_id=contract.docuseal_template_id,
            )
        except Exception as exc:
            _log.warning(
                "Falha ao arquivar template DocuSeal ao cancelar contract=%s: %s",
                contract.id, exc,
            )

    now = datetime.utcnow()
    contract.status = ContractStatus.CANCELLED
    contract.is_active = False
    contract.cancelled_at = now
    contract.cancel_reason_category = reason_category.value if reason_category else None
    contract.cancel_reason = reason_text.strip() if reason_text else None
    contract.updated_at = now
    session.add(contract)


# ---------------------------------------------------------------------------
# Orquestração principal
# ---------------------------------------------------------------------------

async def terminate_student(
    student_id: int,
    tenant_id: int,
    *,
    reason_category: TerminationReason,
    reason_text: Optional[str] = None,
    cancel_invoices: bool = True,
    cancel_contracts: bool = True,
    cancel_lesson_ids: Optional[list[int]] = None,
    archive_student: bool = True,
    session: Session,
) -> TerminationResult:
    """Cascata completa de encerramento de vínculo. Idempotente."""
    student = session.get(Student, student_id)
    if not student or student.tenant_id != tenant_id:
        raise ValueError("Aluno não encontrado.")

    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise ValueError("Tenant não encontrado.")

    result = TerminationResult()

    # ----- 1) Faturas PENDING / OVERDUE -----
    if cancel_invoices:
        invoices = session.exec(
            select(Invoice).where(
                Invoice.student_id == student.id,
                Invoice.tenant_id == tenant_id,
                Invoice.status.in_([InvoiceStatus.PENDING, InvoiceStatus.OVERDUE]),
            )
        ).all()
        for inv in invoices:
            asaas_ok, err = await cancel_invoice_with_asaas(
                inv, tenant,
                reason_category=reason_category,
                reason_text=reason_text,
                session=session,
            )
            if asaas_ok:
                result.invoices_cancelled += 1
            else:
                result.invoices_pending_asaas += 1
                if err:
                    result.asaas_errors.append(f"fatura #{inv.id}: {err}")

    # ----- 2) Contratos ativos (qualquer status que não seja CANCELLED/EXPIRED) -----
    if cancel_contracts:
        active_statuses = [
            ContractStatus.DRAFT,
            ContractStatus.SENT,
            ContractStatus.SIGNED,
            ContractStatus.ACTIVE,
        ]
        contracts = session.exec(
            select(Contract).where(
                Contract.student_id == student.id,
                Contract.tenant_id == tenant_id,
                Contract.status.in_(active_statuses),
                Contract.is_active == True,  # noqa: E712 — SQLAlchemy idiom
            )
        ).all()
        for c in contracts:
            cancel_contract_soft(
                c,
                reason_category=reason_category,
                reason_text=reason_text,
                session=session,
            )
            result.contracts_cancelled += 1

    # ----- 3) Cancelar aulas específicas (operador escolheu quais no modal) -----
    # cancel_lesson_ids=None ou [] → não cancela nada (caso aviso prévio onde
    # o aluno ainda dá X aulas antes de sair de fato). O frontend manda a lista
    # explícita; aqui só validamos que cada ID pertence ao aluno+tenant, está
    # futura e em SCHEDULED. Aulas que não passam no filtro são silenciosamente
    # ignoradas (idempotente).
    if cancel_lesson_ids:
        now = datetime.utcnow()
        reason_str = f"{reason_category.value}"
        if reason_text and reason_text.strip():
            reason_str = f"{reason_str} — {reason_text.strip()}"
        lessons = session.exec(
            select(Lesson).where(
                Lesson.id.in_(cancel_lesson_ids),
                Lesson.student_id == student.id,
                Lesson.tenant_id == tenant_id,
                Lesson.status == LessonStatus.SCHEDULED,
                Lesson.scheduled_at > now,
            )
        ).all()
        for lesson in lessons:
            lesson.status = LessonStatus.CANCELLED
            lesson.cancelled_at = now
            lesson.cancellation_reason = reason_str
            lesson.updated_at = now
            session.add(lesson)
            result.lessons_cancelled += 1

    # ----- 4) Arquivar aluno -----
    if archive_student and student.is_active:
        now = datetime.utcnow()
        student.is_active = False
        student.status = StudentStatus.INACTIVE
        student.archived_at = now
        student.archive_reason_category = reason_category.value
        student.archive_reason = reason_text.strip() if reason_text else None
        student.updated_at = now
        session.add(student)
        result.student_archived = True

    session.commit()
    return result


def reactivate_student(
    student_id: int,
    tenant_id: int,
    *,
    session: Session,
) -> Student:
    """Reverte o arquivamento de um aluno. NÃO reabre faturas/contratos cancelados."""
    student = session.get(Student, student_id)
    if not student or student.tenant_id != tenant_id:
        raise ValueError("Aluno não encontrado.")
    if student.is_active:
        return student  # idempotente

    student.is_active = True
    # Volta pra INACTIVE (pendente de matrícula), não ACTIVE: reativar significa
    # "visível de novo", não "em curso". O wizard de matrícula é o caminho
    # natural pra colocar em ACTIVE — e o badge "Ativar →" da listagem aponta
    # exatamente pra lá. Mandar direto pra ACTIVE confundia cadastros fantasma
    # (sem contrato) com alunos que têm matrícula vigente, e escondia o atalho.
    student.status = StudentStatus.INACTIVE
    student.archived_at = None
    student.archive_reason_category = None
    student.archive_reason = None
    student.updated_at = datetime.utcnow()
    session.add(student)
    session.commit()
    session.refresh(student)
    return student


def lifecycle_summary(
    student_id: int,
    tenant_id: int,
    *,
    session: Session,
) -> dict:
    """Contadores + lista de aulas futuras para o modal prever o impacto."""
    student = session.get(Student, student_id)
    if not student or student.tenant_id != tenant_id:
        raise ValueError("Aluno não encontrado.")

    pending_invoices = session.exec(
        select(Invoice).where(
            Invoice.student_id == student.id,
            Invoice.tenant_id == tenant_id,
            Invoice.status.in_([InvoiceStatus.PENDING, InvoiceStatus.OVERDUE]),
        )
    ).all()

    active_contracts = session.exec(
        select(Contract).where(
            Contract.student_id == student.id,
            Contract.tenant_id == tenant_id,
            Contract.status.in_([
                ContractStatus.DRAFT,
                ContractStatus.SENT,
                ContractStatus.SIGNED,
                ContractStatus.ACTIVE,
            ]),
            Contract.is_active == True,  # noqa: E712
        )
    ).all()

    # Aulas futuras (estritamente > now) e ainda SCHEDULED — operador escolhe
    # no modal quais cancelar. Ordem cronológica para a UI agrupar por série.
    future_lessons = session.exec(
        select(Lesson).where(
            Lesson.student_id == student.id,
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at > datetime.utcnow(),
        ).order_by(Lesson.scheduled_at)
    ).all()

    return {
        "student_id": student.id,
        "student_name": student.full_name,
        "is_active": student.is_active,
        "pending_invoices_count": len(pending_invoices),
        "pending_invoices_total": sum(i.amount for i in pending_invoices),
        "active_contracts_count": len(active_contracts),
        "future_lessons": [
            {
                "id": l.id,
                "scheduled_at": l.scheduled_at,
                "duration_minutes": l.duration_minutes,
                "lesson_type": l.lesson_type.value,
                "recurrence_group_id": l.recurrence_group_id,
            }
            for l in future_lessons
        ],
    }


# ---------------------------------------------------------------------------
# Retry — usado pelo endpoint /retry-asaas-cancel e pela task Celery
# ---------------------------------------------------------------------------

MAX_ASAAS_CANCEL_ATTEMPTS = 5


class MaxRetriesExceeded(Exception):
    """Fatura atingiu MAX_ASAAS_CANCEL_ATTEMPTS — operador deve agir manualmente."""


async def retry_asaas_cancel(
    invoice_id: int,
    tenant_id: int,
    *,
    session: Session,
    force: bool = False,
) -> tuple[bool, Optional[str]]:
    """
    Tenta de novo cancelar uma invoice presa em PENDING_CANCEL no Asaas.

    `force=False` (padrão): respeita MAX_ASAAS_CANCEL_ATTEMPTS — depois desse
    limite, levanta MaxRetriesExceeded em vez de tentar de novo, evitando
    martelar a API do Asaas indefinidamente quando há uma falha persistente.
    """
    invoice = session.get(Invoice, invoice_id)
    if not invoice or invoice.tenant_id != tenant_id:
        raise ValueError("Fatura não encontrada.")

    if invoice.status == InvoiceStatus.CANCELLED:
        return (True, None)  # já foi (talvez via webhook)
    if invoice.status != InvoiceStatus.PENDING_CANCEL:
        raise ValueError(f"Fatura em status '{invoice.status.value}' não está aguardando retry.")

    if not force and (invoice.asaas_cancel_attempts or 0) >= MAX_ASAAS_CANCEL_ATTEMPTS:
        raise MaxRetriesExceeded(
            f"Fatura já tentou cancelar no Asaas {invoice.asaas_cancel_attempts} vezes "
            f"(limite: {MAX_ASAAS_CANCEL_ATTEMPTS}). Verifique no painel do Asaas e "
            f"cancele manualmente se necessário."
        )

    tenant = session.get(Tenant, tenant_id)
    if not tenant:
        raise ValueError("Tenant não encontrado.")

    # Helper preserva motivos quando reason_category/reason_text não são passados.
    asaas_ok, err = await cancel_invoice_with_asaas(invoice, tenant, session=session)
    session.commit()
    return (asaas_ok, err)
