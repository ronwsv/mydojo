"""
Módulo 8 — Gestão de Usuários (Equipe)

Recursos:
  - Listar, criar, editar e desativar membros da equipe (ADMIN/TEACHER)
  - Alteração de papel (role) — exclusivo OWNER
  - Reset de senha por administrador → retorna senha temporária uma única vez
  - Troca de senha pelo próprio usuário (requer senha atual)
  - Auto-service: PATCH /users/me, POST /users/me/change-password

Regras de acesso:
  - OWNER: acesso total (criar ADMINs, mudar roles, desativar qualquer usuário)
  - ADMIN: criar/editar TEACHERs; não pode criar ADMINs nem alterar roles
  - TEACHER: apenas editar o próprio perfil e trocar a própria senha
  - Limite de usuários por plano verificado na criação (max_users do Tenant)
"""

import logging
import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import func, select

from app.api.deps import CurrentUser, SessionDep
from app.core.security import get_password_hash, verify_password
from app.models.tenant import Tenant
from app.models.user import User, UserRole
from app.schemas.users import (
    ChangePasswordRequest,
    PasswordResetResponse,
    RoleUpdate,
    StaffCreate,
    StaffCreateResponse,
    StaffUpdate,
    UserRead,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_STAFF_ROLES = {UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER, UserRole.ACCOUNTANT}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_user_or_404(user_id: int, tenant_id: int, session) -> User:
    user = session.exec(
        select(User).where(User.id == user_id, User.tenant_id == tenant_id)
    ).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    return user


def _assert_not_owner_target(target: User) -> None:
    """Impede operações destrutivas no OWNER do tenant."""
    if target.role == UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Não é possível modificar o OWNER do tenant por este endpoint.",
        )


def _check_user_limit(tenant_id: int, session) -> None:
    """Lança 402 se o tenant atingiu o limite de usuários do plano."""
    tenant = session.exec(
        select(Tenant).where(Tenant.id == tenant_id).with_for_update()
    ).first()
    if tenant is None:
        raise HTTPException(status_code=500, detail="Tenant não encontrado.")

    if tenant.max_users is None:
        return  # PRO: ilimitado

    active_staff: int = session.exec(
        select(func.count(User.id)).where(
            User.tenant_id == tenant_id,
            User.is_active == True,
            User.role.in_([UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER]),
            # ACCOUNTANT não conta no limite do plano
        )
    ).one()

    if active_staff >= tenant.max_users:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Limite de {tenant.max_users} usuário(s) atingido pelo plano atual. "
                "Faça upgrade para adicionar mais membros à equipe."
            ),
        )


def _require_can_manage(current_user: User, target_role: UserRole) -> None:
    """
    Verifica se current_user pode gerenciar um usuário com target_role.
    - OWNER: pode gerenciar ADMIN, TEACHER e ACCOUNTANT
    - ADMIN: pode gerenciar apenas TEACHER
    - TEACHER: não pode gerenciar ninguém
    """
    if current_user.role == UserRole.OWNER:
        return
    if current_user.role == UserRole.ADMIN and target_role == UserRole.TEACHER:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Permissão insuficiente para gerenciar este usuário.",
    )


def _generate_temp_password() -> str:
    """Gera senha temporária segura de 16 caracteres (URL-safe base64)."""
    return secrets.token_urlsafe(12)


# ---------------------------------------------------------------------------
# Auto-service — usuário atual
# ---------------------------------------------------------------------------

@router.patch("/me", response_model=UserRead)
def update_me(body: StaffUpdate, current_user: CurrentUser, session: SessionDep):
    """Atualiza o próprio perfil (nome, telefone, avatar). Disponível a todos."""
    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(current_user, field, value)
    current_user.updated_at = datetime.utcnow()
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return current_user


