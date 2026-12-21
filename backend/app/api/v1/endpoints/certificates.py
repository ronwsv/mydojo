"""
Módulo de Certificados — emissão manual de certificado de conclusão para alunos.
"""
import html as html_lib
import logging
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import select

from app.api.deps import StaffUser, CurrentTenant, SessionDep
from app.core.config import settings
from app.models.certificate import Certificate
from app.models.student import Student
from app.models.user import UserRole
from app.schemas.pagination import Page
from app.services.certificate_pdf import generate_certificate_pdf
from app.services.notifications import _base_layout, email_service
from app.services.waha import waha_service

logger = logging.getLogger(__name__)
router = APIRouter()
_UPLOADS_DIR = Path("/app/uploads")

# Roles que podem emitir certificados
_CAN_ISSUE = (UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER)


# ---------------------------------------------------------------------------
# Schemas inline (simples o suficiente para não merecer arquivo próprio)
# ---------------------------------------------------------------------------

class CertificateCreate(BaseModel):
    student_id: int
    student_name: str
    course_name: str
    level: str
    issued_by: str
    course_start: date
    course_end: date
    issued_at: date


class CertificateRead(BaseModel):
    id: int
    tenant_id: int
    student_id: int
    student_name: str
    course_name: str
    level: str
    issued_by: str
    course_start: date
    course_end: date
    issued_at: date
    created_at: datetime
    share_token: Optional[str] = None
    student_email: Optional[str] = None
    student_phone: Optional[str] = None

    class Config:
        from_attributes = True


class CertificateSendPayload(BaseModel):
    channel: Literal["email", "whatsapp", "both"]
    email_override: Optional[str] = None


class CertificateSendResult(BaseModel):
    email_sent: bool
    whatsapp_sent: bool
    email_error: Optional[str] = None
    whatsapp_error: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _enrich(cert: Certificate, session) -> CertificateRead:
    student = session.get(Student, cert.student_id)
    return CertificateRead(
        id=cert.id,
        tenant_id=cert.tenant_id,
        student_id=cert.student_id,
        student_name=cert.student_name,
        course_name=cert.course_name,
        level=cert.level,
        issued_by=cert.issued_by,
        course_start=cert.course_start,
        course_end=cert.course_end,
        issued_at=cert.issued_at,
        created_at=cert.created_at,
        share_token=cert.share_token,
        student_email=student.email if student else None,
        student_phone=student.phone if student else None,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

# IMPORTANTE: /public/{share_token}/download deve ser registrado ANTES de
# /{cert_id} e /{cert_id}/download. FastAPI avalia rotas na ordem de registro;
# se /{cert_id}/download vier primeiro, "public" seria interpretado como cert_id
# (int) e retornaria 422 em vez de cair na rota pública.

@router.get("/public/{share_token}/download")
def download_certificate_public(share_token: str, session: SessionDep):
    """Permite download do PDF via link público (share_token). Sem autenticação."""
    stmt = select(Certificate).where(Certificate.share_token == share_token)
    cert = session.exec(stmt).first()
    if not cert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificado não encontrado.")

    pdf_path = _UPLOADS_DIR / "certificates" / str(cert.tenant_id) / f"{cert.id}.pdf"
    if not pdf_path.exists():
        try:
            generate_certificate_pdf(cert)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"PDF não encontrado e erro ao regenerar: {exc}",
            )

    safe_name = cert.student_name.replace(" ", "_").replace("/", "-")
    filename = f"certificado_{safe_name}.pdf"
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=filename,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/", response_model=Page[CertificateRead])
def list_certificates(
    session: SessionDep,
    current_user: StaffUser,
    tenant: CurrentTenant,
    student_id: Optional[int] = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, le=200),
):
    if current_user.role not in _CAN_ISSUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    base = select(Certificate).where(Certificate.tenant_id == tenant.id)
    if student_id:
        base = base.where(Certificate.student_id == student_id)

    total = session.exec(
        select(func.count()).select_from(base.subquery())
    ).one()
    items = session.exec(
        base.order_by(Certificate.created_at.desc()).offset(skip).limit(limit)
    ).all()
    return Page(items=[_enrich(c, session) for c in items], total=total, skip=skip, limit=limit)


@router.post("/", response_model=CertificateRead, status_code=status.HTTP_201_CREATED)
def create_certificate(
    body: CertificateCreate,
    session: SessionDep,
    current_user: StaffUser,
    tenant: CurrentTenant,
):
    if current_user.role not in _CAN_ISSUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    # Valida que o aluno pertence ao tenant
    student = session.get(Student, body.student_id)
    if not student or student.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Aluno não encontrado.")

    cert = Certificate(
        tenant_id=tenant.id,
        student_id=body.student_id,
        created_by=current_user.id,
        student_name=body.student_name,
        course_name=body.course_name,
        level=body.level,
        issued_by=body.issued_by,
        course_start=body.course_start,
        course_end=body.course_end,
        issued_at=body.issued_at,
    )
    session.add(cert)
    session.commit()
    session.refresh(cert)

    try:
        generate_certificate_pdf(cert)
    except Exception as exc:
        # Remove o registro se o PDF falhar
        session.delete(cert)
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Erro ao gerar PDF: {exc}",
        )

    return _enrich(cert, session)


@router.get("/{cert_id}", response_model=CertificateRead)
def get_certificate(
    cert_id: int,
    session: SessionDep,
    current_user: StaffUser,
    tenant: CurrentTenant,
):
    if current_user.role not in _CAN_ISSUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    cert = session.get(Certificate, cert_id)
    if not cert or cert.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificado não encontrado.")
    return _enrich(cert, session)


