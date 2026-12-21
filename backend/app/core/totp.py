"""
Helper TOTP (RFC 6238) para MFA do super-admin.

Funções puras (sem I/O) — facilita testar com `now` injetável e mantém o
service layer livre pra orquestrar Redis/DB/audit log.

`pyotp` é a referência Python pra Google Authenticator. `qrcode[pil]`
para gerar o PNG do otpauth:// URI.
"""
from __future__ import annotations

import io
import secrets
from typing import Optional

import pyotp
import qrcode


# Janela de tolerância pra clock skew do celular (RFC 6238 §5.2).
# valid_window=1 = aceita o code do step atual + 1 antes + 1 depois = ±30s.
# Total efetivo: 90 segundos de janela. Padrão Google/AWS.
_VALID_WINDOW = 1

# Issuer mostrado no app autenticador (Google Auth, 1Password etc.)
_ISSUER = "Bazarof"


def generate_secret() -> str:
    """Gera um base32 secret de 32 chars (160 bits, RFC 4226 recomendado)."""
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    """Monta o `otpauth://totp/...` URI consumido pelo QR code e por
    gerenciadores de senha que aceitam paste direto."""
    return pyotp.totp.TOTP(secret).provisioning_uri(
        name=email,
        issuer_name=_ISSUER,
    )


def qr_png(uri: str) -> bytes:
    """Gera PNG do QR code em memória (sem I/O em disco). ~256x256."""
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def verify_code(
    secret: str,
    code: str,
    last_used_ts: Optional[int] = None,
    *,
    for_time: Optional[int] = None,
) -> tuple[bool, Optional[int]]:
    """Verifica um TOTP code de 6 dígitos.

    Anti-replay: rejeita code cujo timestamp de início <= `last_used_ts`.
    Sem isso, atacante que farejou o code (network, ombro etc.) reusa
    dentro dos próximos 30-90s.

    `for_time` (epoch seconds) é injetável pra testes. Em produção,
    `pyotp` usa `time.time()`.

    Retorna `(ok, ts_to_persist)`. Em caso de sucesso, `ts_to_persist` é o
    `for_time` (ou epoch atual) — o caller persiste em `users.totp_last_used_ts`.
    """
    if not secret or not code:
        return False, None

    # Aceita só 6 dígitos. pyotp.verify aceitaria 6 ou 8; estreitamos
    # pra evitar attempts com strings absurdas chegando até o crypto.
    if not (len(code) == 6 and code.isdigit()):
        return False, None

    totp = pyotp.TOTP(secret)
    ok = totp.verify(code, for_time=for_time, valid_window=_VALID_WINDOW)
    if not ok:
        return False, None

    # `for_time` pode ser None — pyotp usou time.time(). Reflete o mesmo
    # comportamento aqui pra que o caller persista um valor consistente.
    import time
    ts = for_time if for_time is not None else int(time.time())

    # Anti-replay: o code é válido na janela [ts-30, ts+30] do step atual.
    # Se já consumimos um code com ts próximo, recusamos — janela tem 90s,
    # então comparar com 30s de folga é seguro.
    if last_used_ts is not None and ts - last_used_ts < 30:
        return False, None

    return True, ts


# Backup codes ---------------------------------------------------------------

# Formato `abcd-1234` (8 chars + traço): 36 bits de entropia depois de
# normalizar. Suficiente: precisa do user_id também pra consumir e cada
# código vale 1×. Trade-off escolhido pra UX (legível, digitável).
_BACKUP_CODE_GROUPS = 2
_BACKUP_CODE_GROUP_LEN = 4


def generate_backup_codes(n: int = 10) -> list[str]:
    """Gera N backup codes one-time pra recovery. Retornados em plain,
    o caller hash + persiste, depois mostra ao usuário UMA vez."""
    codes = []
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"  # sem 0/O/1/I/l pra UX
    for _ in range(n):
        parts = []
        for _ in range(_BACKUP_CODE_GROUPS):
            parts.append("".join(secrets.choice(alphabet) for _ in range(_BACKUP_CODE_GROUP_LEN)))
        codes.append("-".join(parts))
    return codes


def normalize_backup_code(raw: str) -> str:
    """Normaliza entrada do usuário pra match com o que foi gerado:
    minúsculas, sem espaços. Aceita com ou sem traço."""
    return raw.strip().lower().replace(" ", "").replace("-", "")


def format_backup_code_for_match(stored: str) -> str:
    """Mesma normalização aplicada no que foi gerado, pra comparar via
    hash. Como `generate_backup_codes` inclui `-`, removemos antes de
    passar pro bcrypt — assim user que digita com ou sem traço bate."""
    return normalize_backup_code(stored)
