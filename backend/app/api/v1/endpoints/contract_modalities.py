"""
CRUD de modalidades de contrato — configurável por tenant.
GET / faz lazy seeding: se o tenant ainda não tem nenhuma modalidade, cria as 4 padrões.
"""
from datetime import datetime

from fastapi import APIRouter, HTTPException
from sqlmodel import select

from app.api.deps import OwnerOrAdmin, SessionDep
from app.models.contract_modality import ContractModality
from app.schemas.contract_modality import ContractModalityCreate, ContractModalityRead, ContractModalityUpdate

router = APIRouter()

_DEFAULT_LABELS = [
    "VIP – 1 aula semanal",
    "VIP – 2 aulas semanais",
    "Dupla – 1 aula semanal",
    "Small Group – 1 aula semanal (4 a 6 alunos)",
]


def _seed_defaults(tenant_id: int, session) -> list[ContractModality]:
    # Re-check inside the same transaction to guard against concurrent first requests.
    existing = session.exec(
        select(ContractModality).where(ContractModality.tenant_id == tenant_id)
    ).first()
    if existing:
        return session.exec(
            select(ContractModality)
            .where(ContractModality.tenant_id == tenant_id)
            .order_by(ContractModality.sort_order, ContractModality.id)
        ).all()
    rows = [
        ContractModality(tenant_id=tenant_id, label=label, sort_order=i)
        for i, label in enumerate(_DEFAULT_LABELS)
    ]
    session.add_all(rows)
    session.commit()
    for r in rows:
        session.refresh(r)
    return rows


# ---------------------------------------------------------------------------
# List (lazy seed)
# ---------------------------------------------------------------------------

@router.get("/", response_model=list[ContractModalityRead])
def list_modalities(user: OwnerOrAdmin, session: SessionDep):
    rows = session.exec(
        select(ContractModality)
        .where(ContractModality.tenant_id == user.tenant_id)
        .order_by(ContractModality.sort_order, ContractModality.id)
    ).all()
    if not rows:
        rows = _seed_defaults(user.tenant_id, session)
    return rows


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

@router.post("/", response_model=ContractModalityRead, status_code=201)
def create_modality(payload: ContractModalityCreate, user: OwnerOrAdmin, session: SessionDep):
    existing = session.exec(
        select(ContractModality).where(
            ContractModality.tenant_id == user.tenant_id,
            ContractModality.label == payload.label,
        )
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Modalidade '{payload.label}' já existe.")
    row = ContractModality(
        tenant_id=user.tenant_id,
        label=payload.label,
        is_active=payload.is_active,
        sort_order=payload.sort_order,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Update
# ---------------------------------------------------------------------------

@router.patch("/{modality_id}", response_model=ContractModalityRead)
def update_modality(modality_id: int, payload: ContractModalityUpdate, user: OwnerOrAdmin, session: SessionDep):
    row = session.exec(
        select(ContractModality).where(
            ContractModality.id == modality_id,
            ContractModality.tenant_id == user.tenant_id,
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Modalidade não encontrada.")
    if payload.label is not None:
        row.label = payload.label
    if payload.is_active is not None:
        row.is_active = payload.is_active
    if payload.sort_order is not None:
        row.sort_order = payload.sort_order
    row.updated_at = datetime.utcnow()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

@router.delete("/{modality_id}", status_code=204)
def delete_modality(modality_id: int, user: OwnerOrAdmin, session: SessionDep):
    row = session.exec(
        select(ContractModality).where(
            ContractModality.id == modality_id,
            ContractModality.tenant_id == user.tenant_id,
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Modalidade não encontrada.")
    session.delete(row)
    session.commit()
