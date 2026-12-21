import secrets
from datetime import datetime, timedelta
from typing import Any, Optional

import jwt
from jwt import PyJWTError as JWTError
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def _jti() -> str:
    """JWT ID único — gerado com CSPRNG, 128 bits de entropia.
    Identificador opaco usado pela blacklist em Redis para revogar tokens
    individualmente antes da expiração natural (logout + refresh rotation).
    """
    return secrets.token_hex(16)


def revoke_token(token: str) -> None:
    """Decodifica um JWT (mesmo expirado) e marca o jti como revogado.
    No-op se o token não tem jti (legado pré-rotação de chave) ou já expirou.
    Usado por /auth/logout e pela rotação de refresh tokens.
    """
    from app.core.token_blacklist import revoke
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            # Logout deve funcionar mesmo se o token já expirou — a entrada
            # na blacklist vira no-op por TTL, mas o endpoint não retorna 401.
            options={"verify_exp": False},
        )
    except JWTError:
        return
    jti = payload.get("jti")
    exp = payload.get("exp")
    if not jti or not exp:
        return
    ttl = int(exp - datetime.utcnow().timestamp())
    revoke(jti, ttl)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        # Hash inválido/corrompido deve resultar em falha de autenticação,
        # nunca em erro 500.
        return False


def create_access_token(subject: Any, tenant_id: int, role: str, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.utcnow() + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": str(subject),
        "tenant_id": tenant_id,
        "role": role,
        "type": "access",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(subject: Any, tenant_id: int) -> str:
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(subject),
        "tenant_id": tenant_id,
        "type": "refresh",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


# ---------------------------------------------------------------------------
# Tokens da Área do Aluno (Módulo 10)
# Tipo distinto ("student_access" / "student_refresh") — rejeitados por
# get_current_user (que aceita apenas "access"), garantindo isolamento total.
# ---------------------------------------------------------------------------

def create_student_access_token(student_id: int, tenant_id: int) -> str:
    expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(student_id),
        "tenant_id": tenant_id,
        "type": "student_access",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_student_refresh_token(student_id: int, tenant_id: int) -> str:
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(student_id),
        "tenant_id": tenant_id,
        "type": "student_refresh",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    """Decodifica e valida um JWT. Lança JWTError se inválido/expirado."""
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


# ---------------------------------------------------------------------------
# Token de verificação de e-mail
# Tipo "verify_email" — isolado dos tokens de acesso. Expira em 24 horas.
# ---------------------------------------------------------------------------

def create_email_verification_token(user_id: int) -> str:
    expire = datetime.utcnow() + timedelta(hours=24)
    payload = {
        "sub": str(user_id),
        "type": "verify_email",
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_email_verification_token(token: str) -> int:
    """Decodifica token de verificação e retorna o user_id. Lança JWTError se inválido/expirado."""
    data = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    if data.get("type") != "verify_email":
        raise JWTError("Tipo de token inválido.")
    return int(data["sub"])


# ---------------------------------------------------------------------------
# Tokens do Painel Super-Admin (Módulo 16)
# Tipo "superadmin_access" / "superadmin_refresh" — rejeitados por
# get_current_user e get_current_student, garantindo isolamento total.
# tenant_id = None pois super-admins não pertencem a nenhum tenant.
# ---------------------------------------------------------------------------

def create_superadmin_token(subject: Any, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.utcnow() + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": str(subject),
        "tenant_id": None,
        "role": "superadmin",
        "type": "superadmin_access",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_superadmin_refresh_token(subject: Any) -> str:
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(subject),
        "tenant_id": None,
        "type": "superadmin_refresh",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


# ---------------------------------------------------------------------------
# Tokens do Contador Parceiro da Plataforma
# Tipo "accountant_platform_access" / "accountant_platform_refresh" — isolados
# dos tokens de staff, aluno e superadmin.
# ---------------------------------------------------------------------------

def create_accountant_platform_token(subject: Any, expires_delta: Optional[timedelta] = None) -> str:
    expire = datetime.utcnow() + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": str(subject),
        "type": "accountant_platform_access",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_accountant_platform_refresh_token(subject: Any) -> str:
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": str(subject),
        "type": "accountant_platform_refresh",
        "exp": expire,
        "jti": _jti(),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
