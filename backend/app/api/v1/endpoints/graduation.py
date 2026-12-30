"""
Graduação (Módulo 3) — fatia 1: escada configurável + histórico + promoção + elegibilidade.

  GET    /graduation/ranks?modality=            escada da modalidade (lazy-seed BJJ)
  POST   /graduation/ranks                       cria rank
  PATCH  /graduation/ranks/{id}                  edita rank
  DELETE /graduation/ranks/{id}                  remove rank (histórico usa snapshot, fica intacto)
  GET    /graduation/students/{id}/history?modality=      timeline + rank atual
  GET    /graduation/students/{id}/eligibility?modality=  progresso quant. + qualitativo (não promove)
  GET    /graduation/eligible?modality=                  fila: alunos que bateram o quantitativo
  POST   /graduation/students/{id}/promote               registra promoção (aprovação do mestre)
  POST   /graduation/students/{id}/requirements          marca requisito qualitativo cumprido
  DELETE /graduation/students/{id}/requirements          desmarca requisito qualitativo

Gating no router (_STAFF: OWNER/ADMIN/TEACHER). Isolamento: toda query filtra tenant_id.
A promoção da modalidade principal sincroniza o Student.belt legado (fatia 2).
"""
import json
import re
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.core.timezone import today_sp
from app.models.graduation import Graduation, GraduationRank, GraduationRequirementCheck
from app.models.group_class import Attendance, GroupClass
from app.models.student import Belt, Student
from app.schemas.graduation import (
    CurrentRank,
    Eligibility,
    GraduationHistory,
    GraduationRead,
    PromoteRequest,
    RankCreate,
    RankRead,
    RankUpdate,
    RequirementCheckRequest,
    RequirementStatus,
)

router = APIRouter()

