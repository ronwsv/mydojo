"""
Garante que o horário do lembrete de aula sai em São Paulo, não UTC.

Cenário canônico: aula às 14:00 SP no dia 18/06/2026 é armazenada como
17:00 UTC naive no banco (Lesson.scheduled_at). O texto enviado pro aluno
TEM que conter "14:00", não "17:00".

Cobre os 3 canais (email, WhatsApp, função canônica). Sem mocks de
SendGrid/WAHA — só captura o texto formatado e checa o conteúdo.

Roda com:
  docker exec bizcore_backend python -m unittest tests.test_lesson_reminder_timezone -v
"""

import unittest
from datetime import date, datetime, time, timezone
from unittest.mock import patch

from app.core.timezone import combine_sp_to_utc, format_sp
from app.services.notifications import _render_lesson_reminder
from app.services.waha import WahaService


class LessonReminderTimezoneTest(unittest.TestCase):
    def setUp(self):
        # 14:00 SP em 18/06/2026 → 17:00 UTC. Convertemos para naive
        # porque é assim que o banco armazena Lesson.scheduled_at.
        sp_dt = combine_sp_to_utc(date(2026, 6, 18), time(14, 0))
        self.lesson_dt_utc_naive: datetime = sp_dt.replace(tzinfo=None)
        # Sanidade: garantir que a fixture realmente é 17:00 UTC.
        self.assertEqual(self.lesson_dt_utc_naive.hour, 17)

    def test_email_template_shows_sp_time(self):
        html = _render_lesson_reminder(
            student_name="Maria",
            lesson_dt=self.lesson_dt_utc_naive,
            duration_minutes=60,
            lesson_type="online",
            online_link=None,
            tenant_name="Escola X",
        )
        self.assertIn("14:00", html)
        # 17:00 é o equivalente UTC — se aparecer, significa que algum dia
        # alguém trocou format_sp por strftime direto. Bug clássico.
        self.assertNotIn("17:00", html)
        self.assertIn("18/06/2026", html)

    def test_whatsapp_text_shows_sp_time(self):
        # Mocka só o transporte (_send) — a formatação roda real.
        with patch.object(WahaService, "_send", return_value=(True, None)) as mock_send:
            svc = WahaService()
            svc.send_lesson_reminder(
                to="5511999999999",
                student_name="Maria",
                lesson_dt=self.lesson_dt_utc_naive,
                duration_minutes=60,
                lesson_type="Online",
                tenant_name="Escola X",
            )
            self.assertTrue(mock_send.called)
            # _send(to, text) — argumento [1] é o corpo
            text = mock_send.call_args[0][1]
            self.assertIn("14:00", text)
            self.assertNotIn("17:00", text)
            self.assertIn("18/06/2026", text)

    def test_format_sp_idempotent_naive_vs_aware(self):
        # format_sp deve produzir o mesmo HH:MM pra UTC naive e UTC aware.
        # Se essa invariante quebrar, o dashboard pode mostrar um horário
        # e o email outro — confunde o aluno.
        aware = self.lesson_dt_utc_naive.replace(tzinfo=timezone.utc)
        self.assertEqual(
            format_sp(self.lesson_dt_utc_naive, "%H:%M"),
            format_sp(aware, "%H:%M"),
        )
        self.assertEqual(format_sp(self.lesson_dt_utc_naive, "%H:%M"), "14:00")


if __name__ == "__main__":
    unittest.main()
