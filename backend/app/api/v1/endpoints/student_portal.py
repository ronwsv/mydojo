"""
Módulo 10 — Área do Aluno

Recursos:
  - Login e refresh token próprios (tipo 'student_access' — isolado dos tokens de staff)
  - Perfil: visualizar e atualizar dados pessoais
  - Troca de senha
  - Aulas: ver próximas e histórico
  - Faturas: ver cobranças com links de pagamento (PIX/boleto)
  - Notas pedagógicas: ler anotações do professor sobre o próprio progresso

Regras de acesso:
  - Todos os endpoints exigem token de aluno (CurrentStudent)
  - Aluno só acessa dados do próprio tenant e do próprio registro
  - Portal desabilitado se hashed_password for None (staff não ativou o acesso)

Endpoints de gestão (staff):
  POST /students/{id}/portal-access  → ativa / reseta senha do portal
  DELETE /students/{id}/portal-access → revoga o acesso ao portal
"""

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request, status
from jwt import PyJWTError as JWTError
from sqlmodel import select

from app.api.deps import CurrentStudent, SessionDep
import logging

from app.core.rate_limit import limiter
from app.core.security import (
    create_student_access_token,
    create_student_refresh_token,
    decode_token,
    get_password_hash,
    revoke_token,
    verify_password,
)
from app.core.security_log import log_security_event
from app.core.token_blacklist import is_revoked
from app.models.contract import Contract, ContractStatus
from app.models.financial import Invoice, InvoiceStatus
from app.models.schedule import Lesson, LessonStatus
from app.models.student import Student, StudentMaterial, StudentNote
from app.models.tenant import Tenant
from app.schemas.student_portal import (
    StudentLoginRequest,
    StudentPortalAnonymizeRequest,
    StudentPortalChangePassword,
    StudentPortalContract,
    StudentPortalInvoice,
    StudentPortalLesson,
    StudentPortalNote,
    StudentPortalProfileRead,
    StudentPortalProfileUpdate,
    StudentRefreshRequest,
    StudentTokenResponse,
)
from app.schemas.students import StudentPortalMaterialRead

logger = logging.getLogger(__name__)
router = APIRouter()

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

@router.post("/auth/login", response_model=StudentTokenResponse)
@limiter.limit("5/minute")
def student_login(request: Request, payload: StudentLoginRequest, session: SessionDep):
    """
    Autentica o aluno com e-mail e senha.
    O portal só está disponível se o professor tiver ativado o acesso (POST /students/{id}/portal-access).
    """
    tenant = getattr(request.state, "tenant", None)
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant não identificado.",
        )

    # Email case-insensitive (Gmail/Outlook tratam assim)
    email_lc = payload.email.strip().lower()
    student = session.exec(
        select(Student).where(
            Student.email == email_lc,
            Student.tenant_id == tenant.id,
            Student.is_active == True,
        )
    ).first()

    password_ok = bool(
        student
        and student.hashed_password
        and verify_password(payload.password, student.hashed_password)
    )

    if not student or not password_ok or not student.hashed_password:
        if not student:
            reason = "unknown_email_or_inactive"
        elif not student.hashed_password:
            reason = "portal_not_enabled"
        else:
            reason = "wrong_password"
        log_security_event(
            "login.student_failed",
            level=logging.WARNING,
            request=request,
            email=email_lc[:200],
            tenant_id=tenant.id,
            reason=reason,
            student_id=student.id if student else None,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="E-mail ou senha incorretos, ou acesso ao portal não habilitado.",
        )

    student.last_login = datetime.utcnow()
    session.add(student)
    session.commit()

    log_security_event(
        "login.student_success",
        request=request,
        student_id=student.id,
        tenant_id=tenant.id,
    )

    return StudentTokenResponse(
        access_token=create_student_access_token(student.id, student.tenant_id),
        refresh_token=create_student_refresh_token(student.id, student.tenant_id),
    )


