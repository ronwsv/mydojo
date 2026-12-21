"""
Módulo 6 — Relatórios e Dashboard

Endpoints:
  GET /dashboard/overview   — métricas chave do mês corrente
  GET /dashboard/financial  — tendência de receita (últimos N meses)
  GET /dashboard/students   — distribuição por faixa, modalidade, contrato
  GET /dashboard/schedule   — tendência semanal, taxa de presença, top alunos
  GET /dashboard/alerts     — alertas operacionais priorizados (OWNER/ADMIN)
  GET /dashboard/kpis       — KPIs financeiros chave (OWNER/ADMIN)

Regras de acesso:
  - TEACHER: overview e schedule filtrados para suas próprias aulas;
             sem acesso a /financial, /students, /alerts nem /kpis.
  - OWNER/ADMIN: visão completa do tenant.
"""

import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import distinct
from sqlmodel import func, select

from app.api.deps import CurrentUser, SessionDep
from app.core.timezone import (
    SAO_PAULO,
    day_end_utc,
    day_start_utc,
    now_sp,
    today_bounds_utc,
    today_sp,
    to_utc,
)
from app.models.contract import Contract, ContractStatus
from app.models.financial import Invoice, InvoiceStatus
from app.models.schedule import Lesson, LessonStatus
from app.models.student import ContractType, Student, StudentStatus
from app.models.user import UserRole
from app.schemas.dashboard import (
    AlertContract,
    AlertInvoice,
    AlertStudent,
    ContractTypeDistribution,
    DashboardKPIs,
    DashboardOverview,
    FinancialStats,
    FinancialTrend,
    BeltDistribution,
    ModalityDistribution,
    MonthlyRevenue,
    OperationalAlerts,
    ScheduleBreakdown,
    ScheduleStats,
    StudentBreakdown,
    StudentStats,
    StudentWithoutLesson,
    TopStudent,
    UpcomingLesson,
    WeeklyLessons,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _month_bounds(ref: datetime) -> tuple[date, date]:
    """Retorna (primeiro_dia, último_dia) do mês de `ref`."""
    first = ref.replace(day=1).date()
    if ref.month == 12:
        last = ref.replace(year=ref.year + 1, month=1, day=1).date() - timedelta(days=1)
    else:
        last = ref.replace(month=ref.month + 1, day=1).date() - timedelta(days=1)
    return first, last


def _advance_month(d: date) -> date:
    """Avança exatamente 1 mês."""
    if d.month == 12:
        return d.replace(year=d.year + 1, month=1)
    return d.replace(month=d.month + 1)


# ---------------------------------------------------------------------------
# GET /overview
# ---------------------------------------------------------------------------

@router.get("/overview", response_model=DashboardOverview)
def get_overview(current_user: CurrentUser, session: SessionDep):
    """
    Visão geral do mês corrente.
    TEACHER: schedule e upcoming filtrados para suas próprias aulas;
             indicadores financeiros retornam zero.
    """
    tenant_id = current_user.tenant_id
    now = now_sp()
    month_first, month_last = _month_bounds(now)
    today_start, today_end = today_bounds_utc()

    # ------------------------------------------------------------------
    # Alunos
    # ------------------------------------------------------------------
    student_rows = session.exec(
        select(Student.status, func.count(Student.id))
        .where(Student.tenant_id == tenant_id, Student.is_active == True)
        .group_by(Student.status)
    ).all()

    status_map: dict[str, int] = {s.value: c for s, c in student_rows}

    new_this_month: int = session.exec(
        select(func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.created_at >= day_start_utc(month_first),
        )
    ).one()

    student_stats = StudentStats(
        total=sum(status_map.values()),
        active=status_map.get(StudentStatus.ACTIVE.value, 0),
        paused=status_map.get(StudentStatus.PAUSED.value, 0),
        defaulter=status_map.get(StudentStatus.DEFAULTER.value, 0),
        inactive=status_map.get(StudentStatus.INACTIVE.value, 0),
        new_this_month=new_this_month,
    )

    # ------------------------------------------------------------------
    # Financeiro (OWNER/ADMIN apenas)
    # ------------------------------------------------------------------
    if current_user.role in (UserRole.OWNER, UserRole.ADMIN):
        month_first_dt = day_start_utc(month_first)
        month_last_dt = day_end_utc(month_last)

        # Receita: soma de invoices PAID cujo paid_at está no mês (fluxo de caixa)
        revenue_this_month = float(session.exec(
            select(func.coalesce(func.sum(Invoice.amount), 0.0)).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.PAID,
                Invoice.paid_at >= month_first_dt,
                Invoice.paid_at <= month_last_dt,
            )
        ).one() or 0)

        # Pendente: invoices PENDING com vencimento no mês
        pending_this_month = float(session.exec(
            select(func.coalesce(func.sum(Invoice.amount), 0.0)).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.PENDING,
                Invoice.due_date >= month_first,
                Invoice.due_date <= month_last,
            )
        ).one() or 0)

        overdue_total = float(session.exec(
            select(func.coalesce(func.sum(Invoice.amount), 0.0)).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.OVERDUE,
            )
        ).one() or 0)

        defaulters_count: int = session.exec(
            select(func.count(distinct(Invoice.student_id))).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.OVERDUE,
            )
        ).one()

        paid_count: int = session.exec(
            select(func.count(Invoice.id)).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.PAID,
                Invoice.paid_at >= month_first_dt,
                Invoice.paid_at <= month_last_dt,
            )
        ).one()

        pending_count: int = session.exec(
            select(func.count(Invoice.id)).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.PENDING,
                Invoice.due_date >= month_first,
                Invoice.due_date <= month_last,
            )
        ).one()

        overdue_count: int = session.exec(
            select(func.count(Invoice.id)).where(
                Invoice.tenant_id == tenant_id,
                Invoice.status == InvoiceStatus.OVERDUE,
            )
        ).one()

        financial_stats = FinancialStats(
            revenue_this_month=revenue_this_month,
            pending_this_month=pending_this_month,
            overdue_total=overdue_total,
            defaulters_count=defaulters_count,
            paid_count=paid_count,
            pending_count=pending_count,
            overdue_count=overdue_count,
        )
    else:
        financial_stats = FinancialStats(
            revenue_this_month=0.0,
            pending_this_month=0.0,
            overdue_total=0.0,
            defaulters_count=0,
            paid_count=0,
            pending_count=0,
            overdue_count=0,
        )

    # ------------------------------------------------------------------
    # Agenda do mês
    # ------------------------------------------------------------------
    lesson_month_start = day_start_utc(month_first)
    lesson_month_end = day_end_utc(month_last)

    # Completed / no-show / cancelled: conta todo o mês (passado + atual)
    lesson_q = (
        select(Lesson.status, func.count(Lesson.id))
        .where(
            Lesson.tenant_id == tenant_id,
            Lesson.scheduled_at >= lesson_month_start,
            Lesson.scheduled_at <= lesson_month_end,
            Lesson.status.in_([
                LessonStatus.COMPLETED,
                LessonStatus.NO_SHOW,
                LessonStatus.CANCELLED,
            ]),
        )
        .group_by(Lesson.status)
    )
    if current_user.role == UserRole.TEACHER:
        lesson_q = lesson_q.where(Lesson.teacher_id == current_user.id)

    lesson_rows = session.exec(lesson_q).all()
    lesson_map: dict[str, int] = {s.value: c for s, c in lesson_rows}

    completed = lesson_map.get(LessonStatus.COMPLETED.value, 0)
    no_show = lesson_map.get(LessonStatus.NO_SHOW.value, 0)
    denom = completed + no_show
    attendance_rate = round(completed / denom, 4) if denom > 0 else None

    # Remaining: apenas aulas SCHEDULED com horário futuro (>= now)
    remaining_q = select(func.count(Lesson.id)).where(
        Lesson.tenant_id == tenant_id,
        Lesson.status == LessonStatus.SCHEDULED,
        Lesson.scheduled_at >= now,
        Lesson.scheduled_at <= lesson_month_end,
    )
    if current_user.role == UserRole.TEACHER:
        remaining_q = remaining_q.where(Lesson.teacher_id == current_user.id)

    scheduled_remaining: int = session.exec(remaining_q).one()

    schedule_stats = ScheduleStats(
        completed=completed,
        no_show=no_show,
        scheduled_remaining=scheduled_remaining,
        attendance_rate=attendance_rate,
    )

    # ------------------------------------------------------------------
    # Próximas aulas hoje (máx. 10)
    # ------------------------------------------------------------------
    upcoming_q = (
        select(Lesson)
        .where(
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.SCHEDULED,
            Lesson.scheduled_at >= today_start,
            Lesson.scheduled_at <= today_end,
        )
        .order_by(Lesson.scheduled_at)
        .limit(10)
    )
    if current_user.role == UserRole.TEACHER:
        upcoming_q = upcoming_q.where(Lesson.teacher_id == current_user.id)

    upcoming_lessons = session.exec(upcoming_q).all()

    student_ids = list({l.student_id for l in upcoming_lessons})
    name_map: dict[int, str] = {}
    if student_ids:
        for sid, sname in session.exec(
            select(Student.id, Student.full_name).where(Student.id.in_(student_ids))
        ).all():
            name_map[sid] = sname

    upcoming_today = [
        UpcomingLesson(
            id=l.id,
            student_id=l.student_id,
            student_name=name_map.get(l.student_id, "—"),
            scheduled_at=l.scheduled_at,
            duration_minutes=l.duration_minutes,
            lesson_type=l.lesson_type.value,
            recurrence_group_id=l.recurrence_group_id,
        )
        for l in upcoming_lessons
    ]

    return DashboardOverview(
        students=student_stats,
        financial=financial_stats,
        schedule=schedule_stats,
        upcoming_today=upcoming_today,
    )


