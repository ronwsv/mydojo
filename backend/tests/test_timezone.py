"""
Testes do módulo app.core.timezone.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_timezone -v
"""
import unittest
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.core.timezone import (
    SAO_PAULO,
    UTC,
    combine_sp,
    combine_sp_to_utc,
    day_end_utc,
    day_start_utc,
    format_sp,
    from_utc_naive,
    now_sp,
    now_utc,
    parse_iso_to_utc,
    to_sp,
    to_utc,
    today_sp,
)


class TimezoneBasicsTests(unittest.TestCase):
    def test_now_sp_is_aware(self):
        self.assertIsNotNone(now_sp().tzinfo)

    def test_now_utc_is_aware(self):
        self.assertIsNotNone(now_utc().tzinfo)
        self.assertEqual(now_utc().utcoffset().total_seconds(), 0)

    def test_today_sp_returns_date(self):
        self.assertIsInstance(today_sp(), date)


class ToUtcTests(unittest.TestCase):
    def test_naive_assumed_utc(self):
        dt = datetime(2026, 6, 15, 12, 0)
        result = to_utc(dt)
        self.assertEqual(result.tzinfo, UTC)
        self.assertEqual(result.hour, 12)

    def test_sp_to_utc(self):
        dt = datetime(2026, 6, 15, 9, 0, tzinfo=SAO_PAULO)
        result = to_utc(dt)
        self.assertEqual(result.hour, 12)  # 9 SP + 3 = 12 UTC

    def test_already_utc(self):
        dt = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
        result = to_utc(dt)
        self.assertEqual(result.hour, 12)


class ToSpTests(unittest.TestCase):
    def test_utc_to_sp(self):
        dt = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)
        result = to_sp(dt)
        self.assertEqual(result.hour, 9)  # 12 UTC - 3 = 9 SP

    def test_naive_assumed_utc(self):
        dt = datetime(2026, 6, 15, 12, 0)
        result = to_sp(dt)
        self.assertEqual(result.hour, 9)


class CombineSpTests(unittest.TestCase):
    """Sanity para o bug clássico: criar evento com horário >= 21h SP
    NÃO deve escorregar pro dia anterior."""

    def test_morning(self):
        sp = combine_sp(date(2026, 6, 15), time(9, 0))
        self.assertEqual(sp.year, 2026)
        self.assertEqual(sp.month, 6)
        self.assertEqual(sp.day, 15)
        self.assertEqual(sp.hour, 9)
        self.assertEqual(sp.tzinfo, SAO_PAULO)

    def test_late_night_keeps_civil_date(self):
        """23:00 SP de segunda 15/06 deve continuar segunda 15/06 SP
        (apesar de virar terça 02:00 UTC)."""
        sp = combine_sp(date(2026, 6, 15), time(23, 0))
        self.assertEqual(sp.day, 15)
        self.assertEqual(sp.hour, 23)

        utc = combine_sp_to_utc(date(2026, 6, 15), time(23, 0))
        self.assertEqual(utc.day, 16)  # confirmação: virou outro dia em UTC
        self.assertEqual(utc.hour, 2)

        # Round-trip: UTC volta pra SP preserva o dia civil escolhido
        sp_back = to_sp(utc)
        self.assertEqual(sp_back.day, 15)
        self.assertEqual(sp_back.hour, 23)


class FromUtcNaiveTests(unittest.TestCase):
    def test_round_trip(self):
        # 18h UTC = 15h SP
        utc_naive = datetime(2026, 6, 15, 18, 0)
        sp_aware = from_utc_naive(utc_naive)
        self.assertEqual(sp_aware.hour, 15)
        self.assertEqual(sp_aware.tzinfo, SAO_PAULO)


class DayBoundsTests(unittest.TestCase):
    """`day_start_utc`/`day_end_utc` substituem `datetime.combine(d, min/max.time)`
    em filtros de janela. Bug clássico: combine ingênuo perde 3h SP do início
    do dia (00:00–03:00 SP = 03:00–06:00 UTC do mesmo dia civil)."""

    def test_day_start_is_3h_later_in_utc(self):
        # Dia 15/06 SP começa em 03:00 UTC do mesmo dia civil
        d = date(2026, 6, 15)
        start = day_start_utc(d)
        self.assertEqual(start.year, 2026)
        self.assertEqual(start.month, 6)
        self.assertEqual(start.day, 15)
        self.assertEqual(start.hour, 3)  # 00:00 SP = 03:00 UTC
        self.assertEqual(start.minute, 0)
        self.assertIsNone(start.tzinfo)  # naive

    def test_day_end_crosses_midnight_utc(self):
        # 23:59:59.999999 SP = 02:59:59.999999 UTC do DIA SEGUINTE
        d = date(2026, 6, 15)
        end = day_end_utc(d)
        self.assertEqual(end.day, 16)  # cruza meia-noite UTC
        self.assertEqual(end.hour, 2)
        self.assertEqual(end.minute, 59)
        self.assertIsNone(end.tzinfo)

    def test_naive_vs_old_combine_recovers_lost_3h(self):
        """Demonstra o bug que o helper corrige."""
        d = date(2026, 6, 15)
        # Comportamento antigo (bugado): naive interpretado como UTC
        old_bound = datetime.combine(d, time.min)  # 2026-06-15 00:00 UTC
        # Comportamento novo: bound real do dia SP em UTC
        new_bound = day_start_utc(d)               # 2026-06-15 03:00 UTC
        # Diferença = 3h. As 3h primeiras do dia SP estavam fora do filtro.
        self.assertEqual((new_bound - old_bound).total_seconds(), 3 * 3600)


class FormatSpTests(unittest.TestCase):
    """`format_sp` deve converter datetime para SP antes do strftime —
    sem isso, valores naive do banco aparecem 3h adiantados pro user."""

    def test_utc_naive_from_db(self):
        # 18:00 UTC == 15:00 SP
        dt = datetime(2026, 6, 15, 18, 0)
        self.assertEqual(format_sp(dt, "%d/%m %H:%M"), "15/06 15:00")

    def test_utc_aware(self):
        dt = datetime(2026, 6, 15, 18, 0, tzinfo=UTC)
        self.assertEqual(format_sp(dt, "%d/%m %H:%M"), "15/06 15:00")

    def test_sp_aware_passthrough(self):
        dt = datetime(2026, 6, 15, 23, 0, tzinfo=SAO_PAULO)
        self.assertEqual(format_sp(dt, "%d/%m %H:%M"), "15/06 23:00")

    def test_default_format(self):
        dt = datetime(2026, 6, 15, 18, 0)
        self.assertEqual(format_sp(dt), "15/06/2026 às 15:00")


class ParseIsoToUtcTests(unittest.TestCase):
    def test_with_explicit_offset(self):
        # Frontend envia ISO com offset SP
        result = parse_iso_to_utc("2026-06-15T09:00:00-03:00")
        self.assertEqual(result.hour, 12)  # convertido pra UTC
        self.assertEqual(result.tzinfo, UTC)

    def test_naive_assumed_sp(self):
        # Sem offset, assume SP (fuso operacional do app)
        result = parse_iso_to_utc("2026-06-15T09:00:00")
        self.assertEqual(result.hour, 12)


if __name__ == "__main__":
    unittest.main()