@router.post("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_own_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Troca a própria senha. Requer confirmação da senha atual.
    Disponível a todos os usuários autenticados.
    """
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Senha atual incorreta.",
        )
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A nova senha deve ser diferente da senha atual.",
        )

    current_user.hashed_password = get_password_hash(body.new_password)
    current_user.must_change_password = False
    current_user.updated_at = datetime.utcnow()
    session.add(current_user)
    session.commit()


# ---------------------------------------------------------------------------
# Listagem e detalhes
# ---------------------------------------------------------------------------

@router.get("/", response_model=list[UserRead])
def list_users(
    current_user: CurrentUser,
    session: SessionDep,
    role: Optional[UserRole] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    skip: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
):
    """
    Lista membros da equipe do tenant (exclui STUDENT).
    TEACHER: vê apenas a si mesmo.
    OWNER/ADMIN: vê toda a equipe.
    """
    if role == UserRole.STUDENT:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Alunos são gerenciados pelo módulo de alunos.",
        )

    query = select(User).where(
        User.tenant_id == current_user.tenant_id,
        User.role.in_([UserRole.OWNER, UserRole.ADMIN, UserRole.TEACHER, UserRole.ACCOUNTANT]),
    )

    if current_user.role in (UserRole.TEACHER, UserRole.ACCOUNTANT):
        query = query.where(User.id == current_user.id)
    else:
        if role is not None:
            query = query.where(User.role == role)
        if is_active is not None:
            query = query.where(User.is_active == is_active)

    query = query.order_by(User.full_name).offset(skip).limit(limit)
    return session.exec(query).all()


@router.get("/{user_id}", response_model=UserRead)
def get_user(user_id: int, current_user: CurrentUser, session: SessionDep):
    """
    Retorna detalhes de um usuário.
    TEACHER: apenas o próprio perfil.
    OWNER/ADMIN: qualquer membro da equipe.
    """
    if current_user.role == UserRole.TEACHER and user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")
    return _get_user_or_404(user_id, current_user.tenant_id, session)


# ---------------------------------------------------------------------------
# Criação
# ---------------------------------------------------------------------------

@router.post("/", response_model=StaffCreateResponse, status_code=status.HTTP_201_CREATED)
def create_user(body: StaffCreate, current_user: CurrentUser, session: SessionDep):
    """
    Cria novo membro da equipe.
    - OWNER: pode criar ADMIN e TEACHER
    - ADMIN: pode criar apenas TEACHER
    - Verifica limite de usuários do plano antes de criar
    """
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso negado.")

    # ADMIN só pode criar TEACHER
    if current_user.role == UserRole.ADMIN and body.role != UserRole.TEACHER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="ADMIN só pode criar usuários com papel TEACHER.",
        )

    # ACCOUNTANT não conta no limite do plano — pula verificação
    if body.role != UserRole.ACCOUNTANT:
        _check_user_limit(current_user.tenant_id, session)

    # Gera senha temporária se não fornecida
    temp_password: Optional[str] = None
    if body.password is None:
        temp_password = _generate_temp_password()
        raw_password = temp_password
    else:
        raw_password = body.password

    user = User(
        email=body.email,
        full_name=body.full_name,
        hashed_password=get_password_hash(raw_password),
        role=body.role,
        phone=body.phone,
        tenant_id=current_user.tenant_id,
        # Já nasce verificado: o login exige is_verified e nada envia e-mail de
        # verificação para quem é criado aqui — o usuário ficava travado em
        # "E-mail não verificado". O e-mail foi informado pelo dono/admin, e o
        # acesso depende da senha temporária que só ele repassa.
        is_verified=True,
        verified_at=datetime.utcnow(),
        must_change_password=True,  # a senha foi definida por quem criou: troca no 1º acesso
    )
    session.add(user)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este e-mail já está cadastrado na plataforma.",
        )

    session.refresh(user)
    logger.info(
        "Usuário criado: id=%d role=%s por user_id=%d tenant_id=%d",
        user.id, user.role, current_user.id, current_user.tenant_id,
    )

    # model_validate não aceita `update=` (Pydantic 2) — o usuário era gravado e a
    # resposta quebrava com 500, sumindo com a senha temporária.
    return StaffCreateResponse.model_validate(user).model_copy(update={"temp_password": temp_password})


# ---------------------------------------------------------------------------
# Atualização de perfil
# ---------------------------------------------------------------------------

@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: int,
    body: StaffUpdate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Atualiza perfil de um usuário (nome, telefone, avatar).
    - Usuário pode editar o próprio perfil
    - OWNER/ADMIN podem editar qualquer membro da equipe (respeitando hierarquia)
    """
    target = _get_user_or_404(user_id, current_user.tenant_id, session)

    is_self = (current_user.id == user_id)
    if not is_self:
        _require_can_manage(current_user, target.role)

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(target, field, value)
    target.updated_at = datetime.utcnow()
    session.add(target)
    session.commit()
    session.refresh(target)
    return target


# ---------------------------------------------------------------------------
# Alteração de papel
# ---------------------------------------------------------------------------

@router.patch("/{user_id}/role", response_model=UserRead)
def update_role(
    user_id: int,
    body: RoleUpdate,
    current_user: CurrentUser,
    session: SessionDep,
):
    """
    Altera o papel (role) de um usuário.
    Exclusivo OWNER. Não é possível alterar o papel do próprio OWNER.
    """
    if current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o OWNER pode alterar papéis de usuários.",
        )

    target = _get_user_or_404(user_id, current_user.tenant_id, session)

    # Self-check antes do _assert_not_owner_target para exibir mensagem mais clara
    if target.id == current_user.id:
        raise HTTPException(
            status_code=400,
            detail="O OWNER não pode alterar o próprio papel.",
        )

    _assert_not_owner_target(target)

    target.role = body.role
    target.updated_at = datetime.utcnow()
    session.add(target)
    session.commit()
    session.refresh(target)
    return target