# ---------------------------------------------------------------------------
# GET /financial — tendência dos últimos N meses
# ---------------------------------------------------------------------------

@router.get("/financial", response_model=FinancialTrend)
def get_financial_trend(
    current_user: CurrentUser,
    session: SessionDep,
    months: int = Query(default=6, ge=1, le=24, description="Número de meses retroativos"),
):
    """
    Receita mês a mês dos últimos N meses.
    Apenas OWNER/ADMIN.
    """
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN têm acesso aos relatórios financeiros.",
        )

    today = today_sp()
    # Primeiro dia do mês mais antigo do período
    start_month = today.replace(day=1)
    for _ in range(months - 1):
        start_month = (start_month - timedelta(days=1)).replace(day=1)

    start_month_dt = day_start_utc(start_month)

    # PAID: agrupado por paid_at (fluxo de caixa — mês em que o dinheiro entrou)
    paid_rows = session.exec(
        select(func.to_char(Invoice.paid_at, "YYYY-MM"), func.sum(Invoice.amount))
        .where(
            Invoice.tenant_id == current_user.tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= start_month_dt,
        )
        .group_by(func.to_char(Invoice.paid_at, "YYYY-MM"))
    ).all()

    # PENDING + OVERDUE: agrupado por due_date (quando eram/são esperadas)
    pending_overdue_rows = session.exec(
        select(
            func.to_char(Invoice.due_date, "YYYY-MM"),
            Invoice.status,
            func.sum(Invoice.amount),
        )
        .where(
            Invoice.tenant_id == current_user.tenant_id,
            Invoice.status.in_([InvoiceStatus.PENDING, InvoiceStatus.OVERDUE]),
            Invoice.due_date >= start_month,
        )
        .group_by(func.to_char(Invoice.due_date, "YYYY-MM"), Invoice.status)
    ).all()

    # Monta dict de dados por mês
    data: dict[str, dict[str, float]] = {}

    for month_str, total in paid_rows:
        if month_str:
            data.setdefault(month_str, {})[InvoiceStatus.PAID.value] = float(total or 0)

    for month_str, inv_status, total in pending_overdue_rows:
        if month_str:
            data.setdefault(month_str, {})[inv_status.value] = float(total or 0)

    # Gera lista completa preenchendo meses sem dados com zero
    result: list[MonthlyRevenue] = []
    cursor = start_month
    while cursor <= today:
        ms = cursor.strftime("%Y-%m")
        md = data.get(ms, {})
        result.append(MonthlyRevenue(
            month=ms,
            paid=md.get(InvoiceStatus.PAID.value, 0.0),
            pending=md.get(InvoiceStatus.PENDING.value, 0.0),
            overdue=md.get(InvoiceStatus.OVERDUE.value, 0.0),
        ))
        cursor = _advance_month(cursor)

    return FinancialTrend(months=result)


