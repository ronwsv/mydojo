"""
Módulo 9 — Serviço de Relatórios (PDF + CSV)

Relatórios disponíveis:
  - Financeiro mensal  → PDF ou CSV
  - Lista de alunos    → CSV
  - Frequência de aulas → PDF ou CSV

Dependência: fpdf2  (pip install fpdf2)

Design:
  - Todas as funções retornam bytes (PDF) ou str (CSV) prontos para streaming.
  - Queries ficam aqui para manter os endpoints finos.
  - Acesso multi-tenant: tenant_id sempre filtrado.
"""

import csv
import io
import logging
from datetime import date, datetime, timedelta
from typing import Optional

from fpdf import FPDF
from sqlmodel import Session, select

from app.core.timezone import format_sp, now_sp
from app.models.financial import Invoice, InvoiceStatus
from app.models.schedule import Lesson, LessonStatus
from app.models.student import Student, StudentStatus
from app.models.tenant import Tenant
from app.models.user import User

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

# Mapa de substituição para caracteres comuns fora do latin-1 que aparecem
# em nomes/descrições e quebram o fpdf2 com fontes core (latin-1 only).
_UNICODE_REPLACE = str.maketrans({
    "—": "-",   # em dash —
    "–": "-",   # en dash –
    "‘": "'",   # ' (aspas simples esquerda)
    "’": "'",   # ' (aspas simples direita)
    "“": '"',   # " (aspas duplas esquerda)
    "”": '"',   # " (aspas duplas direita)
    "…": "...", # …
    "·": ".",   # middle dot
})


def _safe(text: str) -> str:
    """Converte texto para latin-1 safe para uso em PDFs com fpdf2 core fonts."""
    text = text.translate(_UNICODE_REPLACE)
    return text.encode("latin-1", errors="replace").decode("latin-1")

_STATUS_LABELS = {
    InvoiceStatus.PENDING: "Pendente",
    InvoiceStatus.PAID: "Pago",
    InvoiceStatus.OVERDUE: "Vencido",
    InvoiceStatus.CANCELLED: "Cancelado",
}

_LESSON_STATUS_LABELS = {
    LessonStatus.SCHEDULED: "Agendada",
    LessonStatus.COMPLETED: "Realizada",
    LessonStatus.CANCELLED: "Cancelada",
    LessonStatus.NO_SHOW: "Falta",
}


def _get_tenant_name(tenant_id: int, session: Session) -> str:
    tenant = session.get(Tenant, tenant_id)
    name = tenant.name if tenant and hasattr(tenant, "name") else "MyDojo"
    return _safe(name)


def _month_bounds(year: int, month: int):
    """Retorna (first_day, last_day) do mês como objetos date."""
    first = date(year, month, 1)
    if month == 12:
        last = date(year + 1, 1, 1)
    else:
        last = date(year, month + 1, 1)
    return first, last


def _students_map(tenant_id: int, session: Session) -> dict[int, Student]:
    students = session.exec(
        select(Student).where(Student.tenant_id == tenant_id)
    ).all()
    return {s.id: s for s in students}


def _users_map(tenant_id: int, session: Session) -> dict[int, User]:
    users = session.exec(
        select(User).where(User.tenant_id == tenant_id)
    ).all()
    return {u.id: u for u in users}


# ---------------------------------------------------------------------------
# PDF base
# ---------------------------------------------------------------------------

