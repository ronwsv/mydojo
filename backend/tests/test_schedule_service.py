"""
Testes do schedule_service — detecção de conflitos e geração de recorrências.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_schedule_service -v
"""

import unittest
from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, SQLModel, create_engine

from app.models.schedule import AvailabilitySlot, Lesson, LessonStatus, LessonType, TimeBlock, Weekday
from app.models.student import ContractType, Student, StudentStatus
from app.models.tenant import Tenant
from app.models.user import User, UserRole
from app.schemas.schedule import RecurringLessonCreate
from app.services.schedule_service import (
    ConflictError,
    ScheduleError,
    build_recurring_datetimes,
    check_conflicts,
    lesson_end,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    import app.models.financial  # noqa: F401
    import app.models.schedule   # noqa: F401
    import app.models.student    # noqa: F401
    import app.models.tenant     # noqa: F401
    import app.models.user       # noqa: F401
    SQLModel.metadata.create_all(engine)
    return engine


def _seed(session: Session, with_full_availability: bool = True) -> tuple[Tenant, User, Student]:
    tenant = Tenant(name="Escola Teste", subdomain="teste", contact_email="escola@teste.com")
    session.add(tenant)
    session.flush()

    teacher = User(
        tenant_id=tenant.id,
        full_name="Professor Teste",
        email="prof@teste.com",
        hashed_password="x",
        role=UserRole.TEACHER,
    )
    session.add(teacher)

    student = Student(
        tenant_id=tenant.id,
        full_name="Aluno Teste",
        phone="11999999999",
        status=StudentStatus.ACTIVE,
        contract_type=ContractType.MONTHLY,
    )
    session.add(student)
    session.commit()
    session.refresh(tenant)
    session.refresh(teacher)
    session.refresh(student)

    if with_full_availability:
        # Cobertura semanal completa pra testes legados (que validam
        # sobreposição com aulas/bloqueios) não baterem no gate novo
        # de "aula precisa estar dentro de slot ativo". Testes que querem
        # validar comportamento sem slot chamam _seed(session, with_full_availability=False).
        for wd in range(7):
            session.add(AvailabilitySlot(
                tenant_id=tenant.id,
                teacher_id=teacher.id,
                weekday=wd,
                start_time=time(0, 0),
                end_time=time(23, 59),
                is_active=True,
            ))
        session.commit()
    return tenant, teacher, student


def _lesson(session: Session, tenant_id: int, teacher_id: int, student_id: int,
            scheduled_at: datetime, duration: int = 60,
            status: LessonStatus = LessonStatus.SCHEDULED) -> Lesson:
    lesson = Lesson(
        tenant_id=tenant_id,
        teacher_id=teacher_id,
        student_id=student_id,
        lesson_type=LessonType.PRESENTIAL,
        scheduled_at=scheduled_at,
        duration_minutes=duration,
        status=status,
    )
    session.add(lesson)
    session.commit()
    session.refresh(lesson)
    return lesson


# ---------------------------------------------------------------------------
# Testes puros (sem DB)
# ---------------------------------------------------------------------------

class TestLessonEnd(unittest.TestCase):

    def test_adds_duration(self):
        start = datetime(2025, 6, 10, 14, 0)
        end = lesson_end(start, 60)
        self.assertEqual(end, datetime(2025, 6, 10, 15, 0))

    def test_zero_duration(self):
        start = datetime(2025, 6, 10, 14, 0)
        end = lesson_end(start, 0)
        self.assertEqual(end, start)

    def test_crosses_midnight(self):
        start = datetime(2025, 6, 10, 23, 30)
        end = lesson_end(start, 90)
        self.assertEqual(end, datetime(2025, 6, 11, 1, 0))


class TestBuildRecurringDatetimesWeekly(unittest.TestCase):
    """Modo weeks: first_lesson_at + N semanas."""

    # Usa data futura para não acionar o validator de "24h no passado"
    _BASE = datetime.now() + timedelta(days=2)
    _BASE = _BASE.replace(hour=9, minute=0, second=0, microsecond=0)

    def _body(self, first_at: datetime, weeks: int) -> RecurringLessonCreate:
        return RecurringLessonCreate(
            student_id=1,
            teacher_id=1,
            lesson_type="presential",
            duration_minutes=60,
            first_lesson_at=first_at,
            weeks=weeks,
        )

    def test_single_week(self):
        dts = build_recurring_datetimes(self._body(self._BASE, 1))
        self.assertEqual(len(dts), 1)

    def test_four_weeks(self):
        dts = build_recurring_datetimes(self._body(self._BASE, 4))
        self.assertEqual(len(dts), 4)
        self.assertEqual(dts[-1], self._BASE.replace(second=0, microsecond=0) + timedelta(weeks=3))

    def test_result_is_sorted(self):
        dts = build_recurring_datetimes(self._body(self._BASE, 3))
        self.assertEqual(dts, sorted(dts))

    def test_deduplication(self):
        body = RecurringLessonCreate(
            student_id=1, teacher_id=1, lesson_type="presential",
            duration_minutes=60, first_lesson_at=self._BASE, weeks=1,
        )
        dts = build_recurring_datetimes(body)
        self.assertEqual(len(dts), len(set(dts)))


class TestBuildRecurringDatetimesWeekday(unittest.TestCase):
    """Modo weekdays: dias da semana + start_date + end_date."""

    def _body(self, start: date, end: date, weekdays: list[Weekday],
              start_time: time = time(9, 0),
              max_occurrences: int | None = None) -> RecurringLessonCreate:
        return RecurringLessonCreate(
            student_id=1,
            teacher_id=1,
            lesson_type="presential",
            duration_minutes=60,
            start_date=start,
            end_date=end,
            weekdays=weekdays,
            start_time=start_time,
            max_occurrences=max_occurrences,
        )

    def test_mondays_in_week(self):
        # Semana 2025-06-02 (segunda) a 2025-06-08 (domingo)
        start = date(2025, 6, 2)
        end = date(2025, 6, 8)
        dts = build_recurring_datetimes(self._body(start, end, [Weekday.MONDAY]))
        self.assertEqual(len(dts), 1)
        self.assertEqual(dts[0].date(), date(2025, 6, 2))

    def test_mon_wed_fri_in_week(self):
        start = date(2025, 6, 2)
        end = date(2025, 6, 8)
        dts = build_recurring_datetimes(self._body(start, end, [Weekday.MONDAY, Weekday.WEDNESDAY, Weekday.FRIDAY]))
        self.assertEqual(len(dts), 3)

    def test_max_occurrences_limits_results(self):
        start = date(2025, 6, 2)
        end = date(2025, 6, 30)
        dts = build_recurring_datetimes(self._body(start, end, [Weekday.MONDAY], max_occurrences=2))
        self.assertEqual(len(dts), 2)

    def test_empty_when_no_matching_weekday(self):
        # Apenas domingo (6), mas só temos seg-sex
        start = date(2025, 6, 2)
        end = date(2025, 6, 6)
        dts = build_recurring_datetimes(self._body(start, end, [Weekday.SUNDAY]))
        self.assertEqual(len(dts), 0)

    def test_start_time_applied(self):
        """start_time é interpretado em SP — backend converte para UTC naive.
        14:30 SP (UTC-3) == 17:30 UTC."""
        start = date(2025, 6, 2)
        end = date(2025, 6, 2)
        t = time(14, 30)
        dts = build_recurring_datetimes(self._body(start, end, [Weekday.MONDAY], start_time=t))
        # Saída em UTC naive; volta pra SP usando from_utc_naive deve dar a hora original.
        from app.core.timezone import from_utc_naive
        self.assertEqual(from_utc_naive(dts[0]).time(), t)
        self.assertEqual(dts[0].time(), time(17, 30))  # 14:30 SP + 3h = 17:30 UTC


# ---------------------------------------------------------------------------
# Testes com banco in-memory
# ---------------------------------------------------------------------------

class TestCheckConflicts(unittest.TestCase):

    def setUp(self):
        self.engine = _engine()
        self.session = Session(self.engine)
        self.tenant, self.teacher, self.student = _seed(self.session)

    def tearDown(self):
        self.session.close()

    def test_no_conflict_when_schedule_empty(self):
        # Não deve lançar nada
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=datetime(2025, 6, 10, 9, 0),
            duration_minutes=60,
            session=self.session,
        )

    def test_exact_overlap_raises(self):
        at = datetime(2025, 6, 10, 9, 0)
        _lesson(self.session, self.tenant.id, self.teacher.id, self.student.id, at, 60)
        with self.assertRaises(ConflictError):
            check_conflicts(
                teacher_id=self.teacher.id,
                tenant_id=self.tenant.id,
                scheduled_at=at,
                duration_minutes=60,
                session=self.session,
            )

    def test_partial_overlap_at_start_raises(self):
        # Aula existente: 9:00–10:00 | Nova: 9:30–10:30
        at = datetime(2025, 6, 10, 9, 0)
        _lesson(self.session, self.tenant.id, self.teacher.id, self.student.id, at, 60)
        with self.assertRaises(ConflictError):
            check_conflicts(
                teacher_id=self.teacher.id,
                tenant_id=self.tenant.id,
                scheduled_at=datetime(2025, 6, 10, 9, 30),
                duration_minutes=60,
                session=self.session,
            )

    def test_partial_overlap_at_end_raises(self):
        # Aula existente: 9:00–10:00 | Nova: 8:30–9:30
        at = datetime(2025, 6, 10, 9, 0)
        _lesson(self.session, self.tenant.id, self.teacher.id, self.student.id, at, 60)
        with self.assertRaises(ConflictError):
            check_conflicts(
                teacher_id=self.teacher.id,
                tenant_id=self.tenant.id,
                scheduled_at=datetime(2025, 6, 10, 8, 30),
                duration_minutes=60,
                session=self.session,
            )

    def test_adjacent_lesson_no_conflict(self):
        # Aula existente: 9:00–10:00 | Nova: 10:00–11:00 — adjacentes, sem sobreposição
        at = datetime(2025, 6, 10, 9, 0)
        _lesson(self.session, self.tenant.id, self.teacher.id, self.student.id, at, 60)
        # Não deve lançar
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=datetime(2025, 6, 10, 10, 0),
            duration_minutes=60,
            session=self.session,
        )

    def test_cancelled_lesson_not_a_conflict(self):
        at = datetime(2025, 6, 10, 9, 0)
        _lesson(self.session, self.tenant.id, self.teacher.id, self.student.id, at, 60,
                status=LessonStatus.CANCELLED)
        # Aula cancelada não deve gerar conflito
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=at,
            duration_minutes=60,
            session=self.session,
        )

    def test_exclude_lesson_id_no_conflict_with_itself(self):
        at = datetime(2025, 6, 10, 9, 0)
        lesson = _lesson(self.session, self.tenant.id, self.teacher.id, self.student.id, at, 60)
        # Ao editar a mesma aula, não deve conflitar consigo mesma
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=at,
            duration_minutes=60,
            session=self.session,
            exclude_lesson_id=lesson.id,
        )

    def test_time_block_conflict_raises(self):
        block = TimeBlock(
            tenant_id=self.tenant.id,
            teacher_id=self.teacher.id,
            starts_at=datetime(2025, 6, 10, 8, 0),
            ends_at=datetime(2025, 6, 10, 12, 0),
            reason="Reunião",
        )
        self.session.add(block)
        self.session.commit()

        with self.assertRaises(ConflictError):
            check_conflicts(
                teacher_id=self.teacher.id,
                tenant_id=self.tenant.id,
                scheduled_at=datetime(2025, 6, 10, 9, 0),
                duration_minutes=60,
                session=self.session,
            )

    def test_different_teacher_no_conflict(self):
        # Outro professor com aula no mesmo horário — sem conflito para o nosso teacher
        other = User(
            tenant_id=self.tenant.id,
            full_name="Outro Professor",
            email="outro@teste.com",
            hashed_password="x",
            role=UserRole.TEACHER,
        )
        self.session.add(other)
        self.session.commit()
        self.session.refresh(other)

        at = datetime(2025, 6, 10, 9, 0)
        _lesson(self.session, self.tenant.id, other.id, self.student.id, at, 60)

        # Não deve lançar para self.teacher
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=at,
            duration_minutes=60,
            session=self.session,
        )