# ---------------------------------------------------------------------------
# GET /students — distribuição por faixa, modalidade, contrato
# ---------------------------------------------------------------------------

@router.get("/students", response_model=StudentBreakdown)
def get_student_breakdown(current_user: CurrentUser, session: SessionDep):
    """
    Distribuição de alunos ativos por faixa, modalidade e tipo de contrato.
    Apenas OWNER/ADMIN.
    """
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN têm acesso à distribuição de alunos.",
        )

    tenant_id = current_user.tenant_id
    active_filter = [
        Student.tenant_id == tenant_id,
        Student.is_active == True,
        Student.status == StudentStatus.ACTIVE,
    ]

    level_rows = session.exec(
        select(Student.belt, func.count(Student.id))
        .where(*active_filter)
        .group_by(Student.belt)
        .order_by(Student.belt)
    ).all()

    modality_rows = session.exec(
        select(Student.modality, func.count(Student.id))
        .where(*active_filter)
        .group_by(Student.modality)
        .order_by(Student.modality)
    ).all()

    contract_rows = session.exec(
        select(Student.contract_type, func.count(Student.id))
        .where(Student.tenant_id == tenant_id, Student.is_active == True)
        .group_by(Student.contract_type)
        .order_by(Student.contract_type)
    ).all()

    return StudentBreakdown(
        by_belt=[
            BeltDistribution(belt=lvl.value, count=cnt)
            for lvl, cnt in level_rows
            if lvl is not None
        ],
        by_modality=[
            ModalityDistribution(modality=lang.value, count=cnt)
            for lang, cnt in modality_rows
            if lang is not None
        ],
        by_contract_type=[
            ContractTypeDistribution(contract_type=ct.value, count=cnt)
            for ct, cnt in contract_rows
            if ct is not None
        ],
    )