@router.post("/auth/refresh", response_model=StudentTokenResponse)
def student_refresh(payload: StudentRefreshRequest, session: SessionDep):
    """Renova o access_token do aluno usando um refresh_token válido."""
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Refresh token inválido ou expirado.",
    )
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "student_refresh":
            raise invalid
        if is_revoked(data.get("jti")):
            raise invalid
        student_id = int(data["sub"])
        tenant_id = int(data["tenant_id"])
    except (JWTError, KeyError, ValueError):
        raise invalid

    student = session.get(Student, student_id)
    if not student or not student.is_active or not student.hashed_password:
        raise invalid

    # M1 — consistente com /auth/refresh de staff: rejeita se tenant desativado
    tenant = session.get(Tenant, tenant_id)
    if not tenant or not tenant.is_active:
        raise invalid

    # Rotation: revoga refresh apresentado antes do par novo.
    revoke_token(payload.refresh_token)

    return StudentTokenResponse(
        access_token=create_student_access_token(student_id, tenant_id),
        refresh_token=create_student_refresh_token(student_id, tenant_id),
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def student_logout(request: Request, body: StudentRefreshRequest | None = None):
    """Invalida access (header) + refresh (body, opcional) do aluno."""
    from fastapi import Response
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        revoke_token(auth.split(" ", 1)[1])
    if body and body.refresh_token:
        revoke_token(body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Perfil
# ---------------------------------------------------------------------------

@router.get("/me", response_model=StudentPortalProfileRead)
def get_my_profile(current_student: CurrentStudent):
    """Retorna o próprio perfil."""
    return current_student


@router.patch("/me", response_model=StudentPortalProfileRead)
def update_my_profile(
    body: StudentPortalProfileUpdate,
    current_student: CurrentStudent,
    session: SessionDep,
):
    """Atualiza telefone, avatar e e-mail do próprio perfil."""
    update_data = body.model_dump(exclude_unset=True)

    # C1 — impede que o aluno zere o email enquanto o portal está ativo
    if "email" in update_data and update_data["email"] is None and current_student.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Não é possível remover o e-mail enquanto o acesso ao portal estiver ativo.",
        )

    # M2 — garante unicidade de email entre alunos do mesmo tenant com portal ativo
    new_email = update_data.get("email")
    if new_email and new_email != current_student.email:
        conflict = session.exec(
            select(Student).where(
                Student.tenant_id == current_student.tenant_id,
                Student.email == new_email,
                Student.id != current_student.id,
                Student.is_active == True,
            )
        ).first()
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Este e-mail já está em uso por outro aluno.",
            )

    for field, value in update_data.items():
        setattr(current_student, field, value)
    current_student.updated_at = datetime.utcnow()
    session.add(current_student)
    session.commit()
    session.refresh(current_student)
    return current_student


@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_my_password(
    body: StudentPortalChangePassword,
    current_student: CurrentStudent,
    session: SessionDep,
):
    """Troca a própria senha. Requer confirmação da senha atual."""
    if not verify_password(body.current_password, current_student.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Senha atual incorreta.",
        )
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A nova senha deve ser diferente da senha atual.",
        )
    current_student.hashed_password = get_password_hash(body.new_password)
    current_student.updated_at = datetime.utcnow()
    session.add(current_student)
    session.commit()


# ---------------------------------------------------------------------------
# LGPD — Portabilidade de dados (Art. 18 LGPD)
# ---------------------------------------------------------------------------