# ---------------------------------------------------------------------------
# Regras de Capacidade (cruzamento Disponibilidade × Agenda)
# ---------------------------------------------------------------------------

class TestCapacityRules(unittest.TestCase):
    """Cobre a regra de negócio: capacidade = slots cadastrados, ocupação =
    slots com aula vinculada, nada vem de business_hours."""

    def setUp(self):
        self.engine = _engine()
        self.session = Session(self.engine, autoflush=False, expire_on_commit=False)
        # Sem auto-availability — criamos exatamente o cenário do teste.
        self.tenant, self.teacher, self.student = _seed(self.session, with_full_availability=False)

    def tearDown(self):
        self.session.close()

    def _slot(self, weekday: int, start: time, end: time):
        slot = AvailabilitySlot(
            tenant_id=self.tenant.id,
            teacher_id=self.teacher.id,
            weekday=weekday,
            start_time=start,
            end_time=end,
            is_active=True,
        )
        self.session.add(slot)
        self.session.commit()
        return slot

    def test_create_lesson_outside_slot_returns_conflict(self):
        """Sem slot cadastrado → check_conflicts deve lançar ConflictError."""
        # Não há nenhum slot. Tentar marcar aula seg 09:00 deve falhar com gate novo.
        with self.assertRaises(ConflictError) as ctx:
            check_conflicts(
                teacher_id=self.teacher.id,
                tenant_id=self.tenant.id,
                scheduled_at=datetime(2025, 6, 9, 12, 0),  # seg 12h UTC = 09h SP
                duration_minutes=60,
                session=self.session,
            )
        # Professor sem NENHUM slot: a mensagem diz isso (e não "conflito").
        self.assertIn("nenhum horário de disponibilidade cadastrado", str(ctx.exception))
        self.assertEqual(ctx.exception.reason, "availability")

    def test_lesson_outside_existing_grid_names_day_and_time(self):
        """Com slot em outro horário → mensagem diz o dia/hora (em SP) fora da grade."""
        self._slot(weekday=0, start=time(14, 0), end=time(18, 0))
        with self.assertRaises(ConflictError) as ctx:
            check_conflicts(
                teacher_id=self.teacher.id,
                tenant_id=self.tenant.id,
                scheduled_at=datetime(2025, 6, 9, 12, 0),  # seg 09h SP
                duration_minutes=60,
                session=self.session,
            )
        self.assertIn("segunda das 09:00 às 10:00", str(ctx.exception))
        self.assertIn("fora da disponibilidade", str(ctx.exception))

    def test_create_lesson_inside_slot_succeeds(self):
        # Slot seg 08-18 SP. Aula seg 09h SP = 12h UTC. Deve passar.
        self._slot(weekday=0, start=time(8, 0), end=time(18, 0))
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=datetime(2025, 6, 9, 12, 0),  # 09h SP
            duration_minutes=60,
            session=self.session,
        )

    def test_lesson_at_night_sp_respects_timezone(self):
        """Slot seg 22-23 SP. Aula seg 22h SP = ter 01h UTC.
        Antes do fix, o gate procurava em terça e rejeitava o slot da segunda.
        """
        self._slot(weekday=0, start=time(22, 0), end=time(23, 0))
        # 2025-06-09 22:00 SP = 2025-06-10 01:00 UTC. scheduled_at é UTC naive.
        check_conflicts(
            teacher_id=self.teacher.id,
            tenant_id=self.tenant.id,
            scheduled_at=datetime(2025, 6, 10, 1, 0),
            duration_minutes=60,
            session=self.session,
        )

    def test_compute_capacity_matches_slots(self):
        """6 slots × 1 segunda no período → capacity=6 mesmo sem aulas."""
        from app.services.schedule_service import compute_capacity
        for h in (8, 11, 13, 17, 19, 20):
            self._slot(weekday=0, start=time(h, 0), end=time(h + 1, 0))
        # Período de uma semana cobrindo segunda 09/06/2025
        results = compute_capacity(
            teacher_ids=[self.teacher.id],
            teacher_names={self.teacher.id: "Prof"},
            tenant_id=self.tenant.id,
            from_date=date(2025, 6, 9),
            to_date=date(2025, 6, 15),
            slot_minutes=60,
            session=self.session,
        )
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["capacity_total"], 6)
        self.assertEqual(results[0]["occupied"], 0)
        self.assertEqual(results[0]["available"], 6)

    def test_compute_capacity_subtracts_occupied(self):
        """5 das 6 horas têm aula → occupied=5, available=1."""
        from app.services.schedule_service import compute_capacity
        for h in (8, 11, 13, 17, 19, 20):
            self._slot(weekday=0, start=time(h, 0), end=time(h + 1, 0))
        # Aula em 5 dos 6 slots: 08, 11, 13, 17, 20 SP — convertido pra UTC (+3h)
        # NOTA: como _slot_covers já bloqueia, criamos lessons diretamente sem
        # check_conflicts; o teste foca em compute_capacity, não no gate.
        for h_sp in (8, 11, 13, 17, 20):
            self.session.add(Lesson(
                tenant_id=self.tenant.id,
                teacher_id=self.teacher.id,
                student_id=self.student.id,
                lesson_type=LessonType.PRESENTIAL,
                scheduled_at=datetime(2025, 6, 9, h_sp + 3, 0),  # SP+3 = UTC
                duration_minutes=60,
                status=LessonStatus.SCHEDULED,
            ))
        self.session.commit()

        results = compute_capacity(
            teacher_ids=[self.teacher.id],
            teacher_names={self.teacher.id: "Prof"},
            tenant_id=self.tenant.id,
            from_date=date(2025, 6, 9),
            to_date=date(2025, 6, 15),
            slot_minutes=60,
            session=self.session,
        )
        self.assertEqual(results[0]["capacity_total"], 6)
        self.assertEqual(results[0]["occupied"], 5)
        self.assertEqual(results[0]["available"], 1)
        # taxa = 5/6 ≈ 0.83
        self.assertAlmostEqual(results[0]["occupation_rate"], 0.8333, places=3)

    def test_compute_capacity_does_not_use_business_hours(self):
        """Regra de negócio: business_hours da escola NÃO deve inflar capacidade.

        Se a escola opera 08-20 mas o professor só cadastra 1 slot,
        capacidade tem que ser 1 — não 12.
        """
        from app.services.schedule_service import compute_capacity
        # Tenant tem business_hours simulado em texto (não usado pelo backend,
        # mas confirmamos que não vaza pra cá).
        self.tenant.business_hours = '[{"weekday":0,"open":"08:00","close":"20:00"}]'
        self.session.add(self.tenant)
        # Só 1 slot do professor: seg 09h.
        self._slot(weekday=0, start=time(9, 0), end=time(10, 0))
        self.session.commit()

        results = compute_capacity(
            teacher_ids=[self.teacher.id],
            teacher_names={self.teacher.id: "Prof"},
            tenant_id=self.tenant.id,
            from_date=date(2025, 6, 9),
            to_date=date(2025, 6, 15),
            slot_minutes=60,
            session=self.session,
        )
        # Capacidade = 1 (não 12). Garante que ninguém vai usar business_hours
        # como base de cap no futuro.
        self.assertEqual(results[0]["capacity_total"], 1)


if __name__ == "__main__":
    unittest.main()
