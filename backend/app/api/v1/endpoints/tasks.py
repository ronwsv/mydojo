"""
Módulo 12 — Endpoints de Administração de Tarefas

Permite que o SUPER-ADMIN da plataforma acione manualmente as tarefas agendadas e
acompanhe o resultado. Útil para:
  - Gerar mensalidades fora do ciclo automático (ex: cron falhou na madrugada)
  - Forçar verificação de inadimplência após processar pagamentos manualmente
  - Enviar lembretes imediatamente sem esperar o próximo ciclo
  - Diagnosticar em novo ambiente / debug

Regras de acesso: SUPER-ADMIN only. As tarefas são disparadas com `tenant_id=None`
(roda para todos os tenants ativos — comportamento padrão das tasks Celery).
"""

import logging

from celery.result import AsyncResult
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from app.api.deps import CurrentSuperadmin

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Schemas de resposta
# ---------------------------------------------------------------------------

class TaskQueued(BaseModel):
    task_id: str
    status: str = "queued"
    message: str


class TaskStatus(BaseModel):
    task_id: str
    state: str            # PENDING | STARTED | SUCCESS | FAILURE | RETRY
    result: dict | None   # Resultado da tarefa (quando SUCCESS)
    error: str | None     # Descrição do erro (quando FAILURE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _queue_task(task_fn, **kwargs) -> TaskQueued:
    """Enfileira a tarefa Celery. tenant_id=None roda para todos os tenants."""
    try:
        result = task_fn.delay(tenant_id=None, **kwargs)
        return TaskQueued(
            task_id=result.id,
            message=f"Tarefa '{task_fn.name}' enfileirada para todos os tenants.",
        )
    except Exception as exc:
        logger.error("Erro ao enfileirar tarefa %s: %s", task_fn.name, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Não foi possível enfileirar a tarefa. Verifique se o Celery worker está ativo. Erro: {exc}",
        )


# ---------------------------------------------------------------------------
# Endpoints de disparo manual
# ---------------------------------------------------------------------------

@router.post("/generate-invoices", response_model=TaskQueued, status_code=status.HTTP_202_ACCEPTED)
def trigger_generate_invoices(current_user: CurrentSuperadmin):
    """Aciona manualmente a geração de mensalidades para todos os tenants ativos."""
    from app.worker.tasks import generate_monthly_invoices
    return _queue_task(generate_monthly_invoices)


@router.post("/mark-overdue", response_model=TaskQueued, status_code=status.HTTP_202_ACCEPTED)
def trigger_mark_overdue(current_user: CurrentSuperadmin):
    """Aciona manualmente a marcação de faturas vencidas como OVERDUE."""
    from app.worker.tasks import mark_overdue_invoices
    return _queue_task(mark_overdue_invoices)


@router.post("/lesson-reminders", response_model=TaskQueued, status_code=status.HTTP_202_ACCEPTED)
def trigger_lesson_reminders(
    current_user: CurrentSuperadmin,
    hours_ahead: int = Query(default=24, ge=1, le=72),
):
    """Aciona manualmente o envio de lembretes de aula (próximas `hours_ahead` horas)."""
    from app.worker.tasks import send_lesson_reminders_batch
    return _queue_task(send_lesson_reminders_batch, hours_ahead=hours_ahead)


@router.post("/payment-reminders", response_model=TaskQueued, status_code=status.HTTP_202_ACCEPTED)
def trigger_payment_reminders(
    current_user: CurrentSuperadmin,
    min_days_overdue: int = Query(default=3, ge=1, le=30),
):
    """Aciona manualmente o envio de lembretes de pagamento (OVERDUE há >= `min_days_overdue` dias)."""
    from app.worker.tasks import send_payment_reminders
    return _queue_task(send_payment_reminders, min_days_overdue=min_days_overdue)


# ---------------------------------------------------------------------------
# Consulta de status
# ---------------------------------------------------------------------------

@router.get("/{task_id}", response_model=TaskStatus)
def get_task_status(task_id: str, current_user: CurrentSuperadmin):
    """
    Consulta o estado de uma tarefa Celery pelo ID retornado no disparo.

    Estados possíveis:
      PENDING  — na fila, ainda não iniciada
      STARTED  — em execução
      SUCCESS  — concluída com sucesso (result contém o resumo)
      FAILURE  — falhou (error contém a mensagem)
      RETRY    — aguardando retry
    """
    try:
        async_result = AsyncResult(task_id)
        state = async_result.state

        result = None
        error = None

        if state == "SUCCESS":
            result = async_result.result if isinstance(async_result.result, dict) else {}
        elif state == "FAILURE":
            error = str(async_result.result)

        return TaskStatus(task_id=task_id, state=state, result=result, error=error)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Não foi possível consultar o status da tarefa. Erro: {exc}",
        )
