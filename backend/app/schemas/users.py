from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, field_validator

from app.models.user import UserRole

_STAFF_ROLES = {UserRole.ADMIN, UserRole.TEACHER, UserRole.ACCOUNTANT}


class StaffCreate(BaseModel):
    """Cria um novo membro da equipe (ADMIN, TEACHER ou ACCOUNTANT)."""
    email: EmailStr
    full_name: str
    role: UserRole = UserRole.TEACHER
    phone: Optional[str] = None
    password: Optional[str] = None  # None → senha temporária gerada automaticamente

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: UserRole) -> UserRole:
        if v == UserRole.OWNER:
            raise ValueError("Não é possível criar usuários com papel OWNER.")
        if v == UserRole.STUDENT:
            raise ValueError("Alunos são gerenciados pelo módulo de alunos.")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and len(v) < 8:
            raise ValueError("Senha deve ter pelo menos 8 caracteres.")
        return v


class StaffUpdate(BaseModel):
    """Atualiza dados de perfil (nome, telefone, avatar)."""
    full_name: Optional[str] = None
    phone: Optional[str] = None
    avatar_url: Optional[str] = None

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if len(v) < 2:
                raise ValueError("Nome deve ter pelo menos 2 caracteres.")
        return v


class RoleUpdate(BaseModel):
    """Alterar papel de um usuário. Apenas OWNER."""
    role: UserRole

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: UserRole) -> UserRole:
        if v not in _STAFF_ROLES:
            raise ValueError("Papel inválido. Permitidos: ADMIN, TEACHER, ACCOUNTANT.")
        return v


class ChangePasswordRequest(BaseModel):
    """Troca de senha pelo próprio usuário (requer senha atual)."""
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_new(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Nova senha deve ter pelo menos 8 caracteres.")
        return v


class UserRead(BaseModel):
    id: int
    email: str
    full_name: str
    phone: Optional[str]
    avatar_url: Optional[str]
    role: UserRole
    tenant_id: int
    is_active: bool
    must_change_password: bool = False
    last_login: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class StaffCreateResponse(UserRead):
    """Resposta de criação — inclui senha temporária se foi gerada automaticamente."""
    temp_password: Optional[str] = None   # None se o chamador forneceu a senha


class PasswordResetResponse(BaseModel):
    user_id: int
    new_password: str   # Exibida uma única vez; usuário deve trocar no próximo login
