"""
Serviço de contratos — lógica de negócio desacoplada do router.

Responsabilidades:
  - Busca e validação de contrato/aluno
  - Montagem do ContractRead com download_url e student_name
  - Listagem com batch de nomes e filtro expiring_in_days
  - Transição de status com state machine
  - Helpers de endereço e dias até vencimento
"""

import logging
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import or_
from sqlmodel import Session, func, select

from app.core.text_search import fold_sql, like_pattern
from app.core.timezone import today_sp
from app.models.contract import Contract, ContractStatus
from app.models.student import Student
from app.schemas.contracts import ContractList, ContractRead, ContractStatusUpdate

_log = logging.getLogger(__name__)

# Mesmo diretório usado por contract_pdf.generate_contract_pdf.
_UPLOADS_DIR = Path("/app/uploads")


# ---------------------------------------------------------------------------
# Erros de domínio
# ---------------------------------------------------------------------------

class ContractError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        self.message = message
        self.status_code = status_code
        super().__init__(message)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def days_until(d: Optional[date]) -> Optional[int]:
    if d is None:
        return None
    return (d - today_sp()).days


def student_address(s: Student) -> Optional[str]:
    parts = [s.address_street, s.address_number, s.address_neighborhood, s.address_city, s.address_state]
    filled = [p for p in parts if p]
    return ", ".join(filled) if filled else None


def store_signed_documents(contract: Contract) -> Optional[str]:
    """Baixa do DocuSeal o PDF assinado do contrato e o grava em /uploads.

    Grava dois arquivos, lado a lado com o PDF em branco já existente:
      contracts/{tenant_id}/{contract_id}_signed.pdf  ← via assinada
      contracts/{tenant_id}/{contract_id}_audit.pdf   ← log de auditoria

    O sufixo `_signed.pdf` → `_audit.pdf` é a convenção que o endpoint
    /download-signed?audit=true usa pra localizar o log. Mudar aqui exige
    mudar lá.

    Retorna o caminho relativo do PDF assinado (pra gravar em
    `contract.signed_pdf_path`) ou None se o DocuSeal ainda não tiver o
    arquivo. **Não** faz commit — quem chama decide.

    Usado pelo webhook (assinaturas novas) e pelo script de backfill
    (assinaturas que se perderam enquanto o webhook estava quebrado).
    """
    from app.services.docuseal import fetch_signed_documents

    if not contract.docuseal_doc_id:
        return None

    signed, audit = fetch_signed_documents(contract.docuseal_doc_id)
    if not signed:
        return None

    dest_dir = _UPLOADS_DIR / "contracts" / str(contract.tenant_id)
    dest_dir.mkdir(parents=True, exist_ok=True)

    signed_rel = f"contracts/{contract.tenant_id}/{contract.id}_signed.pdf"
    (_UPLOADS_DIR / signed_rel).write_bytes(signed)

    if audit:
        (dest_dir / f"{contract.id}_audit.pdf").write_bytes(audit)
    else:
        # Não é fatal: o audit trail é gerado alguns segundos depois do PDF.
        # Rodar o backfill de novo mais tarde recupera o que faltou.
        _log.warning(
            "Contrato %s: PDF assinado salvo, mas log de auditoria ainda "
            "indisponível no DocuSeal.", contract.id,
        )

    _log.info("Contrato %s: PDF assinado salvo em %s.", contract.id, signed_rel)
    return signed_rel


def build_contract_read(contract: Contract, student: Optional[Student] = None) -> ContractRead:
    data = ContractRead.model_validate(contract)
    if student:
        data.student_name = student.full_name
        data.student_phone = student.phone
    if contract.pdf_path:
        data.download_url = f"/uploads/{contract.pdf_path}"
    return data


# ---------------------------------------------------------------------------
# Busca
# ---------------------------------------------------------------------------

def get_contract(contract_id: int, tenant_id: int, session: Session) -> Contract:
    contract = session.exec(
        select(Contract).where(
            Contract.id == contract_id,
            Contract.tenant_id == tenant_id,
            Contract.is_active == True,
        )
    ).first()
    if not contract:
        raise ContractError("Contrato não encontrado.", 404)
    return contract


def get_student(student_id: int, tenant_id: int, session: Session) -> Student:
    student = session.exec(
        select(Student).where(
            Student.id == student_id,
            Student.tenant_id == tenant_id,
            Student.is_active == True,
        )
    ).first()
    if not student:
        raise ContractError("Aluno não encontrado.", 404)
    return student


# ---------------------------------------------------------------------------
# Listagem
# ---------------------------------------------------------------------------