class _PDF(FPDF):
    """FPDF com cabeçalho e rodapé padrão."""

    def __init__(self, tenant_name: str, report_title: str):
        super().__init__()
        self._tenant = _safe(tenant_name)
        self._title = _safe(report_title)
        self.set_auto_page_break(auto=True, margin=18)

    def header(self):
        self.set_font("Helvetica", "B", 13)
        self.cell(0, 8, self._tenant, align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 10)
        self.set_text_color(80, 80, 80)
        self.cell(0, 6, self._title, align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(2)
        self.set_draw_color(180, 180, 180)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def footer(self):
        self.set_y(-13)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(130, 130, 130)
        # Horário operacional da escola (SP) — antes mostrava UTC, confundia o user.
        gen = now_sp().strftime("%d/%m/%Y %H:%M")
        self.cell(0, 6, f"Pag. {self.page_no()} | Gerado em {gen}", align="C")
        self.set_text_color(0, 0, 0)

    def section_title(self, text: str):
        self.set_font("Helvetica", "B", 10)
        self.set_fill_color(240, 240, 240)
        self.cell(0, 7, f"  {text}", fill=True, new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def table_header(self, cols: list[tuple[str, float]]):
        """cols = [(label, width), ...]"""
        self.set_font("Helvetica", "B", 9)
        self.set_fill_color(60, 90, 150)
        self.set_text_color(255, 255, 255)
        for label, w in cols:
            self.cell(w, 7, label, border=0, fill=True, align="C")
        self.ln()
        self.set_text_color(0, 0, 0)

    def table_row(self, values: list[tuple[str, float]], fill: bool = False):
        self.set_font("Helvetica", "", 8)
        self.set_fill_color(248, 248, 250)
        for val, w in values:
            self.cell(w, 6, str(val), border="B", fill=fill, align="L")
        self.ln()


# ---------------------------------------------------------------------------
# 1. Relatório Financeiro Mensal
# ---------------------------------------------------------------------------

def monthly_financial_pdf(
    tenant_id: int,
    year: int,
    month: int,
    session: Session,
) -> bytes:
    """Gera relatório financeiro mensal em PDF. Retorna bytes."""
    first, last = _month_bounds(year, month)
    tenant_name = _get_tenant_name(tenant_id, session)
    student_map = _students_map(tenant_id, session)

    # Faturas pagas (por paid_at)
    paid_invoices = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status == InvoiceStatus.PAID,
            Invoice.paid_at >= datetime(first.year, first.month, first.day),
            Invoice.paid_at < datetime(last.year, last.month, last.day),
        )
    ).all()

    # Faturas pendentes/vencidas (por due_date)
    open_invoices = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.status.in_([InvoiceStatus.PENDING, InvoiceStatus.OVERDUE]),
            Invoice.due_date >= first,
            Invoice.due_date < last,
        )
    ).all()

    revenue = sum(i.paid_amount or i.amount for i in paid_invoices)
    pending_total = sum(i.amount for i in open_invoices if i.status == InvoiceStatus.PENDING)
    overdue_total = sum(i.amount for i in open_invoices if i.status == InvoiceStatus.OVERDUE)

    month_label = f"{month:02d}/{year}"
    pdf = _PDF(tenant_name, f"Relatório Financeiro — {month_label}")
    pdf.add_page()

    # Resumo
    pdf.section_title("Resumo do mês")
    pdf.set_font("Helvetica", "", 9)
    summary = [
        ("Receita recebida", f"R$ {revenue:.2f}"),
        ("Pendente a receber", f"R$ {pending_total:.2f}"),
        ("Vencido (inadimplente)", f"R$ {overdue_total:.2f}"),
        ("Total de faturas pagas", str(len(paid_invoices))),
        ("Total de faturas em aberto", str(len(open_invoices))),
    ]
    for label, value in summary:
        pdf.cell(80, 6, label, border="B")
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(40, 6, value, border="B", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
    pdf.ln(5)

    # Tabela — Faturas Pagas
    if paid_invoices:
        pdf.section_title("Faturas Pagas")
        cols = [("Aluno", 70), ("Vencimento", 28), ("Pago em", 28), ("Valor", 25), ("Recebido", 25)]
        pdf.table_header(cols)
        for idx, inv in enumerate(paid_invoices):
            student = student_map.get(inv.student_id)
            name = _safe(student.full_name[:30] if student else f"#{inv.student_id}")
            due = inv.due_date.strftime("%d/%m/%Y")
            paid_on = format_sp(inv.paid_at, "%d/%m/%Y") if inv.paid_at else "-"
            paid_amt = f"R$ {(inv.paid_amount or inv.amount):.2f}"
            pdf.table_row(
                [(name, 70), (due, 28), (paid_on, 28), (f"R$ {inv.amount:.2f}", 25), (paid_amt, 25)],
                fill=(idx % 2 == 0),
            )
        pdf.ln(4)

    # Tabela — Faturas em Aberto
    if open_invoices:
        pdf.section_title("Faturas em Aberto")
        cols = [("Aluno", 80), ("Vencimento", 30), ("Valor", 30), ("Status", 36)]
        pdf.table_header(cols)
        for idx, inv in enumerate(open_invoices):
            student = student_map.get(inv.student_id)
            name = _safe(student.full_name[:35] if student else f"#{inv.student_id}")
            due = inv.due_date.strftime("%d/%m/%Y")
            status_lbl = _STATUS_LABELS.get(inv.status, inv.status)
            pdf.table_row(
                [(name, 80), (due, 30), (f"R$ {inv.amount:.2f}", 30), (status_lbl, 36)],
                fill=(idx % 2 == 0),
            )

    return bytes(pdf.output())


def monthly_financial_csv(
    tenant_id: int,
    year: int,
    month: int,
    session: Session,
) -> str:
    """Gera relatório financeiro mensal em CSV. Retorna string UTF-8."""
    first, last = _month_bounds(year, month)
    student_map = _students_map(tenant_id, session)

    invoices = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            Invoice.due_date >= first,
            Invoice.due_date < last,
        )
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "ID", "Aluno", "Vencimento", "Valor", "Status",
        "Pago em", "Valor recebido", "Tipo", "Referência",
    ])
    for inv in invoices:
        student = student_map.get(inv.student_id)
        writer.writerow([
            inv.id,
            student.full_name if student else f"#{inv.student_id}",
            inv.due_date.strftime("%d/%m/%Y"),
            f"{inv.amount:.2f}",
            _STATUS_LABELS.get(inv.status, inv.status),
            format_sp(inv.paid_at, "%d/%m/%Y %H:%M") if inv.paid_at else "",
            f"{inv.paid_amount:.2f}" if inv.paid_amount else "",
            inv.invoice_type,
            inv.reference_month or "",
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Lista de Alunos (CSV)
# ---------------------------------------------------------------------------

def student_list_csv(tenant_id: int, session: Session) -> str:
    """Lista completa de alunos em CSV."""
    students = session.exec(
        select(Student)
        .where(Student.tenant_id == tenant_id)
        .order_by(Student.full_name)
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "ID", "Nome", "Email", "Telefone", "Modalidade", "Faixa",
        "Contrato", "Valor mensal", "Valor por aula", "Pacote (aulas)",
        "Dia cobrança", "Status", "Início", "Ativo",
    ])
    for s in students:
        writer.writerow([
            s.id,
            s.full_name,
            s.email or "",
            s.phone or "",
            s.modality,
            s.belt,
            s.contract_type,
            f"{s.monthly_value:.2f}" if s.monthly_value else "",
            f"{s.lesson_value:.2f}" if s.lesson_value else "",
            s.package_lessons or "",
            s.billing_day,
            s.status,
            s.start_date.strftime("%d/%m/%Y") if s.start_date else "",
            "Sim" if s.is_active else "Não",
        ])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 3. Relatório de Frequência / Aulas
# ---------------------------------------------------------------------------

def attendance_pdf(
    tenant_id: int,
    start_date: date,
    end_date: date,
    session: Session,
    teacher_id: Optional[int] = None,
) -> bytes:
    """Relatório de aulas no intervalo. teacher_id filtra por professor (TEACHER role)."""
    tenant_name = _get_tenant_name(tenant_id, session)
    student_map = _students_map(tenant_id, session)
    user_map = _users_map(tenant_id, session)

    query = select(Lesson).where(
        Lesson.tenant_id == tenant_id,
        Lesson.scheduled_at >= datetime(start_date.year, start_date.month, start_date.day),
        Lesson.scheduled_at < datetime(*(end_date + timedelta(days=1)).timetuple()[:3]),
    )
    if teacher_id is not None:
        query = query.where(Lesson.teacher_id == teacher_id)
    lessons = session.exec(query.order_by(Lesson.scheduled_at)).all()

    period = f"{start_date.strftime('%d/%m/%Y')} a {end_date.strftime('%d/%m/%Y')}"
    pdf = _PDF(tenant_name, f"Relatório de Frequência — {period}")
    pdf.add_page()

    # Resumo
    total = len(lessons)
    completed = sum(1 for l in lessons if l.status == LessonStatus.COMPLETED)
    no_show = sum(1 for l in lessons if l.status == LessonStatus.NO_SHOW)
    cancelled = sum(1 for l in lessons if l.status == LessonStatus.CANCELLED)
    scheduled = sum(1 for l in lessons if l.status == LessonStatus.SCHEDULED)
    attendance_rate = (completed / (completed + no_show) * 100) if (completed + no_show) > 0 else 0

    pdf.section_title("Resumo do período")
    pdf.set_font("Helvetica", "", 9)
    for label, value in [
        ("Total de aulas", str(total)),
        ("Realizadas", str(completed)),
        ("Faltas (no-show)", str(no_show)),
        ("Canceladas", str(cancelled)),
        ("Agendadas (futuras)", str(scheduled)),
        ("Taxa de frequência", f"{attendance_rate:.1f}%"),
    ]:
        pdf.cell(80, 6, label, border="B")
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(40, 6, value, border="B", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
    pdf.ln(5)

    # Tabela
    pdf.section_title("Detalhe das aulas")
    cols = [("Data/Hora", 38), ("Aluno", 55), ("Professor", 40), ("Tipo", 25), ("Dur.", 15), ("Status", 23)]
    pdf.table_header(cols)
    for idx, lesson in enumerate(lessons):
        student = student_map.get(lesson.student_id)
        teacher = user_map.get(lesson.teacher_id)
        pdf.table_row([
            (format_sp(lesson.scheduled_at, "%d/%m %H:%M"), 38),
            (_safe(student.full_name[:25] if student else f"#{lesson.student_id}"), 55),
            (_safe(teacher.full_name[:20] if teacher else f"#{lesson.teacher_id}"), 40),
            (_safe(lesson.lesson_type), 25),
            (f"{lesson.duration_minutes}min", 15),
            (_LESSON_STATUS_LABELS.get(lesson.status, lesson.status), 23),
        ], fill=(idx % 2 == 0))

    return bytes(pdf.output())


def attendance_csv(
    tenant_id: int,
    start_date: date,
    end_date: date,
    session: Session,
    teacher_id: Optional[int] = None,
) -> str:
    """Relatório de aulas em CSV."""
    student_map = _students_map(tenant_id, session)
    user_map = _users_map(tenant_id, session)

    query = select(Lesson).where(
        Lesson.tenant_id == tenant_id,
        Lesson.scheduled_at >= datetime(start_date.year, start_date.month, start_date.day),
        Lesson.scheduled_at < datetime(*(end_date + timedelta(days=1)).timetuple()[:3]),
    )
    if teacher_id is not None:
        query = query.where(Lesson.teacher_id == teacher_id)
    lessons = session.exec(query.order_by(Lesson.scheduled_at)).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "ID", "Data", "Hora", "Aluno", "Professor",
        "Tipo", "Duração (min)", "Status", "Link online", "Notas",
    ])
    for lesson in lessons:
        student = student_map.get(lesson.student_id)
        teacher = user_map.get(lesson.teacher_id)
        writer.writerow([
            lesson.id,
            format_sp(lesson.scheduled_at, "%d/%m/%Y"),
            format_sp(lesson.scheduled_at, "%H:%M"),
            student.full_name if student else f"#{lesson.student_id}",
            teacher.full_name if teacher else f"#{lesson.teacher_id}",
            lesson.lesson_type,
            lesson.duration_minutes,
            _LESSON_STATUS_LABELS.get(lesson.status, lesson.status),
            lesson.online_link or "",
            lesson.notes or "",
        ])
    return buf.getvalue()
