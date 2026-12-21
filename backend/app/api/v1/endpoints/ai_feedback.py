"""
Módulo 11 — IA para Feedbacks Pós-Aula

Endpoints:
  POST /ai/lessons/{lesson_id}/feedback         → feedback para o aluno (baseado nas notas do professor)
  POST /ai/students/{student_id}/progress-summary → resumo de progresso do aluno
  POST /ai/students/{student_id}/next-lesson      → sugestão de roteiro para próxima aula

Regras de acesso:
  - OWNER/ADMIN: acesso a todos os endpoints e a qualquer aluno/aula do tenant
  - TEACHER: acesso apenas a aulas e alunos vinculados às próprias aulas
  - A aula precisa ter status COMPLETED e notas do professor para gerar feedback
  - Modo simulado ativo automaticamente se ANTHROPIC_API_KEY não configurada
"""

import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.core.config import settings
from app.core.timezone import today_sp
from app.models.schedule import Lesson, LessonStatus
from app.models.student import Student, StudentNote
from app.models.user import UserRole
from app.models.contract import Contract
from app.schemas.ai_feedback import (
    EvasionRiskResponse,
    HealthScoreResponse,
    LessonFeedbackRequest,
    LessonFeedbackResponse,
    NextLessonSuggestionResponse,
    ProgressSummaryRequest,
    ProgressSummaryResponse,
)
from app.services.ai_feedback import ai_feedback_service
from app.services import nvidia_ai_service

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_lesson_or_404(lesson_id: int, tenant_id: int, session) -> Lesson:
    lesson = session.exec(
        select(Lesson).where(
            Lesson.id == lesson_id,
            Lesson.tenant_id == tenant_id,
        )
    ).first()
    if not lesson:
        raise HTTPException(status_code=404, detail="Aula não encontrada.")
    return lesson


def _get_student_or_404(student_id: int, tenant_id: int, session) -> Student:
    student = session.exec(
        select(Student).where(
            Student.id == student_id,
            Student.tenant_id == tenant_id,
            Student.is_active == True,
        )
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Aluno não encontrado.")
    return student


def _require_lesson_access(current_user, lesson: Lesson) -> None:
    """TEACHER só acessa aulas próprias."""
    if current_user.role == UserRole.TEACHER and lesson.teacher_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")


def _require_owner_or_admin(current_user) -> None:
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN podem executar esta ação.",
        )


def _save_note(tenant_id: int, student_id: int, created_by: int, content: str, session) -> int:
    note = StudentNote(
        tenant_id=tenant_id,
        student_id=student_id,
        created_by=created_by,
        content=content,
        tags="ia,feedback",
        lesson_date=today_sp(),
    )
    session.add(note)
    session.commit()
    session.refresh(note)
    return note.id


# ---------------------------------------------------------------------------
# POST /ai/lessons/{lesson_id}/feedback
# ---------------------------------------------------------------------------