def list_contracts(
    tenant_id: int,
    status_filter: Optional[ContractStatus],
    student_id: Optional[int],
    expiring_in_days: Optional[int],
    session: Session,
    skip: int = 0,
    limit: int = 50,
    source: Optional[str] = None,
    search: Optional[str] = None,
    order: str = "created",
) -> tuple[list[ContractList], int]:
    """Retorna (items, total). `expiring_in_days` é filtro pós-query (Python);
    nesse modo a paginação atua sobre o resultado filtrado em memória —
    aceitável porque o caso de uso ("contratos vencendo nos próximos N dias")
    sempre resulta em listas pequenas.

    `source` filtra por origem (None=todos, "internal", "imported")."""
    base_filter = [Contract.tenant_id == tenant_id, Contract.is_active == True]
    if status_filter:
        base_filter.append(Contract.status == status_filter)
    if student_id:
        base_filter.append(Contract.student_id == student_id)
    if source in ("internal", "imported"):
        base_filter.append(Contract.source == source)
    if search and search.strip():
        # Nome do aluno ou título do contrato, sem diferenciar acentos.
        pattern = like_pattern(search)
        base_filter.append(or_(
            Contract.student_id.in_(select(Student.id).where(  # type: ignore[union-attr]
                Student.tenant_id == tenant_id,
                fold_sql(Student.full_name).like(pattern, escape="\\"),
            )),
            fold_sql(Contract.title).like(pattern, escape="\\"),
        ))

    def _ordered(query):
        if order == "student":
            # Alfabética por aluno, depois mais recente.
            return query.outerjoin(Student, Student.id == Contract.student_id).order_by(
                fold_sql(Student.full_name).asc().nulls_last(), Contract.created_at.desc()
            )
        return query.order_by(Contract.created_at.desc())

    if expiring_in_days is not None:
        # Caso especial: precisa filtrar em Python (days_until_expiry).
        contracts = session.exec(
            _ordered(select(Contract).where(*base_filter))
        ).all()
        filtered = [
            c for c in contracts
            if (d := days_until(c.valid_until)) is not None and 0 <= d <= expiring_in_days
        ]
        total = len(filtered)
        page_slice = filtered[skip : skip + limit]
    else:
        total = session.exec(select(func.count(Contract.id)).where(*base_filter)).one()
        page_slice = session.exec(
            _ordered(select(Contract).where(*base_filter))
            .offset(skip).limit(limit)
        ).all()

    student_ids = list({c.student_id for c in page_slice})
    students_map: dict[int, str] = {}
    if student_ids:
        rows = session.exec(select(Student.id, Student.full_name).where(Student.id.in_(student_ids))).all()
        students_map = {r[0]: r[1] for r in rows}

    items = [
        ContractList(
            id=c.id,
            student_id=c.student_id,
            student_name=students_map.get(c.student_id),
            title=c.title,
            status=c.status,
            contract_type=c.contract_type,
            source=c.source,
            valid_from=c.valid_from,
            valid_until=c.valid_until,
            signed_at=c.signed_at,
            created_at=c.created_at,
            days_until_expiry=days_until(c.valid_until),
        )
        for c in page_slice
    ]
    return items, total


# ---------------------------------------------------------------------------
# Transição de status
# ---------------------------------------------------------------------------

_TERMINAL = {ContractStatus.CANCELLED, ContractStatus.EXPIRED}


def update_contract_status(
    contract_id: int,
    tenant_id: int,
    payload: ContractStatusUpdate,
    session: Session,
) -> ContractRead:
    contract = get_contract(contract_id, tenant_id, session)

    if contract.status in _TERMINAL:
        raise ContractError(f"Contrato com status '{contract.status}' não pode ser alterado.", 409)
    if payload.status == contract.status:
        raise ContractError("O contrato já está neste status.")

    contract.status = payload.status
    contract.updated_at = datetime.utcnow()
    if payload.notes:
        contract.notes = (contract.notes or "") + f"\n[{today_sp()}] {payload.notes}"
    if payload.status == ContractStatus.SIGNED and not contract.signed_at:
        contract.signed_at = datetime.utcnow()

    session.add(contract)
    session.commit()
    session.refresh(contract)
    student = session.get(Student, contract.student_id)
    return build_contract_read(contract, student)


# ---------------------------------------------------------------------------
# Soft delete
# ---------------------------------------------------------------------------

def delete_contract(contract_id: int, tenant_id: int, session: Session) -> None:
    contract = get_contract(contract_id, tenant_id, session)
    if contract.status in (ContractStatus.SIGNED, ContractStatus.ACTIVE):
        raise ContractError(
            "Contratos assinados ou ativos não podem ser excluídos. Cancele-os primeiro.", 409
        )

    # Arquiva o template clonado no DocuSeal se o contrato estava aguardando assinatura
    if contract.status == ContractStatus.SENT and contract.docuseal_doc_id:
        try:
            from app.services.docuseal import archive_cloned_template_for_contract
            archive_cloned_template_for_contract(
                docuseal_doc_id=contract.docuseal_doc_id,
                template_id=contract.docuseal_template_id,
            )
        except Exception as exc:
            _log.warning("Falha ao arquivar template DocuSeal ao excluir contrato %s: %s", contract_id, exc)

    contract.is_active = False
    contract.updated_at = datetime.utcnow()
    session.add(contract)
    session.commit()