# ---------------------------------------------------------------------------
# GET /schedule — tendência semanal e top alunos
# ---------------------------------------------------------------------------

@router.get("/schedule", response_model=ScheduleBreakdown)
def get_schedule_breakdown(
    current_user: CurrentUser,
    session: SessionDep,
    weeks: int = Query(default=8, ge=1, le=26, description="Número de semanas retroativas"),
):
    """
    Tendência semanal de aulas + taxa de presença dos últimos 30 dias + top 5 alunos.
    TEACHER: filtrado para suas próprias aulas.
    """
    tenant_id = current_user.tenant_id
    today = today_sp()

    # Início do período semanal (segunda-feira da semana mais antiga)
    this_monday = today - timedelta(days=today.weekday())
    period_start = this_monday - timedelta(weeks=weeks - 1)
    period_start_dt = day_start_utc(period_start)

    # ------------------------------------------------------------------
    # Tendência semanal (date_trunc no PostgreSQL retorna a segunda-feira)
    # ------------------------------------------------------------------
    weekly_q = (
        select(
            func.date_trunc("week", Lesson.scheduled_at),
            Lesson.status,
            func.count(Lesson.id),
        )
        .where(
            Lesson.tenant_id == tenant_id,
            Lesson.scheduled_at >= period_start_dt,
            Lesson.status.in_([
                LessonStatus.COMPLETED,
                LessonStatus.NO_SHOW,
                LessonStatus.CANCELLED,
            ]),
        )
        .group_by(func.date_trunc("week", Lesson.scheduled_at), Lesson.status)
    )
    if current_user.role == UserRole.TEACHER:
        weekly_q = weekly_q.where(Lesson.teacher_id == current_user.id)

    week_data: dict[str, dict[str, int]] = {}
    for week_dt, ls, cnt in session.exec(weekly_q).all():
        ws = week_dt.strftime("%Y-%m-%d")
        if ws not in week_data:
            week_data[ws] = {}
        week_data[ws][ls.value] = cnt

    # Gera lista completa de semanas, preenchendo com zeros
    weekly_trend: list[WeeklyLessons] = []
    cursor = period_start
    for _ in range(weeks):
        ws = cursor.strftime("%Y-%m-%d")
        wd = week_data.get(ws, {})
        weekly_trend.append(WeeklyLessons(
            week_start=ws,
            completed=wd.get(LessonStatus.COMPLETED.value, 0),
            no_show=wd.get(LessonStatus.NO_SHOW.value, 0),
            cancelled=wd.get(LessonStatus.CANCELLED.value, 0),
        ))
        cursor += timedelta(weeks=1)

    # ------------------------------------------------------------------
    # Taxa de presença — últimos 30 dias
    # ------------------------------------------------------------------
    since_30d = day_start_utc(today - timedelta(days=30))
    att_q = (
        select(Lesson.status, func.count(Lesson.id))
        .where(
            Lesson.tenant_id == tenant_id,
            Lesson.scheduled_at >= since_30d,
            Lesson.status.in_([LessonStatus.COMPLETED, LessonStatus.NO_SHOW]),
        )
        .group_by(Lesson.status)
    )
    if current_user.role == UserRole.TEACHER:
        att_q = att_q.where(Lesson.teacher_id == current_user.id)

    att_map: dict[str, int] = {s.value: c for s, c in session.exec(att_q).all()}
    c30 = att_map.get(LessonStatus.COMPLETED.value, 0)
    ns30 = att_map.get(LessonStatus.NO_SHOW.value, 0)
    denom30 = c30 + ns30
    att_rate = round(c30 / denom30, 4) if denom30 > 0 else None

    # ------------------------------------------------------------------
    # Top 5 alunos por aulas realizadas (últimos 30 dias)
    # ------------------------------------------------------------------
    top_q = (
        select(Lesson.student_id, func.count(Lesson.id))
        .where(
            Lesson.tenant_id == tenant_id,
            Lesson.status == LessonStatus.COMPLETED,
            Lesson.scheduled_at >= since_30d,
        )
        .group_by(Lesson.student_id)
        .order_by(func.count(Lesson.id).desc())
        .limit(5)
    )
    if current_user.role == UserRole.TEACHER:
        top_q = top_q.where(Lesson.teacher_id == current_user.id)

    top_rows = session.exec(top_q).all()
    top_student_ids = [sid for sid, _ in top_rows]

    name_map: dict[int, str] = {}
    if top_student_ids:
        for sid, sname in session.exec(
            select(Student.id, Student.full_name).where(Student.id.in_(top_student_ids))
        ).all():
            name_map[sid] = sname

    top_students = [
        TopStudent(
            student_id=sid,
            student_name=name_map.get(sid, "—"),
            lessons_count=cnt,
        )
        for sid, cnt in top_rows
    ]

    return ScheduleBreakdown(
        attendance_rate_30d=att_rate,
        weekly_trend=weekly_trend,
        top_students=top_students,
    )