@router.post("/lessons/{lesson_id}/feedback", response_model=LessonFeedbackResponse)
def generate_lesson_feedback(
    lesson_id: int,
    body: LessonFeedbackRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Gera feedback estruturado para o aluno com base nas notas do professor sobre a aula.

    Requisitos:
    - Aula deve estar com status COMPLETED
    - Aula deve ter notas do professor preenchidas
    - TEACHER: apenas para suas próprias aulas
    - OWNER/ADMIN: qualquer aula do tenant

    O feedback retornado é um texto Markdown com 4 seções.
    Se `save_as_note=True`, é automaticamente salvo como nota do aluno.
    """
    lesson = _get_lesson_or_404(lesson_id, current_user.tenant_id, session)
    _require_lesson_access(current_user, lesson)

    if lesson.status != LessonStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Só é possível gerar feedback para aulas com status COMPLETED.",
        )

    if not lesson.notes or not lesson.notes.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="O professor não adicionou notas a esta aula. Preencha as notas antes de gerar o feedback.",
        )

    student = _get_student_or_404(lesson.student_id, current_user.tenant_id, session)

    feedback_text, error = ai_feedback_service.generate_lesson_feedback(
        student_name=student.full_name,
        language=student.language.value,
        level=student.level.value,
        lesson_date=lesson.scheduled_at.date(),
        lesson_type=lesson.lesson_type.value,
        teacher_notes=lesson.notes,
    )

    if feedback_text is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Erro ao gerar feedback com IA: {error}",
        )

    saved_note_id = None
    if body.save_as_note:
        saved_note_id = _save_note(
            tenant_id=current_user.tenant_id,
            student_id=student.id,
            created_by=current_user.id,
            content=feedback_text,
            session=session,
        )

    logger.info(
        "Feedback IA gerado: lesson_id=%d student_id=%d por user_id=%d save=%s",
        lesson_id, student.id, current_user.id, body.save_as_note,
    )

    return LessonFeedbackResponse(
        lesson_id=lesson_id,
        student_id=student.id,
        feedback=feedback_text,
        saved_note_id=saved_note_id,
        model_used=settings.AI_MODEL,
        simulated=not bool(settings.ANTHROPIC_API_KEY),
    )


# ---------------------------------------------------------------------------
# POST /ai/students/{student_id}/progress-summary
# ---------------------------------------------------------------------------

@router.post("/students/{student_id}/progress-summary", response_model=ProgressSummaryResponse)
def generate_progress_summary(
    student_id: int,
    body: ProgressSummaryRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Gera resumo narrativo do progresso do aluno com base nas últimas N notas.

    - Analisa as notas pedagógicas mais recentes do aluno
    - Compara nível inicial (da nota mais antiga no lote) com o nível atual
    - OWNER/ADMIN: qualquer aluno do tenant
    - TEACHER: apenas alunos de suas aulas
    """
    student = _get_student_or_404(student_id, current_user.tenant_id, session)

    # TEACHER: verifica se tem pelo menos uma aula com este aluno
    if current_user.role == UserRole.TEACHER:
        has_lesson = session.exec(
            select(Lesson).where(
                Lesson.teacher_id == current_user.id,
                Lesson.student_id == student_id,
                Lesson.tenant_id == current_user.tenant_id,
            )
        ).first()
        if not has_lesson:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")

    notes = session.exec(
        select(StudentNote)
        .where(
            StudentNote.student_id == student_id,
            StudentNote.tenant_id == current_user.tenant_id,
        )
        .order_by(StudentNote.created_at.desc())
        .limit(body.last_n_notes)
    ).all()

    if not notes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Este aluno ainda não possui notas pedagógicas para analisar.",
        )

    # Ordena as notas cronologicamente para exibir ao modelo (mais antigas primeiro)
    notes_asc = list(reversed(notes))
    notes_data = [
        {
            "date": n.lesson_date or n.created_at.date(),
            "content": n.content,
            "tags": n.tags,
        }
        for n in notes_asc
    ]

    oldest_date = notes_data[0]["date"]
    newest_date = notes_data[-1]["date"]
    period_label = f"{oldest_date.strftime('%d/%m/%Y')} a {newest_date.strftime('%d/%m/%Y')}"

    # Nível "inicial" inferido da nota mais antiga vs. nível atual
    level_start = student.level.value  # sem histórico de nível, usa o atual como referência
    level_current = student.level.value

    summary_text, error = ai_feedback_service.generate_progress_summary(
        student_name=student.full_name,
        language=student.language.value,
        level_start=level_start,
        level_current=level_current,
        notes=notes_data,
        period_label=period_label,
    )

    if summary_text is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Erro ao gerar resumo com IA: {error}",
        )

    saved_note_id = None
    if body.save_as_note:
        saved_note_id = _save_note(
            tenant_id=current_user.tenant_id,
            student_id=student.id,
            created_by=current_user.id,
            content=summary_text,
            session=session,
        )

    logger.info(
        "Resumo de progresso IA gerado: student_id=%d notas=%d por user_id=%d",
        student_id, len(notes), current_user.id,
    )

    return ProgressSummaryResponse(
        student_id=student_id,
        summary=summary_text,
        notes_analyzed=len(notes),
        period_label=period_label,
        saved_note_id=saved_note_id,
        model_used=settings.AI_MODEL,
        simulated=not bool(settings.ANTHROPIC_API_KEY),
    )


# ---------------------------------------------------------------------------
# POST /ai/students/{student_id}/next-lesson
# ---------------------------------------------------------------------------

