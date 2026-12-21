"""
Script de seed para dados demo.

Cria um tenant "Demo" com:
  - 1 owner: admin@demo.com / Demo@2025#
  - 2 alunos: Carlos e Maria
  - Entradas (invoices pagas) dos últimos 3 meses
  - Saídas (expenses) realistas para um professor autônomo

Uso:
    cd backend && python scripts/seed_demo.py
    cd backend && python scripts/seed_demo.py --reset  # apaga e recria
"""

import sys
import os
import argparse
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select
from app.database import engine, create_db_and_tables
from app.models.tenant import Tenant, PlanType, SubscriptionStatus
from app.models.user import User, UserRole
from app.models.student import Student, Language, LanguageLevel, ContractType, StudentStatus
from app.models.financial import Invoice, Expense, InvoiceType, InvoiceStatus, BillingType, ExpenseCategory, CostType
from app.models.schedule import AvailabilitySlot

from app.core.security import get_password_hash

DEMO_EMAIL = "admin@demo.com"
DEMO_PASSWORD = "Demo@2025#"
DEMO_SUBDOMAIN = "demo"


def wipe_demo():
    """Remove tenant demo e tudo associado usando conexão raw dedicada."""
    from sqlalchemy import text

    with engine.begin() as conn:
        row = conn.execute(text("SELECT id FROM tenants WHERE subdomain = :s"), {"s": DEMO_SUBDOMAIN}).first()
        if not row:
            return
        tid = row[0]

        tables_in_order = [
            "notification_logs",
            "tenant_notification_configs",
            "contact_messages",
            "site_services",
            "site_testimonials",
            "site_contents",
            "availability_slots",
            "time_blocks",
            "lessons",
            "student_notes",
            "contract_modalities",
            "contracts",
            "platform_payments",
            "invoices",
            "expenses",
            "students",
            "users",
        ]
        for table in tables_in_order:
            conn.execute(text(f"DELETE FROM {table} WHERE tenant_id = :tid"), {"tid": tid})
        conn.execute(text("DELETE FROM tenants WHERE id = :tid"), {"tid": tid})

    print("[RESET] Tenant demo apagado.")