# Escada padrão só do BJJ (lazy-seed). Demais modalidades: a escola configura — o
# plano é explícito em não impor sequência universal. (name, order, max_degrees).
_DEFAULT_LADDERS: dict[str, list[tuple[str, int, int]]] = {
    "jiu_jitsu": [
        ("Faixa Branca", 0, 4),
        ("Faixa Azul", 1, 4),
        ("Faixa Roxa", 2, 4),
        ("Faixa Marrom", 3, 4),
        ("Faixa Preta", 4, 6),
    ],
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_student(student_id: int, tenant_id: int, session) -> Student:
    s = session.exec(
        select(Student).where(Student.id == student_id, Student.tenant_id == tenant_id)
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Aluno não encontrado.")
    return s


def _current_graduation(student_id: int, tenant_id: int, modality: str, session) -> Graduation | None:
    """Rank atual = graduação de maior ordem (desempate: data e id mais recentes)."""
    return session.exec(
        select(Graduation)
        .where(
            Graduation.student_id == student_id,
            Graduation.tenant_id == tenant_id,
            Graduation.modality == modality,
        )
        .order_by(Graduation.rank_order.desc(), Graduation.graduated_on.desc(), Graduation.id.desc())
    ).first()


def _count_classes_since(student_id: int, tenant_id: int, modality: str, since: date | None, session) -> int:
    q = (
        select(func.count(Attendance.id))
        .join(GroupClass, GroupClass.id == Attendance.class_id)
        .where(
            Attendance.tenant_id == tenant_id,
            Attendance.student_id == student_id,
            Attendance.present == True,  # noqa: E712
            GroupClass.modality == modality,
        )
    )
    if since is not None:
        q = q.where(Attendance.class_date > since)
    return session.exec(q).one()


def _months_between(start: date, end: date) -> int:
    m = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        m -= 1
    return max(m, 0)


def _belt_from_rank_name(name: str) -> Belt | None:
    """Deriva o enum Belt legado do nome do rank, casando a cor como palavra inteira
    (ex.: 'Faixa Azul' → Belt.AZUL). Nome sem cor conhecida → None (não sincroniza).
    shortcut: só cores do enum Belt; modalidades com faixas fora dessas cores (dan, kyu)
    não sincronizam o belt legado — upgrade = graduação por modalidade no próprio Student."""
    words = set(re.findall(r"[a-zá-ú]+", name.lower()))
    return next((b for b in Belt if b.value in words), None)


def _ladder(tenant_id: int, modality: str, session) -> list[GraduationRank]:
    return session.exec(
        select(GraduationRank)
        .where(GraduationRank.tenant_id == tenant_id, GraduationRank.modality == modality)
        .order_by(GraduationRank.order)
    ).all()


# ---------------------------------------------------------------------------
# Escada (ranks) — CRUD
# ---------------------------------------------------------------------------

@router.get("/ranks", response_model=list[RankRead])
def list_ranks(user: CurrentUser, session: SessionDep, modality: str = Query(...)):
    rows = _ladder(user.tenant_id, modality, session)
    if not rows and modality in _DEFAULT_LADDERS:
        rows = _seed_ladder(user.tenant_id, modality, session)
    return rows


def _seed_ladder(tenant_id: int, modality: str, session) -> list[GraduationRank]:
    # Re-check na mesma transação contra corrida de duas primeiras requisições.
    if session.exec(
        select(GraduationRank).where(
            GraduationRank.tenant_id == tenant_id, GraduationRank.modality == modality
        )
    ).first():
        return _ladder(tenant_id, modality, session)
    for name, order, max_degrees in _DEFAULT_LADDERS[modality]:
        session.add(GraduationRank(
            tenant_id=tenant_id, modality=modality, name=name, order=order, max_degrees=max_degrees,
        ))
    session.commit()
    return _ladder(tenant_id, modality, session)


@router.post("/ranks", response_model=RankRead, status_code=201)
def create_rank(payload: RankCreate, user: CurrentUser, session: SessionDep):
    clash = session.exec(
        select(GraduationRank).where(
            GraduationRank.tenant_id == user.tenant_id,
            GraduationRank.modality == payload.modality.value,
            GraduationRank.order == payload.order,
        )
    ).first()
    if clash:
        raise HTTPException(status_code=409, detail=f"Já existe um rank na posição {payload.order} desta modalidade.")
    row = GraduationRank(
        tenant_id=user.tenant_id,
        modality=payload.modality.value,
        name=payload.name,
        order=payload.order,
        max_degrees=payload.max_degrees,
        min_classes=payload.min_classes,
        min_months=payload.min_months,
        requirements=json.dumps(payload.requirements) if payload.requirements else None,
        is_active=payload.is_active,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.patch("/ranks/{rank_id}", response_model=RankRead)
def update_rank(rank_id: int, payload: RankUpdate, user: CurrentUser, session: SessionDep):
    row = session.exec(
        select(GraduationRank).where(
            GraduationRank.id == rank_id, GraduationRank.tenant_id == user.tenant_id
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Rank não encontrado.")
    if payload.order is not None and payload.order != row.order:
        clash = session.exec(
            select(GraduationRank).where(
                GraduationRank.tenant_id == user.tenant_id,
                GraduationRank.modality == row.modality,
                GraduationRank.order == payload.order,
                GraduationRank.id != rank_id,
            )
        ).first()
        if clash:
            raise HTTPException(status_code=409, detail=f"Já existe um rank na posição {payload.order} desta modalidade.")
        row.order = payload.order
    for field in ("name", "max_degrees", "min_classes", "min_months", "is_active"):
        val = getattr(payload, field)
        if val is not None:
            setattr(row, field, val)
    if payload.requirements is not None:        # [] limpa a lista; omitido mantém
        row.requirements = json.dumps(payload.requirements) if payload.requirements else None
    row.updated_at = datetime.utcnow()
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


@router.delete("/ranks/{rank_id}", status_code=204)
def delete_rank(rank_id: int, user: CurrentUser, session: SessionDep):
    row = session.exec(
        select(GraduationRank).where(
            GraduationRank.id == rank_id, GraduationRank.tenant_id == user.tenant_id
        )
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="Rank não encontrado.")
    # Histórico (Graduation) guarda snapshot de nome/ordem — remover o rank não o afeta.
    session.delete(row)
    session.commit()


# ---------------------------------------------------------------------------
# Histórico, elegibilidade e promoção
# ---------------------------------------------------------------------------

def _current_rank_schema(g: Graduation | None) -> CurrentRank | None:
    if not g:
        return None
    return CurrentRank(rank_name=g.rank_name, rank_order=g.rank_order, degree=g.degree, graduated_on=g.graduated_on)


@router.get("/students/{student_id}/history", response_model=GraduationHistory)
def student_history(student_id: int, user: CurrentUser, session: SessionDep, modality: str = Query(...)):
    _get_student(student_id, user.tenant_id, session)
    rows = session.exec(
        select(Graduation)
        .where(
            Graduation.student_id == student_id,
            Graduation.tenant_id == user.tenant_id,
            Graduation.modality == modality,
        )
        .order_by(Graduation.graduated_on.desc(), Graduation.id.desc())
    ).all()
    current = _current_graduation(student_id, user.tenant_id, modality, session)
    return GraduationHistory(
        student_id=student_id,
        modality=modality,
        current=_current_rank_schema(current),
        history=[GraduationRead.model_validate(r) for r in rows],
    )


def _compute_eligibility(student: Student, ladder: list[GraduationRank], tenant_id: int, modality: str, session) -> Eligibility:
    """Progresso quantitativo de um aluno rumo ao próximo rank. `ladder` já filtrada
    por is_active e passada pronta para que a listagem a carregue uma só vez."""
    current = _current_graduation(student.id, tenant_id, modality, session)

    # Próximo rank = primeiro da escada com ordem > ordem atual (ou o primeiro, se nunca graduou).
    current_order = current.rank_order if current else None
    next_rank = next((r for r in ladder if current_order is None or r.order > current_order), None)

    since = current.graduated_on if current else None
    counted = _count_classes_since(student.id, tenant_id, modality, since, session)
    months_in = _months_between(current.graduated_on, today_sp()) if current else None

    min_classes = next_rank.min_classes if next_rank else None
    min_months = next_rank.min_months if next_rank else None
    classes_remaining = max((min_classes or 0) - counted, 0) if min_classes is not None else None
    classes_ok = min_classes is None or counted >= min_classes
    months_ok = min_months is None or (months_in is not None and months_in >= min_months)

    # Qualitativo: rótulos exigidos pelo próximo rank x o que o aluno já cumpriu (checks).
    labels = json.loads(next_rank.requirements) if (next_rank and next_rank.requirements) else []
    done = _checked_labels(student.id, tenant_id, next_rank.id, session) if (next_rank and labels) else set()
    req_status = [RequirementStatus(label=l, done=l in done) for l in labels]
    qualitative_met = all(r.done for r in req_status)       # True quando não há requisitos

    return Eligibility(
        student_id=student.id,
        student_name=student.full_name,
        modality=modality,
        current=_current_rank_schema(current),
        next_rank_name=next_rank.name if next_rank else None,
        classes_counted=counted,
        min_classes=min_classes,
        classes_remaining=classes_remaining,
        months_in_current=months_in,
        min_months=min_months,
        quantitative_met=bool(next_rank) and classes_ok and months_ok,
        requirements=req_status,
        qualitative_met=qualitative_met,
    )


def _checked_labels(student_id: int, tenant_id: int, rank_id: int, session) -> set[str]:
    rows = session.exec(
        select(GraduationRequirementCheck.label).where(
            GraduationRequirementCheck.tenant_id == tenant_id,
            GraduationRequirementCheck.student_id == student_id,
            GraduationRequirementCheck.rank_id == rank_id,
        )
    ).all()
    return set(rows)


@router.get("/students/{student_id}/eligibility", response_model=Eligibility)
def student_eligibility(student_id: int, user: CurrentUser, session: SessionDep, modality: str = Query(...)):
    student = _get_student(student_id, user.tenant_id, session)
    ladder = [r for r in _ladder(user.tenant_id, modality, session) if r.is_active]
    return _compute_eligibility(student, ladder, user.tenant_id, modality, session)


@router.get("/eligible", response_model=list[Eligibility])
def eligible_students(user: CurrentUser, session: SessionDep, modality: str = Query(...)):
    """Fila de promoção: alunos da modalidade que já bateram o requisito quantitativo.
    Não promove — é o mestre quem revisa e aprova. Filtra pela modalidade principal
    do aluno (Student.modality), coerente com o sync de belt da fatia 2.
    shortcut: varre os alunos ativos em Python (dojo é pequeno); se um tenant passar de
    milhares de alunos, trocar por agregação em SQL."""
    ladder = [r for r in _ladder(user.tenant_id, modality, session) if r.is_active]
    students = session.exec(
        select(Student).where(Student.tenant_id == user.tenant_id, Student.is_active == True)  # noqa: E712
    ).all()
    out = [
        _compute_eligibility(s, ladder, user.tenant_id, modality, session)
        for s in students if s.modality.value == modality
    ]
    return [e for e in out if e.quantitative_met]


@router.post("/students/{student_id}/promote", response_model=GraduationRead, status_code=201)
def promote(student_id: int, payload: PromoteRequest, user: CurrentUser, session: SessionDep):
    student = _get_student(student_id, user.tenant_id, session)
    rank = session.exec(
        select(GraduationRank).where(
            GraduationRank.id == payload.rank_id,
            GraduationRank.tenant_id == user.tenant_id,
            GraduationRank.modality == payload.modality.value,
        )
    ).first()
    if not rank:
        raise HTTPException(status_code=400, detail="Rank inválido para esta modalidade/escola.")
    if payload.degree > rank.max_degrees:
        raise HTTPException(status_code=400, detail=f"Grau {payload.degree} acima do máximo ({rank.max_degrees}) deste rank.")

    grad = Graduation(
        tenant_id=user.tenant_id,
        student_id=student_id,
        modality=payload.modality.value,
        rank_name=rank.name,
        rank_order=rank.order,
        degree=payload.degree,
        graduated_on=payload.graduated_on or today_sp(),
        approved_by=user.id,
        notes=payload.notes,
    )
    session.add(grad)

    # Sincroniza o belt legado (dashboard/certificado/portal) só da modalidade
    # principal do aluno. Usa o rank ATUAL (maior ordem) p/ não rebaixar o belt ao
    # registrar um histórico antigo; order igual (ex.: só sobe grau) usa o novo.
    if student.modality.value == payload.modality.value:
        prev = _current_graduation(student_id, user.tenant_id, payload.modality.value, session)
        current_name = grad.rank_name if prev is None or grad.rank_order >= prev.rank_order else prev.rank_name
        belt = _belt_from_rank_name(current_name)
        if belt and student.belt != belt:
            student.belt = belt
            student.belt_updated_at = datetime.utcnow()
            session.add(student)

    session.commit()
    session.refresh(grad)
    return grad


def _rank_for_requirement(payload: RequirementCheckRequest, tenant_id: int, session) -> GraduationRank:
    rank = session.exec(
        select(GraduationRank).where(
            GraduationRank.id == payload.rank_id, GraduationRank.tenant_id == tenant_id
        )
    ).first()
    if not rank:
        raise HTTPException(status_code=404, detail="Rank não encontrado.")
    labels = json.loads(rank.requirements) if rank.requirements else []
    if payload.label not in labels:
        raise HTTPException(status_code=400, detail="Requisito não pertence a este rank.")
    return rank


@router.post("/students/{student_id}/requirements", status_code=204)
def check_requirement(student_id: int, payload: RequirementCheckRequest, user: CurrentUser, session: SessionDep):
    """Marca um requisito qualitativo como cumprido. Idempotente."""
    _get_student(student_id, user.tenant_id, session)
    _rank_for_requirement(payload, user.tenant_id, session)
    exists = session.exec(
        select(GraduationRequirementCheck).where(
            GraduationRequirementCheck.tenant_id == user.tenant_id,
            GraduationRequirementCheck.student_id == student_id,
            GraduationRequirementCheck.rank_id == payload.rank_id,
            GraduationRequirementCheck.label == payload.label,
        )
    ).first()
    if exists:
        return
    session.add(GraduationRequirementCheck(
        tenant_id=user.tenant_id, student_id=student_id, rank_id=payload.rank_id,
        label=payload.label, checked_by=user.id,
    ))
    session.commit()


@router.delete("/students/{student_id}/requirements", status_code=204)
def uncheck_requirement(student_id: int, payload: RequirementCheckRequest, user: CurrentUser, session: SessionDep):
    """Desmarca um requisito qualitativo. Idempotente (ausente → nada a fazer)."""
    _get_student(student_id, user.tenant_id, session)
    row = session.exec(
        select(GraduationRequirementCheck).where(
            GraduationRequirementCheck.tenant_id == user.tenant_id,
            GraduationRequirementCheck.student_id == student_id,
            GraduationRequirementCheck.rank_id == payload.rank_id,
            GraduationRequirementCheck.label == payload.label,
        )
    ).first()
    if row:
        session.delete(row)
        session.commit()
