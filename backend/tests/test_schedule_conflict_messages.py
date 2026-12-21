"""Mensagens da agenda que o professor consegue corrigir sozinho.

Antes, a recorrência dizia "todos os horários têm conflito" (com datas em
UTC) mesmo quando o problema era o professor não ter disponibilidade
cadastrada. Estes testes não usam banco: o nome do professor e a existência
de horários são simulados.
"""

import unittest
from datetime import datetime
from unittest.mock import patch

from app.services import schedule_service as svc
from app.services.schedule_service import ConflictError

# 20/11/2026 é sexta. 22:00 UTC = 19:00 em Brasília (UTC-3).
FRI_19H_SP = datetime(2026, 11, 20, 22, 0)
FRI_19H_SP_NEXT = datetime(2026, 11, 27, 22, 0)
MON_08H_SP = datetime(2026, 11, 23, 11, 0)


def _avail(dt):
    return (dt, ConflictError("x", reason="availability"))


class AvailabilityMessageTest(unittest.TestCase):
    def test_sem_nenhum_horario_cadastrado(self):
        with patch.object(svc, "_teacher_name", return_value="Dennis"), \
             patch.object(svc, "_has_active_slots", return_value=False):
            msg = svc.availability_message(7, 2, FRI_19H_SP, 60, session=None)
        self.assertIn("Dennis ainda não tem nenhum horário de disponibilidade cadastrado", msg)

    def test_fora_da_grade_mostra_dia_e_hora_de_brasilia(self):
        with patch.object(svc, "_teacher_name", return_value="Dennis"), \
             patch.object(svc, "_has_active_slots", return_value=True):
            msg = svc.availability_message(7, 2, FRI_19H_SP, 60, session=None)
        self.assertIn("sexta das 19:00 às 20:00", msg)
        self.assertIn("fora da disponibilidade cadastrada de Dennis", msg)


class NothingCreatedErrorTest(unittest.TestCase):
    def test_sem_disponibilidade_nao_fala_em_conflito(self):
        with patch.object(svc, "_teacher_name", return_value="Dennis"), \
             patch.object(svc, "_has_active_slots", return_value=False):
            err = svc._nothing_created_error([_avail(FRI_19H_SP), _avail(FRI_19H_SP_NEXT)], 7, 2, None)
        self.assertEqual(err.reason, "availability")
        self.assertEqual(err.status_code, 409)
        self.assertNotIn("conflito", err.message.lower())
        self.assertIn("nenhum horário de disponibilidade cadastrado", err.message)

    def test_fora_da_grade_lista_horarios_unicos(self):
        with patch.object(svc, "_teacher_name", return_value="Dennis"), \
             patch.object(svc, "_has_active_slots", return_value=True):
            err = svc._nothing_created_error(
                [_avail(FRI_19H_SP), _avail(FRI_19H_SP_NEXT), _avail(MON_08H_SP)], 7, 2, None,
            )
        # Segunda vem antes de sexta; sexta 19h aparece uma vez só.
        self.assertIn("segunda às 08:00, sexta às 19:00 estão fora da disponibilidade", err.message)

    def test_motivos_misturados(self):
        skipped = [
            (FRI_19H_SP, ConflictError("x", reason="lesson")),
            _avail(MON_08H_SP),
            (FRI_19H_SP_NEXT, ConflictError("x", reason="lesson")),
        ]
        err = svc._nothing_created_error(skipped, 7, 2, None)
        self.assertIn("Motivos: 2 em que o professor já tem aula; 1 fora da disponibilidade", err.message)
        self.assertIn("1 fora da disponibilidade do professor", err.message)
        self.assertIn("20/11/2026 19:00", err.message)  # horário de Brasília, não UTC
        self.assertEqual(err.reason, "lesson")


class SkipEntryTest(unittest.TestCase):
    def test_data_em_brasilia_com_motivo(self):
        entry = svc._skip_entry(FRI_19H_SP, ConflictError("x", reason="block"))
        self.assertEqual(entry, "20/11/2026 19:00 — o professor tem um bloqueio nesse horário")

    def test_motivo_desconhecido_usa_mensagem(self):
        entry = svc._skip_entry(FRI_19H_SP, ConflictError("Algo diferente."))
        self.assertEqual(entry, "20/11/2026 19:00 — Algo diferente")


if __name__ == "__main__":
    unittest.main()
