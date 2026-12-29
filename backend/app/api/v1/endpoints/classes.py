"""
Turmas coletivas (Módulo 2 — Frequência) + chamada.

  POST   /classes/                       cria turma
  GET    /classes/                       lista turmas (filtros: modality, is_active)
  GET    /classes/{id}                   turma + roster
  PATCH  /classes/{id}                   edita turma
  DELETE /classes/{id}                   exclui turma (bloqueado se há histórico de presença)
  POST   /classes/{id}/students          adiciona alunos ao roster
  DELETE /classes/{id}/students/{sid}    remove aluno do roster
  POST   /classes/{id}/attendance        chamada (upsert por data)
  GET    /classes/{id}/attendance?date=  chamada de uma data

Gating no router (prefix /classes, dependencies=_STAFF): OWNER/ADMIN/TEACHER.
Isolamento: toda query filtra por tenant_id do usuário.
"""
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Query
from sqlmodel import select

from app.api.deps import CurrentUser, SessionDep
from app.models.group_class import Attendance, ClassEnrollment, GroupClass
from app.models.student import Student
from app.models.user import User, UserRole
from app.schemas.group_class import (
    AttendanceBulk,
    AttendanceRead,
    ChamadaRead,
    EnrollStudents,
    GroupClassCreate,
    GroupClassDetail,
    GroupClassRead,
    GroupClassUpdate,
    RosterMember,
)

router = APIRouter()

_TEACHING_ROLES = {UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER}


def _get_class(class_id: int, tenant_id: int, session) -> GroupClass:
    gc = session.exec(
        select(GroupClass).where(GroupClass.id == class_id, GroupClass.tenant_id == tenant_id)
    ).first()
    if not gc:
        raise HTTPException(status_code=404, detail="Turma não encontrada.")
    return gc


def _student_count(class_id: int, tenant_id: int, session) -> int:
    from sqlalchemy import func

    return session.exec(
        select(func.count(ClassEnrollment.id)).where(
            ClassEnrollment.class_id == class_id, ClassEnrollment.tenant_id == tenant_id
        )
    ).one()


def _to_read(gc: GroupClass, session) -> GroupClassRead:
    data = GroupClassRead.model_validate(gc)
    data.student_count = _student_count(gc.id, gc.tenant_id, session)
    return data


def _validate_teacher(teacher_id: int, tenant_id: int, session) -> None:
    teacher = session.exec(
        select(User).where(User.id == teacher_id, User.tenant_id == tenant_id)
    ).first()
    if not teacher or teacher.role not in _TEACHING_ROLES:
        raise HTTPException(status_code=400, detail="Professor inválido para esta escola.")


# ---------------------------------------------------------------------------
# Turma — CRUD
# ---------------------------------------------------------------------------

@router.post("/", response_model=GroupClassRead, status_code=201)
def create_class(payload: GroupClassCreate, user: CurrentUser, session: SessionDep):
    if payload.teacher_id is not None:
        _validate_teacher(payload.teacher_id, user.tenant_id, session)
    gc = GroupClass(
        tenant_id=user.tenant_id,
        name=payload.name,
        modality=payload.modality.value,
        teacher_id=payload.teacher_id,
        weekday=payload.weekday,
        start_time=payload.start_time,
        is_active=payload.is_active,
    )
    session.add(gc)
    session.commit()
    session.refresh(gc)
    return _to_read(gc, session)


@router.get("/", response_model=list[GroupClassRead])
def list_classes(
    user: CurrentUser,
    session: SessionDep,
    modality: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
):
    q = select(GroupClass).where(GroupClass.tenant_id == user.tenant_id)
    if modality is not None:
        q = q.where(GroupClass.modality == modality)
    if is_active is not None:
        q = q.where(GroupClass.is_active == is_active)
    q = q.order_by(GroupClass.name)
    return [_to_read(gc, session) for gc in session.exec(q).all()]


@router.get("/{class_id}", response_model=GroupClassDetail)
def get_class(class_id: int, user: CurrentUser, session: SessionDep):
    gc = _get_class(class_id, user.tenant_id, session)
    rows = session.exec(
        select(Student)
        .join(ClassEnrollment, ClassEnrollment.student_id == Student.id)
        .where(ClassEnrollment.class_id == class_id, ClassEnrollment.tenant_id == user.tenant_id)
        .order_by(Student.full_name)
    ).all()
    detail = GroupClassDetail.model_validate(gc)
    detail.student_count = len(rows)
    detail.roster = [
        RosterMember(
            student_id=s.id,
            full_name=s.full_name,
            belt=s.belt.value if s.belt else None,
            status=s.status.value if s.status else None,
        )
        for s in rows
    ]
    return detail


@router.patch("/{class_id}", response_model=GroupClassRead)
def update_class(class_id: int, payload: GroupClassUpdate, user: CurrentUser, session: SessionDep):
    gc = _get_class(class_id, user.tenant_id, session)
    if payload.teacher_id is not None:
        _validate_teacher(payload.teacher_id, user.tenant_id, session)
        gc.teacher_id = payload.teacher_id
    if payload.name is not None:
        gc.name = payload.name
    if payload.modality is not None:
        gc.modality = payload.modality.value
    if payload.weekday is not None:
        gc.weekday = payload.weekday
    if payload.start_time is not None:
        gc.start_time = payload.start_time
    if payload.is_active is not None:
        gc.is_active = payload.is_active
    gc.updated_at = datetime.utcnow()
    session.add(gc)
    session.commit()
    session.refresh(gc)
    return _to_read(gc, session)