# ---------------------------------------------------------------------------
# GET /alerts — alertas operacionais priorizados
# ---------------------------------------------------------------------------

@router.get("/alerts", response_model=OperationalAlerts)
def get_alerts(
    current_user: CurrentUser,
    session: SessionDep,
    days_ahead: int = Query(default=30, ge=1, le=90, description="Janela de contratos a vencer"),
    inactive_days: int = Query(default=7, ge=1, le=60, description="Dias sem aula para alertar"),
):
    """
    Alertas operacionais priorizados para ação imediata.
    Apenas OWNER/ADMIN.
    """
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN têm acesso aos alertas.",
        )

    tenant_id = current_user.tenant_id
    today = today_sp()
    tomorrow = today + timedelta(days=1)

    # -- Alunos DEFAULTER ------------------------------------------------
    defaulter_students = session.exec(
        select(Student).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.DEFAULTER,
        ).order_by(Student.full_name)
    ).all()

    defaulters = [
        AlertStudent(student_id=s.id, student_name=s.full_name, email=s.email)
        for s in defaulter_students
    ]

    # -- Faturas PENDING vencendo hoje ou amanhã -------------------------
    due_soon_invoices = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PENDING,
            Invoice.due_date >= today,
            Invoice.due_date <= tomorrow,
        ).order_by(Invoice.due_date)
    ).all()

    student_ids_inv = list({inv.student_id for inv in due_soon_invoices})
    inv_student_map: dict[int, Student] = {}
    if student_ids_inv:
        for s in session.exec(select(Student).where(Student.id.in_(student_ids_inv))).all():
            inv_student_map[s.id] = s

    invoices_due_soon = [
        AlertInvoice(
            invoice_id=inv.id,
            student_id=inv.student_id,
            student_name=inv_student_map[inv.student_id].full_name if inv.student_id in inv_student_map else "—",
            amount=float(inv.amount),
            due_date=str(inv.due_date),
        )
        for inv in due_soon_invoices
    ]

    # -- Contratos vencendo nos próximos N dias --------------------------
    expiry_limit = today + timedelta(days=days_ahead)
    expiring_contracts = session.exec(
        select(Contract).where(
            Contract.tenant_id == tenant_id,
            Contract.is_active == True,
            Contract.valid_until.isnot(None),  # type: ignore[union-attr]
            Contract.valid_until >= today,
            Contract.valid_until <= expiry_limit,
            Contract.status.in_([ContractStatus.ACTIVE, ContractStatus.SIGNED]),
        ).order_by(Contract.valid_until)
    ).all()

    student_ids_ct = list({c.student_id for c in expiring_contracts})
    ct_student_map: dict[int, Student] = {}
    if student_ids_ct:
        for s in session.exec(select(Student).where(Student.id.in_(student_ids_ct))).all():
            ct_student_map[s.id] = s

    contracts_expiring = [
        AlertContract(
            contract_id=c.id,
            student_id=c.student_id,
            student_name=ct_student_map[c.student_id].full_name if c.student_id in ct_student_map else "—",
            contract_title=c.title,
            valid_until=str(c.valid_until),
            days_until=(c.valid_until - today).days,
        )
        for c in expiring_contracts
    ]

    # -- Alunos ativos sem aula há N+ dias -------------------------------
    since_dt = to_utc(now_sp()).replace(tzinfo=None) - timedelta(days=inactive_days)
    active_students = session.exec(
        select(Student).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.ACTIVE,
        )
    ).all()

    # Última aula por aluno (COMPLETED ou SCHEDULED)
    last_lesson_rows = session.exec(
        select(Lesson.student_id, func.max(Lesson.scheduled_at)).where(
            Lesson.tenant_id == tenant_id,
            Lesson.status.in_([LessonStatus.COMPLETED, LessonStatus.SCHEDULED]),
        ).group_by(Lesson.student_id)
    ).all()
    last_lesson_map: dict[int, datetime] = {sid: dt for sid, dt in last_lesson_rows}

    students_without_lesson: list[StudentWithoutLesson] = []
    for s in active_students:
        last = last_lesson_map.get(s.id)
        if last is None:
            students_without_lesson.append(
                StudentWithoutLesson(student_id=s.id, student_name=s.full_name, days_since_last_lesson=None)
            )
        elif last < since_dt:
            days_ago = (to_utc(now_sp()).replace(tzinfo=None) - last).days
            students_without_lesson.append(
                StudentWithoutLesson(student_id=s.id, student_name=s.full_name, days_since_last_lesson=days_ago)
            )

    students_without_lesson.sort(key=lambda x: (x.days_since_last_lesson is None, -(x.days_since_last_lesson or 0)))

    return OperationalAlerts(
        defaulters=defaulters,
        invoices_due_soon=invoices_due_soon,
        contracts_expiring=contracts_expiring,
        students_without_lesson=students_without_lesson,
    )


