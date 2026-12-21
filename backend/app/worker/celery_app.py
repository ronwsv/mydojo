"""
Módulo 12 — Configuração do Celery + Beat Schedule

Workers:
  celery -A app.worker.celery_app worker --loglevel=info
  celery -A app.worker.celery_app beat   --loglevel=info

Schedule:
  - generate_monthly_invoices      → 1º de cada mês às 06:00 (Brasília)
  - mark_overdue_invoices          → Diário às 03:00
  - mark_expired_contracts         → Diário às 03:30
  - send_lesson_reminders_batch    → A cada hora
  - send_payment_reminders         → Segunda-feira às 09:00
  - send_contract_renewal_alerts   → Diário às 09:30
  - cleanup_ghost_tenants          → Diário às 04:40
"""

from datetime import datetime, time
from zoneinfo import ZoneInfo

from celery import Celery
from celery.schedules import crontab, schedstate

from app.core.config import settings


class GatedCrontab(crontab):
    """
    crontab que só fica "devido" a partir de settings.SCHEDULED_TASKS_START
    (00:00 de São Paulo). Antes disso o beat não dispara nada — nem cobrança,
    nem lembrete, nem e-mail. A trava vale só pro agendamento: chamar a task
    direto (/tasks do super-admin) continua funcionando.

    Na virada, a contagem recomeça em start_at: sem isso, toda task que "não
    rodou" durante a trava ficaria atrasada e o beat dispararia todas juntas à
    00:00 (ex.: lembrete de segunda saindo num domingo de madrugada). Assim
    cada uma roda no seu próximo horário normal.

    A data é lida do settings a cada checagem (não fica no pickle do
    celerybeat-schedule), então mudar o .env + reiniciar o beat basta.
    """

    def is_due(self, last_run_at):
        start = settings.SCHEDULED_TASKS_START
        if start is not None:
            start_at = datetime.combine(start, time.min, tzinfo=ZoneInfo("America/Sao_Paulo"))
            now = self.now()
            if now < start_at:
                # Reavalia no máximo a cada hora (ou exatamente na virada).
                return schedstate(False, min((start_at - now).total_seconds(), 3600.0))
            if self.maybe_make_aware(last_run_at) < start_at:
                last_run_at = start_at
        return super().is_due(last_run_at)

celery_app = Celery(
    "bazarof",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="America/Sao_Paulo",
    enable_utc=True,
    task_track_started=True,
    result_expires=86400,           # Resultados expiram em 24h
    worker_prefetch_multiplier=1,   # Processa uma tarefa por vez (seguro para I/O-bound)
)

celery_app.conf.beat_schedule = {
    # 1º de cada mês às 06:00 — gera mensalidades de todos os tenants
    "generate-monthly-invoices": {
        "task": "app.worker.tasks.generate_monthly_invoices",
        "schedule": GatedCrontab(day_of_month=1, hour=6, minute=0),
        "args": [],
    },
    # Diário às 03:00 — marca faturas vencidas e atualiza status de inadimplentes
    "mark-overdue-invoices": {
        "task": "app.worker.tasks.mark_overdue_invoices",
        "schedule": GatedCrontab(hour=3, minute=0),
        "args": [],
    },
    # A cada hora — envia lembretes de aulas das próximas 24h
    "send-lesson-reminders-batch": {
        "task": "app.worker.tasks.send_lesson_reminders_batch",
        "schedule": GatedCrontab(minute=0),
        "args": [],
    },
    # Segunda-feira às 09:00 — lembretes de faturas vencidas
    "send-payment-reminders": {
        "task": "app.worker.tasks.send_payment_reminders",
        "schedule": GatedCrontab(day_of_week=1, hour=9, minute=0),
        "args": [],
    },
    # Diário às 02:00 — expira trials e envia emails de aviso (dias 7, 3, 1, 0)
    "expire-trials": {
        "task": "app.worker.tasks.expire_trials",
        "schedule": GatedCrontab(hour=2, minute=0),
        "args": [],
    },
    # Diário às 03:30 — marca contratos vencidos como EXPIRED
    "mark-expired-contracts": {
        "task": "app.worker.tasks.mark_expired_contracts",
        "schedule": GatedCrontab(hour=3, minute=30),
        "args": [],
    },
    # Diário às 09:30 — alerta de renovação de contrato próximo do vencimento
    "send-contract-renewal-alerts": {
        "task": "app.worker.tasks.send_contract_renewal_alerts",
        "schedule": GatedCrontab(hour=9, minute=30),
        "args": [],
    },
    # A cada 15min — retenta cancelar no Asaas faturas presas em PENDING_CANCEL
    "retry-pending-cancel-invoices": {
        "task": "app.worker.tasks.retry_pending_cancel_invoices",
        "schedule": GatedCrontab(minute="*/15"),
        "args": [],
    },
    # A cada 30min — sincroniza com o Asaas faturas PENDING que têm
    # asaas_payment_id setado. Recupera pagamentos que perderam webhook
    # (config errada, queda do gateway, restart no meio do POST).
    "sync-pending-invoices-with-asaas": {
        "task": "app.worker.tasks.sync_pending_invoices_with_asaas",
        "schedule": GatedCrontab(minute="*/30"),
        "args": [],
    },
    # Diário às 03:15 — limpa webhook_logs > 90 dias. LGPD + tamanho.
    "cleanup-webhook-logs": {
        "task": "app.worker.tasks.cleanup_webhook_logs",
        "schedule": GatedCrontab(hour=3, minute=15),
        "args": [],
    },
    # Diário às 03:20 — purga tokens já expirados da blacklist de JWT.
    # Token expirado é rejeitado pela validação de qualquer jeito; mantê-lo
    # na tabela só faz ela crescer sem limite.
    "cleanup-token-blacklist": {
        "task": "app.worker.tasks.cleanup_token_blacklist",
        "schedule": GatedCrontab(hour=3, minute=20),
        "args": [],
    },
    # Diário às 04:40 — apaga escolas "fantasma": >7 dias, nenhum usuário
    # confirmou o e-mail nem logou, sem aluno/fatura/pagamento/Asaas (critério
    # em services/ghost_tenant_cleanup.py). Minuto 40: não cruza com nenhuma
    # outra (as de */15 e */30 rodam em :00/:15/:30/:45).
    "cleanup-ghost-tenants": {
        "task": "app.worker.tasks.cleanup_ghost_tenants",
        "schedule": GatedCrontab(hour=4, minute=40),
        "args": [],
    },
    # Diário às 04:00 — gera cobranças mensais da plataforma para escolas ACTIVE
    # cujo next_billing_date <= hoje. Cria PlatformPayment + cobrança Asaas.
    "generate-platform-invoices": {
        "task": "app.worker.tasks.generate_platform_invoices",
        "schedule": GatedCrontab(hour=4, minute=0),
        "args": [],
    },
    # DESATIVADO (2026-07-07): a task retry_failed_whatsapp reenvia direto aos
    # alunos. Precisa de trava de segurança / dry-run antes de rodar em produção
    # — ver memória feedback-testes-envio-nunca-para-alunos. Reativar só depois
    # de decidir a salvaguarda. A task segue no código, apenas não é agendada.
    # "retry-failed-whatsapp": {
    #     "task": "app.worker.tasks.retry_failed_whatsapp",
    #     "schedule": GatedCrontab(minute="*/30"),
    #     "args": [],
    # },
}
