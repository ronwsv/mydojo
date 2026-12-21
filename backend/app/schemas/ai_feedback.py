"""
Schemas do Módulo 11 — IA para Feedbacks Pós-Aula.
"""

from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Feedback de aula
# ---------------------------------------------------------------------------

class LessonFeedbackRequest(BaseModel):
    """
    Gera feedback para o aluno baseado nas notas do professor sobre a aula.
    Se `save_as_note` for True, o feedback gerado é salvo como StudentNote automaticamente.
    """
    save_as_note: bool = Field(
        default=False,
        description="Se True, salva o feedback gerado como nota do aluno.",
    )


class LessonFeedbackResponse(BaseModel):
    lesson_id: int
    student_id: int
    feedback: str                        # Markdown com as 4 seções
    saved_note_id: Optional[int] = None  # ID da nota criada, se save_as_note=True
    model_used: str
    simulated: bool = False              # True se API key não configurada


# ---------------------------------------------------------------------------
# Resumo de progresso
# ---------------------------------------------------------------------------

class ProgressSummaryRequest(BaseModel):
    """
    Gera resumo de progresso com base nas notas das últimas N aulas.
    """
    last_n_notes: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Número de notas mais recentes a considerar (1–50).",
    )
    save_as_note: bool = Field(
        default=False,
        description="Se True, salva o resumo como nota do aluno.",
    )


class ProgressSummaryResponse(BaseModel):
    student_id: int
    summary: str
    notes_analyzed: int
    period_label: str
    saved_note_id: Optional[int] = None
    model_used: str
    simulated: bool = False


# ---------------------------------------------------------------------------
# Sugestão de próxima aula
# ---------------------------------------------------------------------------

class NextLessonSuggestionResponse(BaseModel):
    student_id: int
    suggestion: str
    model_used: str
    simulated: bool = False


# ---------------------------------------------------------------------------
# Análises NVIDIA — Risco de evasão e Health Score
# ---------------------------------------------------------------------------

class EvasionRiskResponse(BaseModel):
    student_id: int
    score: int
    level: str  # "baixo", "médio", "alto", "simulado"
    factors: list[str]
    recommendation: str
    model_used: str
    simulated: bool = False


class HealthScoreResponse(BaseModel):
    student_id: int
    score: int
    level: str  # "baixo", "médio", "alto", "simulado"
    highlights: list[str]
    alerts: list[str]
    model_used: str
    simulated: bool = False
