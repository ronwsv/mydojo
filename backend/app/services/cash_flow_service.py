"""
Fluxo de caixa projetado (regime de caixa): realizado + previsto, mês a mês.

`build_cash_flow` é pura (listas in, schema out) — testável sem banco.
`get_cash_flow` faz as queries (sempre por tenant_id) e delega.

Regras:
  - Entradas realizadas: Invoice PAID no mês de `paid_at` (SP), valor `paid_amount`
    (ou `amount` se None; pró-bono tem paid_amount=0 e continua 0).
  - Entradas previstas: PENDING por `due_date`; OVERDUE separado. CANCELLED e
    PENDING_CANCEL ignoradas.
  - Saídas: Expense paga no mês de `paid_at` (legado sem paid_at → `expense_date`);
    pendente no mês de `expense_date`.
  - Recorrentes: projetadas só do mês atual em diante, e só se o mês ainda não
    tem Expense lançada com o mesmo `recurring_id`.
"""
from calendar import monthrange
from datetime import date
from typing import Iterable

from sqlalchemy import and_, or_
from sqlmodel import Session, select

from app.core.timezone import day_end_utc, day_start_utc, to_sp, today_sp
from app.models.financial import Expense, ExpenseStatus, Invoice, InvoiceStatus, RecurringExpense
from app.schemas.financial import CashFlow, CashFlowMonth
from app.services.financial_service import add_months_clip


def _key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _shift(first: date, n: int) -> date:
    return add_months_clip(first.replace(day=1), n)


def build_cash_flow(
    invoices: Iterable[Invoice],
    expenses: Iterable[Expense],
    recurrings: Iterable[RecurringExpense],
    today: date,
    past: int,
    future: int,
) -> CashFlow:
    cur = today.replace(day=1)
    first = _shift(cur, -past)
    keys = [_key(_shift(first, i)) for i in range(past + future + 1)]
    zero = lambda: dict(ir=0.0, ie=0.0, io=0.0, er=0.0, ee=0.0)
    acc = {k: zero() for k in keys}

    for inv in invoices:
        if inv.status == InvoiceStatus.PAID:
            k, f = (_key(to_sp(inv.paid_at).date()) if inv.paid_at else None), "ir"
            v = inv.paid_amount if inv.paid_amount is not None else inv.amount
        elif inv.status == InvoiceStatus.PENDING:
            k, f, v = _key(inv.due_date), "ie", inv.amount
        elif inv.status == InvoiceStatus.OVERDUE:
            k, f, v = _key(inv.due_date), "io", inv.amount
        else:  # CANCELLED / PENDING_CANCEL
            continue
        if k in acc:
            acc[k][f] += v

    launched: set[tuple[int, str]] = set()
    for exp in expenses:
        if exp.recurring_id is not None:
            launched.add((exp.recurring_id, _key(exp.expense_date)))
        if exp.status == ExpenseStatus.PAID.value:
            k = _key(to_sp(exp.paid_at).date() if exp.paid_at else exp.expense_date)
            f = "er"
        else:
            k, f = _key(exp.expense_date), "ee"
        if k in acc:
            acc[k][f] += exp.amount

    for rec in recurrings:
        if not rec.is_active:
            continue
        for i in range(past, past + future + 1):  # mês atual em diante
            month_first = _shift(first, i)
            occ = month_first.replace(day=min(rec.day_of_month, _last_day(month_first)))
            if occ < rec.start_date or (rec.end_date and occ > rec.end_date):
                continue
            k = _key(occ)
            if (rec.id, k) not in launched:
                acc[k]["ee"] += rec.amount

    months, running = [], 0.0
    for k in keys:
        a = acc[k]
        balance = a["ir"] + a["ie"] + a["io"] - a["er"] - a["ee"]
        running += balance
        months.append(CashFlowMonth(
            month=k,
            is_future=k > _key(cur),
            income_realized=round(a["ir"], 2),
            income_expected=round(a["ie"], 2),
            income_overdue=round(a["io"], 2),
            expense_realized=round(a["er"], 2),
            expense_expected=round(a["ee"], 2),
            balance=round(balance, 2),
            cumulative_balance=round(running, 2),
        ))
    return CashFlow(months=months)


def _last_day(d: date) -> int:
    return monthrange(d.year, d.month)[1]


def get_cash_flow(tenant_id: int, session: Session, past: int = 3, future: int = 6) -> CashFlow:
    today = today_sp()
    first = _shift(today, -past)
    last = _shift(today, future)
    last = last.replace(day=_last_day(last))
    lo, hi = day_start_utc(first), day_end_utc(last)

    invoices = session.exec(
        select(Invoice).where(
            Invoice.tenant_id == tenant_id,
            or_(
                and_(Invoice.status == InvoiceStatus.PAID, Invoice.paid_at >= lo, Invoice.paid_at <= hi),
                and_(
                    Invoice.status.in_([InvoiceStatus.PENDING, InvoiceStatus.OVERDUE]),
                    Invoice.due_date >= first, Invoice.due_date <= last,
                ),
            ),
        )
    ).all()
    expenses = session.exec(
        select(Expense).where(
            Expense.tenant_id == tenant_id,
            or_(
                and_(Expense.expense_date >= first, Expense.expense_date <= last),
                and_(Expense.paid_at >= lo, Expense.paid_at <= hi),
            ),
        )
    ).all()
    recurrings = session.exec(
        select(RecurringExpense).where(
            RecurringExpense.tenant_id == tenant_id, RecurringExpense.is_active == True  # noqa: E712
        )
    ).all()
    return build_cash_flow(invoices, expenses, recurrings, today, past, future)