@router.delete("/{class_id}", status_code=204)
def delete_class(class_id: int, user: CurrentUser, session: SessionDep):
    gc = _get_class(class_id, user.tenant_id, session)
    has_attendance = session.exec(
        select(Attendance.id).where(Attendance.class_id == class_id, Attendance.tenant_id == user.tenant_id)
    ).first()
    if has_attendance:
        # Preserva o histórico que alimenta frequência/graduação. Desative em vez de excluir.
        raise HTTPException(status_code=409, detail="Turma com histórico de presença não pode ser excluída. Desative-a.")
    for enr in session.exec(
        select(ClassEnrollment).where(ClassEnrollment.class_id == class_id, ClassEnrollment.tenant_id == user.tenant_id)
    ).all():
        session.delete(enr)
    session.delete(gc)
    session.commit()


# ---------------------------------------------------------------------------
# Roster
# ---------------------------------------------------------------------------

@router.post("/{class_id}/students", response_model=GroupClassDetail, status_code=201)
def add_students(class_id: int, payload: EnrollStudents, user: CurrentUser, session: SessionDep):
    _get_class(class_id, user.tenant_id, session)
    # Só matricula alunos ativos desta escola; ignora os que já estão no roster.
    valid_ids = set(session.exec(
        select(Student.id).where(
            Student.id.in_(payload.student_ids),
            Student.tenant_id == user.tenant_id,
            Student.is_active == True,  # noqa: E712
        )
    ).all())
    missing = [sid for sid in payload.student_ids if sid not in valid_ids]
    if missing:
        raise HTTPException(status_code=400, detail=f"Alunos inexistentes ou inativos nesta escola: {missing}")
    already = set(session.exec(
        select(ClassEnrollment.student_id).where(
            ClassEnrollment.class_id == class_id, ClassEnrollment.tenant_id == user.tenant_id
        )
    ).all())
    for sid in payload.student_ids:
        if sid not in already:
            session.add(ClassEnrollment(tenant_id=user.tenant_id, class_id=class_id, student_id=sid))
    session.commit()
    return get_class(class_id, user, session)


@router.delete("/{class_id}/students/{student_id}", status_code=204)
def remove_student(class_id: int, student_id: int, user: CurrentUser, session: SessionDep):
    _get_class(class_id, user.tenant_id, session)
    enr = session.exec(
        select(ClassEnrollment).where(
            ClassEnrollment.class_id == class_id,
            ClassEnrollment.student_id == student_id,
            ClassEnrollment.tenant_id == user.tenant_id,
        )
    ).first()
    if not enr:
        raise HTTPException(status_code=404, detail="Aluno não está matriculado nesta turma.")
    session.delete(enr)
    session.commit()


# ---------------------------------------------------------------------------
# Chamada (presença)
# ---------------------------------------------------------------------------

@router.post("/{class_id}/attendance", response_model=ChamadaRead, status_code=201)
def mark_attendance(class_id: int, payload: AttendanceBulk, user: CurrentUser, session: SessionDep):
    _get_class(class_id, user.tenant_id, session)
    enrolled = set(session.exec(
        select(ClassEnrollment.student_id).where(
            ClassEnrollment.class_id == class_id, ClassEnrollment.tenant_id == user.tenant_id
        )
    ).all())
    if not enrolled:
        raise HTTPException(status_code=400, detail="Turma sem alunos matriculados.")
    not_enrolled = [r.student_id for r in payload.records if r.student_id not in enrolled]
    if not_enrolled:
        raise HTTPException(status_code=400, detail=f"Alunos não matriculados nesta turma: {not_enrolled}")

    # Upsert: uma linha por (turma, aluno, data). Refazer a chamada do dia atualiza present.
    existing = {
        a.student_id: a
        for a in session.exec(
            select(Attendance).where(
                Attendance.class_id == class_id,
                Attendance.tenant_id == user.tenant_id,
                Attendance.class_date == payload.class_date,
            )
        ).all()
    }
    seen: dict[int, bool] = {}
    for rec in payload.records:
        seen[rec.student_id] = rec.present  # última ocorrência vence se duplicada
    for sid, present in seen.items():
        row = existing.get(sid)
        if row:
            row.present = present
            row.updated_at = datetime.utcnow()
            session.add(row)
        else:
            session.add(Attendance(
                tenant_id=user.tenant_id,
                class_id=class_id,
                student_id=sid,
                class_date=payload.class_date,
                present=present,
                recorded_by=user.id,
            ))
    session.commit()
    return _read_chamada(class_id, user.tenant_id, payload.class_date, session)


@router.get("/{class_id}/attendance", response_model=ChamadaRead)
def get_attendance(class_id: int, user: CurrentUser, session: SessionDep, date: date = Query(...)):
    _get_class(class_id, user.tenant_id, session)
    return _read_chamada(class_id, user.tenant_id, date, session)


def _read_chamada(class_id: int, tenant_id: int, class_date: date, session) -> ChamadaRead:
    rows = session.exec(
        select(Attendance).where(
            Attendance.class_id == class_id,
            Attendance.tenant_id == tenant_id,
            Attendance.class_date == class_date,
        )
    ).all()
    return ChamadaRead(
        class_id=class_id,
        class_date=class_date,
        records=[AttendanceRead(student_id=a.student_id, present=a.present) for a in rows],
    )
