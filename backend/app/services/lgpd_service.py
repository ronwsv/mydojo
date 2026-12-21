"""
Anonimização LGPD — Art. 18 (direito ao esquecimento).

Estratégia: ANONIMIZA em vez de DELETE. Razões:
  - Faturas pagas viram histórico fiscal (Asaas retém 5 anos por obrigação legal).
  - Contratos assinados viram arquivo legal — não podem ser destruídos.
  - DELETE em cascata quebra integridade referencial com Lesson, Invoice, Contract.

A anonimização zera todos os campos PII (nome, CPF, email, endereço, telefone,
notas pedagógicas) e desativa o portal. O ID é preservado pra manter as foreign
keys, mas nada que ligue de volta à pessoa física fica no banco.

Os logs também são uma fonte de PII — os eventos de segurança guardam email
truncado. O comando `cleanup_security_logs(student_id)` rotaciona esse rastro.

Idempotente: chamar 2x em sequência produz o mesmo estado final. A flag
`anonymized_at` documenta quando aconteceu.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime

from sqlmodel import Session

from app.models.student import Student, StudentStatus
from app.models.user import User

_log = logging.getLogger(__name__)


def _anon_placeholder(prefix: str, original_id: int) -> str:
    """Gera placeholder estável para campos NOT NULL (ex: full_name).

    Usa hash determinístico do ID — assim re-anonimizar produz o mesmo valor
    (idempotência) e não vaza ordem de exclusão (não é sequencial)."""
    h = hashlib.sha256(f"{prefix}:{original_id}".encode()).hexdigest()[:8]
    return f"[{prefix}-{h}]"


def anonymize_student(session: Session, student: Student) -> Student:
    """Zera todos os campos PII do Student. Preserva:
      - id, tenant_id (mantém FKs em Invoice/Contract/Lesson)
      - dados financeiros agregados (monthly_value, billing_day) — sem PII
      - status histórico (created_at, start_date) — necessários pra relatórios

    Não toca em Invoice/Contract/Lesson: faturas pagas viram histórico fiscal,
    contratos assinados viram arquivo legal. Eles podem referenciar o student
    anonimizado por id mas não exibem mais o nome real.
    """
    if student.full_name and student.full_name.startswith("[anon-"):
        # Já anonimizado — idempotente.
        return student

    sid = student.id
    student.full_name = _anon_placeholder("anon", sid)
    student.email = None
    student.phone = None
    student.avatar_url = None
    student.birth_date = None
    student.cpf = None

    student.address_zip = None
    student.address_street = None
    student.address_number = None
    student.address_neighborhood = None
    student.address_complement = None
    student.address_city = None
    student.address_state = None

    student.responsible_name = None
    student.responsible_cpf = None
    student.responsible_phone = None
    student.responsible_email = None

    student.pedagogical_notes = None
    student.preferred_schedule = None
    student.interests = None

    student.hashed_password = None  # Desativa portal
    student.last_login = None

    student.status = StudentStatus.INACTIVE
    student.is_active = False
    student.archived_at = student.archived_at or datetime.utcnow()
    student.archive_reason_category = "lgpd_anonymization"
    student.archive_reason = "Anonimizado a pedido do titular (Art. 18 LGPD)."
    student.updated_at = datetime.utcnow()

    session.add(student)
    return student


def anonymize_staff_user(session: Session, user: User) -> User:
    """Zera campos PII de um usuário staff. Preserva id/role/tenant_id pra
    manter FKs (StudentNote.created_by, Contract.created_by, etc.).

    Diferente do aluno, staff anonimizado fica is_active=False e bloqueado
    em /auth/login (verificação `not user.is_active`).
    """
    if user.full_name and user.full_name.startswith("[anon-"):
        return user

    uid = user.id
    user.full_name = _anon_placeholder("anon", uid)
    # Email precisa ficar único + não-nulo no schema. Usa placeholder no domínio
    # `.invalid` (reservado pelo RFC 6761 — nunca resolve).
    user.email = f"anon-{uid}@anonymized.invalid"
    user.hashed_password = "!"  # Inválido pra bcrypt verify — bloqueia login
    user.is_active = False
    user.email_verified = False

    # MFA: limpa secret/backup codes
    if hasattr(user, "totp_secret"):
        user.totp_secret = None
    if hasattr(user, "totp_enabled"):
        user.totp_enabled = False

    session.add(user)
    return user