def months_back(n: int) -> tuple[date, str]:
    """Retorna (dia 5 do mês n meses atrás, 'YYYY-MM')."""
    today = date.today()
    month = today.month - n
    year = today.year
    while month <= 0:
        month += 12
        year -= 1
    d = date(year, month, 5)
    return d, f"{year}-{month:02d}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Remove tenant demo antes de recriar")
    args = parser.parse_args()

    create_db_and_tables()

    with Session(engine) as session:
        if args.reset:
            wipe_demo()

        # ── Tenant ──────────────────────────────────────────────────────────
        tenant = session.exec(select(Tenant).where(Tenant.subdomain == DEMO_SUBDOMAIN)).first()
        if tenant:
            print(f"[SKIP] Tenant '{DEMO_SUBDOMAIN}' já existe (id={tenant.id}). Use --reset para recriar.")
            return

        tenant = Tenant(
            name="Escola Demo — Prof. João",
            subdomain=DEMO_SUBDOMAIN,
            contact_email=DEMO_EMAIL,
            phone="11999990000",
            plan=PlanType.PRO,
            subscription_status=SubscriptionStatus.ACTIVE,
            max_students=50,
            max_users=None,
            is_active=True,
        )
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
        tid = tenant.id
        print(f"[OK] Tenant criado: {tenant.name} (id={tid})")

        # ── Owner ────────────────────────────────────────────────────────────
        owner = User(
            email=DEMO_EMAIL,
            full_name="João Silva",
            hashed_password=get_password_hash(DEMO_PASSWORD),
            role=UserRole.OWNER,
            tenant_id=tid,
            is_active=True,
            # Sem isso o login recusa com "E-mail não verificado" (não há
            # caixa de entrada real pra clicar no link em dev).
            is_verified=True,
        )
        session.add(owner)
        session.commit()
        session.refresh(owner)
        print(f"[OK] Owner criado: {owner.email} / {DEMO_PASSWORD}")

        # ── Alunos ──────────────────────────────────────────────────────────
        carlos = Student(
            tenant_id=tid,
            full_name="Carlos Eduardo Mendes",
            email="carlos.mendes@email.com",
            phone="11988881111",
            birth_date=date(1992, 6, 15),
            language=Language.ENGLISH,
            level=LanguageLevel.B1,
            contract_type=ContractType.MONTHLY,
            monthly_value=480.0,
            billing_day=5,
            status=StudentStatus.ACTIVE,
            start_date=date(2025, 2, 1),
            pedagogical_notes="Foco em conversação para reuniões de negócios. Progrediu de A2 para B1 em 4 meses.",
            preferred_schedule="Terças e quintas, 19h",
            interests='["negócios", "viagens", "tecnologia"]',
            weekly_frequency=2,
            cpf="12345678901",
            address_city="São Paulo",
            address_state="SP",
            is_active=True,
        )
        session.add(carlos)

        maria = Student(
            tenant_id=tid,
            full_name="Maria Fernanda Costa",
            email="maria.costa@email.com",
            phone="11977772222",
            birth_date=date(1998, 11, 23),
            language=Language.ENGLISH,
            level=LanguageLevel.A2,
            contract_type=ContractType.PACKAGE,
            lesson_value=120.0,
            package_lessons=8,
            billing_day=10,
            status=StudentStatus.ACTIVE,
            start_date=date(2025, 3, 10),
            pedagogical_notes="Preparando para exame IELTS. Maior dificuldade em listening e writing.",
            preferred_schedule="Sábados, 10h",
            interests='["cultura", "literatura", "culinária"]',
            weekly_frequency=1,
            cpf="98765432100",
            address_city="São Paulo",
            address_state="SP",
            is_active=True,
        )
        session.add(maria)

        session.commit()
        session.refresh(carlos)
        session.refresh(maria)
        print(f"[OK] Aluno criado: {carlos.full_name} (id={carlos.id}) — mensalidade R$480")
        print(f"[OK] Aluna criada: {maria.full_name} (id={maria.id}) — pacote 8 aulas R$120/aula")

        # ── Invoices (entradas) ──────────────────────────────────────────────
        # Carlos: mensalidades dos últimos 3 meses pagas + mês atual pendente
        carlos_invoices = []
        for n in range(3, 0, -1):  # mês -3, -2, -1 (todos pagos)
            due, ref = months_back(n)
            paid_dt = datetime(due.year, due.month, due.day, 10, 30)
            inv = Invoice(
                tenant_id=tid,
                student_id=carlos.id,
                amount=480.0,
                description=f"Mensalidade inglês — {ref}",
                invoice_type=InvoiceType.MONTHLY,
                billing_type=BillingType.PIX,
                due_date=due,
                reference_month=ref,
                status=InvoiceStatus.PAID,
                paid_at=paid_dt,
                paid_amount=480.0,
            )
            carlos_invoices.append(inv)

        # Mês atual — pendente
        due_current = date.today().replace(day=5)
        ref_current = date.today().strftime("%Y-%m")
        inv_pending = Invoice(
            tenant_id=tid,
            student_id=carlos.id,
            amount=480.0,
            description=f"Mensalidade inglês — {ref_current}",
            invoice_type=InvoiceType.MONTHLY,
            billing_type=BillingType.PIX,
            due_date=due_current,
            reference_month=ref_current,
            status=InvoiceStatus.PENDING,
        )
        carlos_invoices.append(inv_pending)

        for inv in carlos_invoices:
            session.add(inv)

        # Maria: 2 pacotes de 8 aulas pagos (R$960 cada) + 1 pendente
        def pkg_date(months_ago: int) -> date:
            d, _ = months_back(months_ago)
            return d.replace(day=10)

        def month_label(n: int) -> str:
            MONTHS_PT = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"]
            d2, ref = months_back(n)
            return f"{MONTHS_PT[d2.month - 1]}/{d2.year}"

        pkg1 = Invoice(
            tenant_id=tid,
            student_id=maria.id,
            amount=960.0,
            description=f"Pacote 8 aulas inglês ({month_label(2)})",
            invoice_type=InvoiceType.PACKAGE,
            billing_type=BillingType.PIX,
            due_date=pkg_date(2),
            reference_month=months_back(2)[1],
            status=InvoiceStatus.PAID,
            paid_at=datetime.combine(pkg_date(2), datetime.min.time()).replace(hour=14),
            paid_amount=960.0,
        )
        pkg2 = Invoice(
            tenant_id=tid,
            student_id=maria.id,
            amount=960.0,
            description=f"Pacote 8 aulas inglês ({month_label(1)})",
            invoice_type=InvoiceType.PACKAGE,
            billing_type=BillingType.PIX,
            due_date=pkg_date(1),
            reference_month=months_back(1)[1],
            status=InvoiceStatus.PAID,
            paid_at=datetime.combine(pkg_date(1), datetime.min.time()).replace(hour=9),
            paid_amount=960.0,
        )
        pkg3 = Invoice(
            tenant_id=tid,
            student_id=maria.id,
            amount=960.0,
            description=f"Pacote 8 aulas inglês ({month_label(0)})",
            invoice_type=InvoiceType.PACKAGE,
            billing_type=BillingType.PIX,
            due_date=pkg_date(0).replace(day=10),
            reference_month=date.today().strftime("%Y-%m"),
            status=InvoiceStatus.PENDING,
        )
        for inv in [pkg1, pkg2, pkg3]:
            session.add(inv)

        session.commit()

        total_entradas = (480 * 3) + (960 * 2)
        print(f"[OK] Invoices criadas — entradas pagas: R${total_entradas:,.2f}")

        # ── Expenses (saídas) ────────────────────────────────────────────────
        today = date.today()

        def d(months_ago: int, day: int) -> date:
            month = today.month - months_ago
            year = today.year
            while month <= 0:
                month += 12
                year -= 1
            return date(year, month, min(day, 28))

        expenses = [
            # Fixos recorrentes — 3 meses
            Expense(tenant_id=tid, description="Zoom Pro — licença anual (1/12)", amount=89.90,
                    category=ExpenseCategory.UTILITIES, cost_type=CostType.FIXED,
                    expense_date=d(3, 1), notes="Plano anual dividido mensalmente"),
            Expense(tenant_id=tid, description="Zoom Pro — licença anual (1/12)", amount=89.90,
                    category=ExpenseCategory.UTILITIES, cost_type=CostType.FIXED,
                    expense_date=d(2, 1)),
            Expense(tenant_id=tid, description="Zoom Pro — licença anual (1/12)", amount=89.90,
                    category=ExpenseCategory.UTILITIES, cost_type=CostType.FIXED,
                    expense_date=d(1, 1)),

            # Internet
            Expense(tenant_id=tid, description="Internet fibra 500Mb — NET", amount=129.90,
                    category=ExpenseCategory.UTILITIES, cost_type=CostType.FIXED,
                    expense_date=d(3, 10)),
            Expense(tenant_id=tid, description="Internet fibra 500Mb — NET", amount=129.90,
                    category=ExpenseCategory.UTILITIES, cost_type=CostType.FIXED,
                    expense_date=d(2, 10)),
            Expense(tenant_id=tid, description="Internet fibra 500Mb — NET", amount=129.90,
                    category=ExpenseCategory.UTILITIES, cost_type=CostType.FIXED,
                    expense_date=d(1, 10)),

            # Material didático
            Expense(tenant_id=tid, description="Cambridge English File — livro impresso (2 alunos)", amount=210.00,
                    category=ExpenseCategory.MATERIAL, cost_type=CostType.VARIABLE,
                    expense_date=d(3, 5), notes="English File Pre-Intermediate e Intermediate"),
            Expense(tenant_id=tid, description="Canva Pro — criação de materiais", amount=54.99,
                    category=ExpenseCategory.MATERIAL, cost_type=CostType.VARIABLE,
                    expense_date=d(2, 15)),

            # Impostos
            Expense(tenant_id=tid, description="DAS MEI — competência mensal", amount=76.90,
                    category=ExpenseCategory.TAX, cost_type=CostType.FIXED,
                    expense_date=d(3, 20)),
            Expense(tenant_id=tid, description="DAS MEI — competência mensal", amount=76.90,
                    category=ExpenseCategory.TAX, cost_type=CostType.FIXED,
                    expense_date=d(2, 20)),
            Expense(tenant_id=tid, description="DAS MEI — competência mensal", amount=76.90,
                    category=ExpenseCategory.TAX, cost_type=CostType.FIXED,
                    expense_date=d(1, 20)),

            # Marketing
            Expense(tenant_id=tid, description="Google Ads — campanha captação alunos", amount=150.00,
                    category=ExpenseCategory.MARKETING, cost_type=CostType.VARIABLE,
                    expense_date=d(2, 1), notes="Campanha março — 3 leads qualificados"),

            # Outros
            Expense(tenant_id=tid, description="Headset Jabra — equipamento home office", amount=349.00,
                    category=ExpenseCategory.OTHER, cost_type=CostType.VARIABLE,
                    expense_date=d(3, 18), notes="Substituição do headset quebrado"),
            Expense(tenant_id=tid, description="Contador — honorários mensais", amount=250.00,
                    category=ExpenseCategory.SALARY, cost_type=CostType.FIXED,
                    expense_date=d(3, 5)),
            Expense(tenant_id=tid, description="Contador — honorários mensais", amount=250.00,
                    category=ExpenseCategory.SALARY, cost_type=CostType.FIXED,
                    expense_date=d(2, 5)),
            Expense(tenant_id=tid, description="Contador — honorários mensais", amount=250.00,
                    category=ExpenseCategory.SALARY, cost_type=CostType.FIXED,
                    expense_date=d(1, 5)),
        ]

        total_saidas = sum(e.amount for e in expenses)
        for exp in expenses:
            session.add(exp)
        session.commit()
        print(f"[OK] Despesas criadas: {len(expenses)} lançamentos — total R${total_saidas:,.2f}")

        # ── Disponibilidade do professor ────────────────────────────────────
        # Seg–Sex 08:00–20:00, Sáb 09:00–13:00 — permite criar aulas no demo
        # sem bloquear imediatamente com "fora da disponibilidade".
        from datetime import time as dtime
        avail_slots = []
        for weekday in range(5):  # 0=Seg … 4=Sex
            avail_slots.append(AvailabilitySlot(
                tenant_id=tid,
                teacher_id=owner.id,
                weekday=weekday,
                start_time=dtime(8, 0),
                end_time=dtime(20, 0),
            ))
        avail_slots.append(AvailabilitySlot(  # Sábado
            tenant_id=tid,
            teacher_id=owner.id,
            weekday=5,
            start_time=dtime(9, 0),
            end_time=dtime(13, 0),
        ))
        for slot in avail_slots:
            session.add(slot)
        session.commit()
        print(f"[OK] Disponibilidade criada: Seg–Sex 08h–20h, Sáb 09h–13h")

        # ── Resumo ───────────────────────────────────────────────────────────
        print()
        print("═" * 55)
        print("  SEED DEMO CONCLUÍDO")
        print("═" * 55)
        print(f"  Login:     {DEMO_EMAIL}")
        print(f"  Senha:     {DEMO_PASSWORD}")
        print(f"  Subdomain: {DEMO_SUBDOMAIN}")
        print()
        print("  Alunos:")
        print(f"    • Carlos Mendes  — mensalidade R$480/mês (B1 English)")
        print(f"    • Maria Costa    — pacote 8 aulas × R$120 (A2 English)")
        print()
        print(f"  Entradas pagas (3 meses): R${total_entradas:,.2f}")
        print(f"  Saídas lançadas:          R${total_saidas:,.2f}")
        print(f"  Resultado aprox.:         R${total_entradas - total_saidas:,.2f}")
        print("═" * 55)


if __name__ == "__main__":
    main()