# ---------------------------------------------------------------------------
# Ativação / Desativação
# ---------------------------------------------------------------------------

@router.post("/{user_id}/deactivate", response_model=UserRead)
def deactivate_user(user_id: int, current_user: CurrentUser, session: SessionDep):
    """
    Desativa um usuário (soft delete). Exclusivo OWNER.
    Não é possível desativar o próprio OWNER.
    """
    if current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o OWNER pode desativar usuários.",
        )

    target = _get_user_or_404(user_id, current_user.tenant_id, session)
    _assert_not_owner_target(target)

    if not target.is_active:
        raise HTTPException(status_code=400, detail="Usuário já está inativo.")

    target.is_active = False
    target.updated_at = datetime.utcnow()
    session.add(target)
    session.commit()
    session.refresh(target)
    return target


@router.post("/{user_id}/activate", response_model=UserRead)
def activate_user(user_id: int, current_user: CurrentUser, session: SessionDep):
    """
    Reativa um usuário desativado. Exclusivo OWNER.
    Verifica limite do plano antes de reativar.
    """
    if current_user.role != UserRole.OWNER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas o OWNER pode reativar usuários.",
        )

    target = _get_user_or_404(user_id, current_user.tenant_id, session)

    if target.is_active:
        raise HTTPException(status_code=400, detail="Usuário já está ativo.")

    # ACCOUNTANT não conta no limite do plano
    if target.role != UserRole.ACCOUNTANT:
        _check_user_limit(current_user.tenant_id, session)

    target.is_active = True
    target.updated_at = datetime.utcnow()
    session.add(target)
    session.commit()
    session.refresh(target)
    return target


# ---------------------------------------------------------------------------
# Reset de senha (por administrador)
# ---------------------------------------------------------------------------

@router.post("/{user_id}/reset-password", response_model=PasswordResetResponse)
def reset_password(user_id: int, current_user: CurrentUser, session: SessionDep):
    """
    Gera uma nova senha temporária para o usuário e a retorna UMA ÚNICA VEZ.
    - OWNER: pode resetar qualquer não-OWNER
    - ADMIN: pode resetar apenas TEACHERs

    A senha temporária deve ser compartilhada com o usuário por canal seguro.
    O usuário deve trocá-la via POST /users/me/change-password no próximo acesso.
    """
    target = _get_user_or_404(user_id, current_user.tenant_id, session)
    _assert_not_owner_target(target)
    _require_can_manage(current_user, target.role)

    if current_user.id == user_id:
        raise HTTPException(
            status_code=400,
            detail="Use POST /users/me/change-password para alterar a própria senha.",
        )

    new_password = _generate_temp_password()
    target.hashed_password = get_password_hash(new_password)
    target.must_change_password = True
    target.updated_at = datetime.utcnow()
    session.add(target)
    session.commit()

    logger.info(
        "Senha resetada: user_id=%d por user_id=%d tenant_id=%d",
        user_id, current_user.id, current_user.tenant_id,
    )

    return PasswordResetResponse(user_id=user_id, new_password=new_password)