@router.get("/me/export")
@limiter.limit("3/hour")
def export_my_data(request: Request, current_student: CurrentStudent, session: SessionDep):
    """
    Exporta TODOS os dados pessoais do aluno em JSON estruturado (Art. 18 LGPD —
    direito à portabilidade).

    Inclui: perfil, aulas, faturas, contratos, notas pedagógicas, materiais.
    Não inclui hashes de senha nem dados de outros alunos.

    Rate-limited a 3/hora — operação cara (lê várias tabelas) e raramente
    legítima em alta frequência.
    """
    # Perfil — campos relevantes pra portabilidade. Exclui hashed_password,
    # totp_secret e backup codes (não fazem sentido em export externo).
    profile = {
        "id": current_student.id,
        "full_name": current_student.full_name,
        "email": current_student.email,
        "phone": current_student.phone,
        "birth_date": current_student.birth_date.isoformat() if current_student.birth_date else None,
        "cpf": current_student.cpf,
        "avatar_url": current_student.avatar_url,
        "address": {
            "zip": current_student.address_zip,
            "street": current_student.address_street,
            "number": current_student.address_number,
            "neighborhood": current_student.address_neighborhood,
            "complement": current_student.address_complement,
            "city": current_student.address_city,
            "state": current_student.address_state,
        },
        "responsible": {
            "name": current_student.responsible_name,
            "cpf": current_student.responsible_cpf,
            "phone": current_student.responsible_phone,
            "email": current_student.responsible_email,
        },
        "language": current_student.language.value if current_student.language else None,
        "level": current_student.level.value if current_student.level else None,
        "preferred_schedule": current_student.preferred_schedule,
        "interests": current_student.interests,
        "created_at": current_student.created_at.isoformat() if current_student.created_at else None,
    }

    lessons = session.exec(
        select(Lesson).where(
            Lesson.student_id == current_student.id,
            Lesson.tenant_id == current_student.tenant_id,
        ).order_by(Lesson.scheduled_at.desc())
    ).all()

    invoices = session.exec(
        select(Invoice).where(
            Invoice.student_id == current_student.id,
            Invoice.tenant_id == current_student.tenant_id,
        ).order_by(Invoice.due_date.desc())
    ).all()

    contracts = session.exec(
        select(Contract).where(
            Contract.student_id == current_student.id,
            Contract.tenant_id == current_student.tenant_id,
        ).order_by(Contract.created_at.desc())
    ).all()

    notes = session.exec(
        select(StudentNote).where(
            StudentNote.student_id == current_student.id,
            StudentNote.tenant_id == current_student.tenant_id,
        ).order_by(StudentNote.created_at.desc())
    ).all()

    materials = session.exec(
        select(StudentMaterial).where(
            StudentMaterial.student_id == current_student.id,
            StudentMaterial.tenant_id == current_student.tenant_id,
        ).order_by(StudentMaterial.created_at.desc())
    ).all()

    log_security_event(
        "lgpd.student_data_exported",
        request=request,
        student_id=current_student.id,
        tenant_id=current_student.tenant_id,
    )

    return {
        "exported_at": datetime.utcnow().isoformat(),
        "schema_version": 1,
        "profile": profile,
        "lessons": [
            {
                "id": l.id,
                "scheduled_at": l.scheduled_at.isoformat() if l.scheduled_at else None,
                "duration_minutes": l.duration_minutes,
                "status": l.status.value if l.status else None,
                "notes": l.notes if l.status == LessonStatus.COMPLETED else None,
            }
            for l in lessons
        ],
        "invoices": [
            {
                "id": inv.id,
                "amount": inv.amount,
                "due_date": inv.due_date.isoformat() if inv.due_date else None,
                "paid_at": inv.paid_at.isoformat() if inv.paid_at else None,
                "status": inv.status.value if inv.status else None,
                "description": inv.description,
            }
            for inv in invoices
        ],
        "contracts": [
            {
                "id": c.id,
                "title": c.title,
                "status": c.status.value if c.status else None,
                "valid_from": c.valid_from.isoformat() if c.valid_from else None,
                "valid_until": c.valid_until.isoformat() if c.valid_until else None,
                "signed_at": c.signed_at.isoformat() if c.signed_at else None,
            }
            for c in contracts
        ],
        "pedagogical_notes": [
            {
                "id": n.id,
                "content": n.content,
                "lesson_date": n.lesson_date.isoformat() if n.lesson_date else None,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notes
        ],
        "materials": [
            {
                "id": m.id,
                "title": m.title,
                "url": m.url,
                "description": m.description,
            }
            for m in materials
        ],
    }


# ---------------------------------------------------------------------------
# LGPD — Anonimização (Art. 18 — direito ao esquecimento)
# ---------------------------------------------------------------------------

@router.post("/me/anonymize", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("3/hour")
def anonymize_my_data(
    request: Request,
    body: StudentPortalAnonymizeRequest,
    current_student: CurrentStudent,
    session: SessionDep,
):
    """
    Anonimiza dados pessoais do aluno (Art. 18 LGPD — direito ao esquecimento).

    Zera: nome, email, telefone, CPF, endereço, responsável, notas pedagógicas.
    Preserva: id, faturas pagas (histórico fiscal), contratos assinados
    (arquivo legal) — esses passam a referenciar um placeholder anonimizado.

    Operação IRREVERSÍVEL. Frontend deve exibir aviso claro antes de chamar.
    Requer senha atual + confirmação textual ("anonimizar meus dados").

    Após sucesso, todos os tokens do aluno são revogados (acesso ao portal
    desativado). Token JWT do request atual continua válido até expirar — o
    frontend deve fazer logout local.
    """
    if not current_student.hashed_password or not verify_password(
        body.current_password, current_student.hashed_password
    ):
        log_security_event(
            "lgpd.student_anonymize_failed",
            level=logging.WARNING,
            request=request,
            student_id=current_student.id,
            tenant_id=current_student.tenant_id,
            reason="wrong_password",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Senha atual incorreta.",
        )

    from app.services.lgpd_service import anonymize_student
    anonymize_student(session, current_student)
    session.commit()

    log_security_event(
        "lgpd.student_anonymized",
        request=request,
        student_id=current_student.id,
        tenant_id=current_student.tenant_id,
    )

    from fastapi import Response
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Aulas
# ---------------------------------------------------------------------------

@router.get("/lessons", response_model=list[StudentPortalLesson])
def list_my_lessons(
    current_student: CurrentStudent,
    session: SessionDep,
    status: Optional[LessonStatus] = Query(default=None),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    """
    Lista as próprias aulas em ordem cronológica decrescente.
    Filtro por status: scheduled, completed, cancelled, no_show.
    Notas do professor são visíveis apenas em aulas COMPLETED.
    """
    query = select(Lesson).where(
        Lesson.student_id == current_student.id,
        Lesson.tenant_id == current_student.tenant_id,
    )

    if status is not None:
        query = query.where(Lesson.status == status)

    lessons = session.exec(
        query.order_by(Lesson.scheduled_at.desc()).offset(skip).limit(limit)
    ).all()

    # Oculta notas de aulas que ainda não foram concluídas
    return [
        StudentPortalLesson(
            id=l.id,
            scheduled_at=l.scheduled_at,
            duration_minutes=l.duration_minutes,
            lesson_type=l.lesson_type,
            status=l.status,
            online_link=l.online_link,
            notes=l.notes if l.status == LessonStatus.COMPLETED else None,
        )
        for l in lessons
    ]


# ---------------------------------------------------------------------------
# Faturas
# ---------------------------------------------------------------------------

@router.get("/invoices", response_model=list[StudentPortalInvoice])
def list_my_invoices(
    current_student: CurrentStudent,
    session: SessionDep,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    """
    Lista as próprias faturas em ordem de vencimento decrescente.
    Inclui links de pagamento PIX/boleto quando disponíveis.
    """
    invoices = session.exec(
        select(Invoice)
        .where(
            Invoice.student_id == current_student.id,
            Invoice.tenant_id == current_student.tenant_id,
            Invoice.status != InvoiceStatus.CANCELLED,
        )
        .order_by(Invoice.due_date.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return invoices


# ---------------------------------------------------------------------------
# Notas pedagógicas (read-only)
# ---------------------------------------------------------------------------

@router.get("/notes", response_model=list[StudentPortalNote])
def list_my_notes(
    current_student: CurrentStudent,
    session: SessionDep,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=100),
):
    """
    Lista as notas pedagógicas do professor sobre o próprio progresso.
    Exibidas em ordem cronológica decrescente.
    """
    notes = session.exec(
        select(StudentNote)
        .where(
            StudentNote.student_id == current_student.id,
            StudentNote.tenant_id == current_student.tenant_id,
        )
        .order_by(StudentNote.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return notes


# ---------------------------------------------------------------------------
# Materiais compartilhados pelo professor (read-only)
# ---------------------------------------------------------------------------

@router.get("/materials", response_model=list[StudentPortalMaterialRead])
def list_my_materials(
    current_student: CurrentStudent,
    session: SessionDep,
):
    """Lista os materiais (links externos) compartilhados pelo professor."""
    materials = session.exec(
        select(StudentMaterial)
        .where(
            StudentMaterial.student_id == current_student.id,
            StudentMaterial.tenant_id == current_student.tenant_id,
        )
        .order_by(StudentMaterial.created_at.desc())
    ).all()
    return materials


# ---------------------------------------------------------------------------
# Contratos — visualização e link de assinatura DocuSeal
# ---------------------------------------------------------------------------

@router.get("/contracts", response_model=list[StudentPortalContract])
def list_my_contracts(
    current_student: CurrentStudent,
    session: SessionDep,
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=100),
):
    """
    Lista os contratos do aluno enviados para assinatura ou já assinados.
    Ocultos: DRAFT (ainda não enviado) e CANCELLED (cancelado pela escola) —
    o aluno só vê o que é relevante pra ele. O sign_url (link DocuSeal) é
    exposto para que o portal renderize o botão "Assinar".
    """
    contracts = session.exec(
        select(Contract)
        .where(
            Contract.student_id == current_student.id,
            Contract.tenant_id == current_student.tenant_id,
            Contract.is_active == True,
            Contract.status.notin_(  # type: ignore[attr-defined]
                [ContractStatus.DRAFT, ContractStatus.CANCELLED]
            ),
        )
        .order_by(Contract.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()

    return [
        StudentPortalContract(
            id=c.id,
            title=c.title,
            status=c.status.value if hasattr(c.status, "value") else str(c.status),
            contract_type=c.contract_type,
            monthly_value=c.monthly_value,
            lesson_value=c.lesson_value,
            valid_from=c.valid_from,
            valid_until=c.valid_until,
            # Link de assinatura só faz sentido enquanto pendente (SENT)
            sign_url=c.docuseal_sign_url if c.status == ContractStatus.SENT else None,
            signed_at=c.signed_at,
            created_at=c.created_at,
        )
        for c in contracts
    ]