# ---------------------------------------------------------------------------
# GET /kpis — KPIs financeiros chave
# ---------------------------------------------------------------------------

@router.get("/kpis", response_model=DashboardKPIs)
def get_kpis(current_user: CurrentUser, session: SessionDep):
    """
    KPIs financeiros: MRR, receita recebida/prevista no mês, inadimplência.
    Apenas OWNER/ADMIN.
    """
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN têm acesso aos KPIs.",
        )

    tenant_id = current_user.tenant_id
    now = now_sp()
    month_first, month_last = _month_bounds(now)
    month_first_dt = day_start_utc(month_first)
    month_last_dt = day_end_utc(month_last)

    # MRR — soma de monthly_value de alunos ACTIVE com contrato MONTHLY
    mrr = float(session.exec(
        select(func.coalesce(func.sum(Student.monthly_value), 0.0)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status == StudentStatus.ACTIVE,
            Student.contract_type == ContractType.MONTHLY,
            Student.monthly_value.isnot(None),  # type: ignore[union-attr]
        )
    ).one() or 0)

    # Receita recebida no mês (faturas PAID cujo paid_at está no mês)
    revenue_received = float(session.exec(
        select(func.coalesce(func.sum(Invoice.amount), 0.0)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= month_first_dt,
            Invoice.paid_at <= month_last_dt,
        )
    ).one() or 0)

    # Receita prevista no mês (faturas PENDING com vencimento no mês)
    revenue_expected = float(session.exec(
        select(func.coalesce(func.sum(Invoice.amount), 0.0)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PENDING,
            Invoice.due_date >= month_first,
            Invoice.due_date <= month_last,
        )
    ).one() or 0)

    # Valor total vencido (OVERDUE — qualquer mês)
    overdue_amount = float(session.exec(
        select(func.coalesce(func.sum(Invoice.amount), 0.0)).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.OVERDUE,
        )
    ).one() or 0)

    # Contagem de alunos ativos e inadimplentes
    student_counts = session.exec(
        select(Student.status, func.count(Student.id)).where(
            Student.tenant_id == tenant_id,
            Student.is_active == True,
            Student.status.in_([StudentStatus.ACTIVE, StudentStatus.DEFAULTER]),
        ).group_by(Student.status)
    ).all()

    counts: dict[str, int] = {s.value: c for s, c in student_counts}
    active_count = counts.get(StudentStatus.ACTIVE.value, 0)
    defaulter_count = counts.get(StudentStatus.DEFAULTER.value, 0)
    total_relevant = active_count + defaulter_count
    defaulter_rate = round(defaulter_count / total_relevant, 4) if total_relevant > 0 else 0.0

    return DashboardKPIs(
        mrr=mrr,
        revenue_received=revenue_received,
        revenue_expected=revenue_expected,
        overdue_amount=overdue_amount,
        defaulter_rate=defaulter_rate,
        active_students=active_count,
        defaulter_students=defaulter_count,
    )
