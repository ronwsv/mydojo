"""Enumerações compartilhadas para encerramento de vínculo (aluno/contrato/cobrança).

Mantidas em módulo próprio porque são usadas em mais de um modelo/serviço
e categorizam motivos para análise de churn em relatórios futuros.
"""

from enum import Enum


class TerminationReason(str, Enum):
    """Categoria do motivo de cancelamento de aluno/contrato/cobrança."""

    INADIMPLENCIA  = "inadimplencia"
    ALUNO_DESISTIU = "aluno_desistiu"
    MUDANCA_PLANO  = "mudanca_plano"
    ERRO_CADASTRO  = "erro_cadastro"
    OUTRO          = "outro"


# Labels human-readable em PT-BR, para exibição em relatórios e logs.
TERMINATION_REASON_LABELS: dict[TerminationReason, str] = {
    TerminationReason.INADIMPLENCIA:  "Inadimplência",
    TerminationReason.ALUNO_DESISTIU: "Aluno desistiu",
    TerminationReason.MUDANCA_PLANO:  "Mudança de plano",
    TerminationReason.ERRO_CADASTRO:  "Erro de cadastro",
    TerminationReason.OUTRO:          "Outro",
}
