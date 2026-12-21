import re
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.email_validation import external_email_field


# Limite superior para senhas — bcrypt usa só os primeiros 72 bytes do input
# (resto vira no-op silenciosamente). Aceitar payloads gigantes (1MB+) também
# causa CPU spike inútil no hash. 128 chars é folgado pra usuários reais e
# bloqueia ataques de exhaustion + colisão de hash post-72-bytes.
PASSWORD_MAX_LENGTH = 128


def _validate_password_length(v: str) -> str:
    if len(v) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")
    if len(v) > PASSWORD_MAX_LENGTH:
        raise ValueError(f"A senha deve ter no máximo {PASSWORD_MAX_LENGTH} caracteres.")
    return v


class LoginRequest(BaseModel):
    email: EmailStr
    # max_length também em login — defesa em profundidade contra payloads
    # gigantes que esgotam CPU mesmo antes de chegar no bcrypt.
    password: str = Field(..., max_length=PASSWORD_MAX_LENGTH)
    # MFA TOTP (opt-in): 6 dígitos do app autenticador OU backup code (formato
    # `abcd-1234` ou `abcd1234`). Se o user tem MFA ativo e o campo vier
    # vazio, login retorna 401 com code='mfa_required' pra UI exibir step 2.
    totp_code: str | None = Field(default=None, max_length=64)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    """Body opcional do /auth/logout — se enviar refresh_token, ele também
    entra na blacklist (evita que o atacante use só o refresh roubado
    depois que o access expirou)."""
    refresh_token: str | None = None


_SUBDOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

_RESERVED_SUBDOMAINS = {
    "app", "api", "www", "admin", "mail", "static",
    "dashboard", "login", "register", "support", "help",
}


class RegisterTenantRequest(BaseModel):
    """Payload para criar conta nova (tenant + usuário owner)."""
    # Dados do tenant
    tenant_name: str
    subdomain: str
    contact_email: str = Field(..., max_length=254)
    phone: str | None = None

    # Dados do usuário owner
    owner_name: str
    owner_email: str = Field(..., max_length=254)
    owner_password: str

    @field_validator("contact_email", "owner_email")
    @classmethod
    def validate_emails(cls, v: str) -> str:
        # Sintaxe + domínio descartável (sem rede). O DNS do domínio é checado
        # no endpoint — ver app/core/email_validation.py.
        return external_email_field(v)

    @field_validator("subdomain")
    @classmethod
    def validate_subdomain(cls, v: str) -> str:
        v = v.lower().strip()
        if v in _RESERVED_SUBDOMAINS:
            raise ValueError(
                f"'{v}' é um subdomínio reservado. Escolha outro nome."
            )
        if not _SUBDOMAIN_RE.match(v):
            raise ValueError(
                "Subdomínio inválido. Use apenas letras minúsculas, números e hífens. "
                "Não pode começar ou terminar com hífen."
            )
        return v

    @field_validator("owner_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_password_length(v)

    @field_validator("tenant_name")
    @classmethod
    def validate_tenant_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("O nome deve ter pelo menos 2 caracteres.")
        return v


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_password_length(v)


# -----------------------------------------------------------------------------
# MFA TOTP — staff (OWNER/ADMIN/TEACHER/ACCOUNTANT). Opt-in via /app/profile.
# Mesmo formato dos schemas do super-admin pra simplificar reuso de helpers.
# -----------------------------------------------------------------------------

class MfaStatusResponse(BaseModel):
    enabled: bool
    backup_codes_remaining: int


class MfaSetupResponse(BaseModel):
    """Devolvido pelo POST /auth/me/mfa/setup. Cliente exibe o QR pra escanear
    no app autenticador e em seguida posta o código no /activate.

    `secret` é devolvido em texto pra cliente que prefira digitar à mão (uso
    raro mas previsto). Frontend NÃO deve persistir nada disso — só repassar
    pro user e descartar.
    """
    secret: str
    otpauth_uri: str
    qr_png_base64: str


class MfaActivateRequest(BaseModel):
    code: str = Field(..., max_length=10)


class MfaActivateResponse(BaseModel):
    """Backup codes em PLAINTEXT — única vez que o cliente os vê. Sem
    persistência server-side em plaintext (só o hash bcrypt fica no DB)."""
    backup_codes: list[str]


class MfaSensitiveActionRequest(BaseModel):
    """Re-autenticação pra /disable e /regenerate-backup-codes. Exige senha +
    código (TOTP ou backup). Sem isso, atacante com JWT roubado desativaria
    a defesa toda."""
    password: str = Field(..., max_length=PASSWORD_MAX_LENGTH)
    code: str = Field(..., max_length=64)


class StaffAnonymizeRequest(BaseModel):
    """Confirmação LGPD — re-autenticação por senha + texto fixo.

    Anonimização é irreversível. Re-auth defende contra JWT roubado +
    confirm_text contra cliques acidentais."""
    password: str = Field(..., max_length=PASSWORD_MAX_LENGTH)
    confirm_text: str = Field(..., max_length=64)

    @field_validator("confirm_text")
    @classmethod
    def must_match(cls, v: str) -> str:
        if v.strip().lower() != "anonimizar minha conta":
            raise ValueError("Digite exatamente a frase de confirmação.")
        return v
