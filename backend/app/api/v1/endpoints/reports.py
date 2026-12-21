"""
Módulo 9 — Relatórios Exportáveis

Endpoints:
  GET /reports/financial?year=&month=&format=pdf|csv  → Relatório financeiro mensal
  GET /reports/students?format=csv                    → Lista completa de alunos
  GET /reports/attendance?start=&end=&format=pdf|csv  → Frequência de aulas por período

Regras de acesso:
  - OWNER/ADMIN: acesso a todos os relatórios
  - TEACHER: apenas relatório de frequência (filtrado pelas próprias aulas)
  - Relatório financeiro e lista de alunos: exclusivos OWNER/ADMIN
"""

import logging
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import Response

from app.api.deps import CurrentUser, SessionDep
from app.models.user import UserRole
from app.services import reports as report_service

logger = logging.getLogger(__name__)
router = APIRouter()

_FORMAT = Literal["pdf", "csv"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_owner_or_admin(current_user) -> None:
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas OWNER ou ADMIN podem acessar este relatório.",
        )


def _file_response(content: bytes | str, media_type: str, filename: str) -> Response:
    if isinstance(content, str):
        content = content.encode("utf-8-sig")  # BOM para Excel abrir CSV corretamente
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Financeiro mensal
# ---------------------------------------------------------------------------

@router.get("/financial")
def financial_report(
    current_user: CurrentUser,
    session: SessionDep,
    year: int = Query(..., ge=2020, le=2100, description="Ano (ex: 2025)"),
    month: int = Query(..., ge=1, le=12, description="Mês (1-12)"),
    format: _FORMAT = Query(default="pdf"),
):
    """
    Relatório financeiro do mês: receita recebida, pendências, inadimplências.
    Lista todas as faturas do período com status.
    Apenas OWNER/ADMIN.
    """
    _require_owner_or_admin(current_user)

    month_str = f"{year}_{month:02d}"

    if format == "pdf":
        content = report_service.monthly_financial_pdf(
            tenant_id=current_user.tenant_id,
            year=year,
            month=month,
            session=session,
        )
        return _file_response(content, "application/pdf", f"financeiro_{month_str}.pdf")

    content = report_service.monthly_financial_csv(
        tenant_id=current_user.tenant_id,
        year=year,
        month=month,
        session=session,
    )
    return _file_response(content, "text/csv", f"financeiro_{month_str}.csv")


# ---------------------------------------------------------------------------
# Lista de alunos
# ---------------------------------------------------------------------------

@router.get("/students")
def students_report(
    current_user: CurrentUser,
    session: SessionDep,
    format: _FORMAT = Query(default="csv"),
):
    """
    Lista completa de alunos do tenant com todos os dados cadastrais.
    Apenas OWNER/ADMIN.
    """
    _require_owner_or_admin(current_user)

    content = report_service.student_list_csv(
        tenant_id=current_user.tenant_id,
        session=session,
    )
    return _file_response(content, "text/csv", "alunos.csv")


# ---------------------------------------------------------------------------
# Frequência / Aulas
# ---------------------------------------------------------------------------

@router.get("/attendance")
def attendance_report(
    current_user: CurrentUser,
    session: SessionDep,
    start: date = Query(..., description="Data de início (YYYY-MM-DD)"),
    end: date = Query(..., description="Data de fim (YYYY-MM-DD)"),
    format: _FORMAT = Query(default="pdf"),
):
    """
    Relatório de frequência de aulas no período.
    - OWNER/ADMIN: todas as aulas do tenant.
    - TEACHER: apenas as próprias aulas.

    Período máximo: 366 dias.
    """
    if (end - start).days > 366:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="O período máximo para o relatório de frequência é 366 dias.",
        )
    if end < start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A data de fim deve ser igual ou posterior à data de início.",
        )

    teacher_id: Optional[int] = None
    if current_user.role == UserRole.TEACHER:
        teacher_id = current_user.id

    period = f"{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}"

    if format == "pdf":
        content = report_service.attendance_pdf(
            tenant_id=current_user.tenant_id,
            start_date=start,
            end_date=end,
            session=session,
            teacher_id=teacher_id,
        )
        return _file_response(content, "application/pdf", f"frequencia_{period}.pdf")

    content = report_service.attendance_csv(
        tenant_id=current_user.tenant_id,
        start_date=start,
        end_date=end,
        session=session,
        teacher_id=teacher_id,
    )
    return _file_response(content, "text/csv", f"frequencia_{period}.csv")
