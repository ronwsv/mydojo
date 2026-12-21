from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_serializer

from app.schemas._datetime import fmt_utc_z


# ---------------------------------------------------------------------------
# Overview — visão geral do mês corrente
# ---------------------------------------------------------------------------

class StudentStats(BaseModel):
    total: int
    active: int
    paused: int
    defaulter: int
    inactive: int
    new_this_month: int


class FinancialStats(BaseModel):
    revenue_this_month: float       # Soma dos valores pagos no mês
    pending_this_month: float       # Soma das cobranças pendentes no mês
    overdue_total: float            # Soma de todos os valores em atraso (qualquer mês)
    defaulters_count: int           # Alunos distintos com pelo menos 1 cobrança OVERDUE
    paid_count: int                 # Quantidade de faturas PAID pagas no mês
    pending_count: int              # Quantidade de faturas PENDING com vencimento no mês
    overdue_count: int              # Quantidade total de faturas OVERDUE


class ScheduleStats(BaseModel):
    completed: int
    no_show: int
    scheduled_remaining: int        # Aulas futuras SCHEDULED no mês corrente
    attendance_rate: Optional[float]  # completed / (completed + no_show) — None se sem dados


class UpcomingLesson(BaseModel):
    id: int
    student_id: int
    student_name: str
    scheduled_at: datetime
    duration_minutes: int
    lesson_type: str
    # Null = aula avulsa (criada manualmente, fora de qualquer série).
    # Preenchido = aula da série fixa (agenda semanal). Front usa pra mostrar
    # badge "Avulsa" no card "Aulas de hoje" sem precisar fetch separado.
    recurrence_group_id: Optional[int] = None

    @field_serializer("scheduled_at")
    def serialize_scheduled_at(self, v: datetime) -> str:
        return fmt_utc_z(v) or ""


class DashboardOverview(BaseModel):
    students: StudentStats
    financial: FinancialStats       # Zeros para TEACHER (sem visão financeira)
    schedule: ScheduleStats
    upcoming_today: list[UpcomingLesson]


# ---------------------------------------------------------------------------
# Tendência financeira (últimos N meses)
# ---------------------------------------------------------------------------

class MonthlyRevenue(BaseModel):
    month: str          # "YYYY-MM" ex: "2025-04"
    paid: float
    pending: float
    overdue: float


class FinancialTrend(BaseModel):
    months: list[MonthlyRevenue]


# ---------------------------------------------------------------------------
# Distribuição de alunos
# ---------------------------------------------------------------------------

class LevelDistribution(BaseModel):
    level: str
    count: int


class LanguageDistribution(BaseModel):
    language: str
    count: int


class ContractTypeDistribution(BaseModel):
    contract_type: str
    count: int


class StudentBreakdown(BaseModel):
    by_level: list[LevelDistribution]
    by_language: list[LanguageDistribution]
    by_contract_type: list[ContractTypeDistribution]


# ---------------------------------------------------------------------------
# Tendência de aulas (últimas N semanas)
# ---------------------------------------------------------------------------

class WeeklyLessons(BaseModel):
    week_start: str     # "YYYY-MM-DD" (segunda-feira da semana)
    completed: int
    no_show: int
    cancelled: int


class TopStudent(BaseModel):
    student_id: int
    student_name: str
    lessons_count: int


class ScheduleBreakdown(BaseModel):
    attendance_rate_30d: Optional[float]    # Taxa de presença dos últimos 30 dias
    weekly_trend: list[WeeklyLessons]       # Histórico semanal
    top_students: list[TopStudent]          # Top 5 por aulas realizadas (30 dias)


# ---------------------------------------------------------------------------
# Alertas operacionais + KPIs
# ---------------------------------------------------------------------------

class AlertStudent(BaseModel):
    student_id: int
    student_name: str
    email: Optional[str]

class AlertInvoice(BaseModel):
    invoice_id: int
    student_id: int
    student_name: str
    amount: float
    due_date: str           # "YYYY-MM-DD"

class AlertContract(BaseModel):
    contract_id: int
    student_id: int
    student_name: str
    contract_title: str
    valid_until: str        # "YYYY-MM-DD"
    days_until: int

class StudentWithoutLesson(BaseModel):
    student_id: int
    student_name: str
    days_since_last_lesson: Optional[int]   # None se nunca teve aula

class OperationalAlerts(BaseModel):
    defaulters: list[AlertStudent]              # Alunos com status DEFAULTER
    invoices_due_soon: list[AlertInvoice]       # Faturas PENDING vencendo hoje ou amanhã
    contracts_expiring: list[AlertContract]     # Contratos vencendo nos próximos 30 dias
    students_without_lesson: list[StudentWithoutLesson]  # Sem aula há 7+ dias

class DashboardKPIs(BaseModel):
    mrr: float                      # Receita mensal recorrente (ACTIVE + MONTHLY)
    revenue_received: float         # Receita recebida no mês corrente (PAID)
    revenue_expected: float         # Receita prevista no mês (PENDING)
    overdue_amount: float           # Valor total em aberto vencido (OVERDUE)
    defaulter_rate: float           # % de alunos DEFAULTER sobre total ativo (0..1)
    active_students: int
    defaulter_students: int