@router.get("/{cert_id}/download")
def download_certificate(
    cert_id: int,
    session: SessionDep,
    current_user: StaffUser,
    tenant: CurrentTenant,
):
    if current_user.role not in _CAN_ISSUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    cert = session.get(Certificate, cert_id)
    if not cert or cert.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificado não encontrado.")

    pdf_path = _UPLOADS_DIR / "certificates" / str(tenant.id) / f"{cert_id}.pdf"
    if not pdf_path.exists():
        # Tenta regenerar
        try:
            generate_certificate_pdf(cert)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"PDF não encontrado e erro ao regenerar: {exc}",
            )

    safe_name = cert.student_name.replace(" ", "_").replace("/", "-")
    filename = f"certificado_{safe_name}.pdf"
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=filename,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{cert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_certificate(
    cert_id: int,
    session: SessionDep,
    current_user: StaffUser,
    tenant: CurrentTenant,
):
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Apenas proprietários podem excluir certificados.")

    cert = session.get(Certificate, cert_id)
    if not cert or cert.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificado não encontrado.")

    pdf_path = _UPLOADS_DIR / "certificates" / str(tenant.id) / f"{cert_id}.pdf"
    if pdf_path.exists():
        pdf_path.unlink()

    session.delete(cert)
    session.commit()


# ---------------------------------------------------------------------------
# Envio por WhatsApp / Email
# ---------------------------------------------------------------------------

@router.post("/{cert_id}/send", response_model=CertificateSendResult)
def send_certificate(
    cert_id: int,
    body: CertificateSendPayload,
    session: SessionDep,
    current_user: StaffUser,
    tenant: CurrentTenant,
):
    """Envia o certificado ao aluno por email e/ou WhatsApp."""
    if current_user.role not in _CAN_ISSUE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permissão insuficiente.")

    cert = session.get(Certificate, cert_id)
    if not cert or cert.tenant_id != tenant.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Certificado não encontrado.")

    student = session.get(Student, cert.student_id)

    # Certificados criados antes desta feature não têm share_token — gera e persiste agora.
    if not cert.share_token:
        cert.share_token = uuid.uuid4().hex
        session.add(cert)
        session.commit()
        session.refresh(cert)

    base_url = (settings.PUBLIC_API_URL or "").rstrip("/")
    public_url = f"{base_url}/api/v1/certificates/public/{cert.share_token}/download"

    result = CertificateSendResult(email_sent=False, whatsapp_sent=False)

    # ── Email ──────────────────────────────────────────────────────────────
    if body.channel in ("email", "both"):
        to_email = body.email_override or (student.email if student else None)
        if not to_email:
            result.email_error = "Aluno não possui email cadastrado."
        else:
            e_name = html_lib.escape(cert.student_name)
            e_course = html_lib.escape(cert.course_name)
            e_level = html_lib.escape(cert.level)
            e_issued_by = html_lib.escape(cert.issued_by)
            content = f"""
              <h2 style="margin:0 0 16px;color:#111827">Parabéns, {e_name}! 🎓</h2>
              <p style="font-size:15px;color:#374151;margin:0 0 12px">
                Você concluiu com êxito o curso de <strong>{e_course}</strong>,
                nível <strong>{e_level}</strong>.
              </p>
              <p style="font-size:14px;color:#374151;margin:0 0 24px">
                Seu certificado está pronto para download. Clique no botão abaixo para acessá-lo.
              </p>
              <div style="text-align:center;margin:0 0 24px">
                <a href="{public_url}"
                   style="display:inline-block;background:#2563eb;color:#ffffff;font-size:15px;
                          font-weight:600;padding:12px 28px;border-radius:8px;text-decoration:none">
                  Baixar meu certificado
                </a>
              </div>
              <p style="font-size:12px;color:#9ca3af;margin:0">
                Emitido por {e_issued_by}.
              </p>
            """
            html = _base_layout(content, tenant.name)
            subject = f"Seu certificado de conclusão — {cert.course_name} {cert.level}"
            try:
                ok, err = email_service.send_raw(to=to_email, subject=subject, html=html)
                if ok:
                    result.email_sent = True
                else:
                    result.email_error = err or "Erro desconhecido ao enviar email."
            except Exception as exc:
                logger.warning("Exceção ao enviar email do certificado %d: %s", cert_id, exc)
                result.email_error = str(exc)

    # ── WhatsApp ───────────────────────────────────────────────────────────
    if body.channel in ("whatsapp", "both"):
        phone = student.phone if student else None
        if not phone:
            result.whatsapp_error = "Aluno não possui telefone cadastrado."
        else:
            text = (
                f"🎉 Parabéns, {cert.student_name}!\n\n"
                f"Você concluiu com êxito o curso de {cert.course_name}, nível {cert.level}.\n"
                f"Seu certificado está disponível para download:\n\n"
                f"{public_url}\n\n"
                f"— {cert.issued_by}"
            )
            try:
                ok, err = waha_service.send_raw(to=phone, text=text)
                if ok:
                    result.whatsapp_sent = True
                else:
                    result.whatsapp_error = err or "Erro desconhecido ao enviar WhatsApp."
            except Exception as exc:
                logger.warning("Exceção ao enviar WhatsApp do certificado %d: %s", cert_id, exc)
                result.whatsapp_error = str(exc)

    return result