@router.post("/students/{student_id}/next-lesson", response_model=NextLessonSuggestionResponse)
def suggest_next_lesson(
    student_id: int,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Sugere tópicos e roteiro para a próxima aula com base no perfil do aluno
    e nas últimas 5 notas pedagógicas.

    - TEACHER: apenas alunos de suas aulas
    - OWNER/ADMIN: qualquer aluno do tenant
    """
    student = _get_student_or_404(student_id, current_user.tenant_id, session)

    if current_user.role == UserRole.TEACHER:
        has_lesson = session.exec(
            select(Lesson).where(
                Lesson.teacher_id == current_user.id,
                Lesson.student_id == student_id,
                Lesson.tenant_id == current_user.tenant_id,
            )
        ).first()
        if not has_lesson:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")

    recent_notes = session.exec(
        select(StudentNote)
        .where(
            StudentNote.student_id == student_id,
            StudentNote.tenant_id == current_user.tenant_id,
        )
        .order_by(StudentNote.created_at.desc())
        .limit(5)
    ).all()

    notes_data = [
        {
            "date": n.lesson_date or n.created_at.date(),
            "content": n.content,
        }
        for n in reversed(recent_notes)
    ]

    suggestion_text, error = ai_feedback_service.suggest_next_lesson(
        student_name=student.full_name,
        language=student.language.value,
        level=student.level.value,
        interests=student.interests,
        preferred_schedule=student.preferred_schedule,
        recent_notes=notes_data,
    )

    if suggestion_text is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Erro ao gerar sugestão com IA: {error}",
        )

    logger.info(
        "Sugestão de aula IA gerada: student_id=%d por user_id=%d",
        student_id, current_user.id,
    )

    return NextLessonSuggestionResponse(
        student_id=student_id,
        suggestion=suggestion_text,
        model_used=settings.AI_MODEL,
        simulated=not bool(settings.ANTHROPIC_API_KEY),
    )


# ---------------------------------------------------------------------------
# POST /ai/students/{student_id}/evasion-risk
# ---------------------------------------------------------------------------

@router.post("/students/{student_id}/evasion-risk", response_model=EvasionRiskResponse)
def get_evasion_risk(student_id: int, current_user: CurrentUser, session: SessionDep):
    """Score de risco de evasão (0–100) baseado em frequência, faltas e status financeiro."""
    from datetime import timedelta
    student = _get_student_or_404(student_id, current_user.tenant_id, session)

    if current_user.role == UserRole.TEACHER:
        has_lesson = session.exec(
            select(Lesson).where(
                Lesson.teacher_id == current_user.id,
                Lesson.student_id == student_id,
                Lesson.tenant_id == current_user.tenant_id,
            )
        ).first()
        if not has_lesson:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")

    cutoff = datetime.utcnow() - timedelta(weeks=8)
    lessons = session.exec(
        select(Lesson).where(
            Lesson.student_id == student_id,
            Lesson.tenant_id == current_user.tenant_id,
            Lesson.scheduled_at >= cutoff,
        )
    ).all()

    contracts = session.exec(
        select(Contract).where(
            Contract.student_id == student_id,
            Contract.tenant_id == current_user.tenant_id,
        )
    ).all()

    result = nvidia_ai_service.get_evasion_risk(student, lessons, contracts)
    return EvasionRiskResponse(
        student_id=student_id,
        model_used=settings.NVIDIA_MODEL,
        **result,
    )


# ---------------------------------------------------------------------------
# POST /ai/students/{student_id}/health-score
# ---------------------------------------------------------------------------

@router.post("/students/{student_id}/health-score", response_model=HealthScoreResponse)
def get_health_score(student_id: int, current_user: CurrentUser, session: SessionDep):
    """Health score de engajamento do aluno (0–100)."""
    from datetime import timedelta
    student = _get_student_or_404(student_id, current_user.tenant_id, session)

    if current_user.role == UserRole.TEACHER:
        has_lesson = session.exec(
            select(Lesson).where(
                Lesson.teacher_id == current_user.id,
                Lesson.student_id == student_id,
                Lesson.tenant_id == current_user.tenant_id,
            )
        ).first()
        if not has_lesson:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")

    cutoff = datetime.utcnow() - timedelta(weeks=8)
    lessons = session.exec(
        select(Lesson).where(
            Lesson.student_id == student_id,
            Lesson.tenant_id == current_user.tenant_id,
            Lesson.scheduled_at >= cutoff,
        )
    ).all()

    notes = session.exec(
        select(StudentNote).where(
            StudentNote.student_id == student_id,
            StudentNote.tenant_id == current_user.tenant_id,
        ).order_by(StudentNote.created_at.desc()).limit(20)
    ).all()

    contracts = session.exec(
        select(Contract).where(
            Contract.student_id == student_id,
            Contract.tenant_id == current_user.tenant_id,
        )
    ).all()

    result = nvidia_ai_service.get_health_score(student, lessons, notes, contracts)
    return HealthScoreResponse(
        student_id=student_id,
        model_used=settings.NVIDIA_MODEL,
        **result,
    )
