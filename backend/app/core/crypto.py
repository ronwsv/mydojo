"""
Criptografia simétrica para segredos persistidos no banco.

Uso atual: chaves de API do Asaas das escolas (uma por tenant).

Design:
  - Fernet (AES-128-CBC + HMAC-SHA256) — autenticado, com versionamento embutido.
  - MultiFernet — suporta rotação de chave sem downtime nem migração massiva.
    A PRIMEIRA chave da lista é usada pra criptografar (mais nova/primária).
    Decripta tentando todas em ordem (fallback pra chaves legadas).
  - Chave dedicada (ASAAS_ENCRYPTION_KEY) — desacoplada de SECRET_KEY (JWT) para
    que rotação de uma não invalide a outra.

Como rotacionar (sem downtime):
  1. Gera nova chave: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  2. Adiciona em ASAAS_ENCRYPTION_KEYS como PRIMEIRA (separadas por vírgula),
     mantendo a antiga em segundo lugar:
       ASAAS_ENCRYPTION_KEYS=<nova>,<antiga>
  3. Reinicia backend. Novos ciphertexts usam a nova; antigos continuam
     decodificando pela antiga (fallback).
  4. Re-criptografa registros antigos rodando `python -m app.scripts.rotate_asaas_keys`
     (script faz SELECT FOR UPDATE + decrypt(antiga) + encrypt(nova) + UPDATE).
  5. Após confirmar que todos rotacionaram, remove a chave antiga do .env.

Backward compatibility: ASAAS_ENCRYPTION_KEY (singular) ainda funciona como
fallback se ASAAS_ENCRYPTION_KEYS (plural) não estiver setada — não quebra
deploys existentes.
"""

from functools import lru_cache
from typing import List

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import settings


class CryptoError(Exception):
    """Erro de configuração ou descriptografia."""


def _resolve_keys() -> List[str]:
    """Retorna lista de chaves Fernet em ordem (primária primeiro).

    Prioridade:
      1. ASAAS_ENCRYPTION_KEYS — lista separada por vírgula (formato novo,
         suporta rotação). Primeira = primária; demais = fallback de decrypt.
      2. ASAAS_ENCRYPTION_KEY — string única (formato antigo, sem rotação).
    """
    multi = getattr(settings, "ASAAS_ENCRYPTION_KEYS", None)
    if multi:
        keys = [k.strip() for k in multi.split(",") if k.strip()]
        if keys:
            return keys
    single = settings.ASAAS_ENCRYPTION_KEY
    if single:
        return [single]
    return []


@lru_cache(maxsize=1)
def _crypto() -> MultiFernet:
    keys = _resolve_keys()
    if not keys:
        raise CryptoError(
            "ASAAS_ENCRYPTION_KEY(S) não configurada(s). "
            "Gere com: python -c \"from cryptography.fernet import Fernet; "
            "print(Fernet.generate_key().decode())\""
        )
    try:
        fernets = [Fernet(k.encode()) for k in keys]
    except Exception as exc:
        raise CryptoError(f"ASAAS_ENCRYPTION_KEY(S) inválida(s): {exc}") from exc
    # MultiFernet aceita lista. Mesmo com 1 chave o comportamento é idêntico ao
    # Fernet simples — sem custo perceptível.
    return MultiFernet(fernets)


def encrypt(plaintext: str) -> str:
    """Criptografa string (ex: chave Asaas). Retorna texto base64 seguro.

    Sempre usa a chave PRIMÁRIA (primeira em ASAAS_ENCRYPTION_KEYS).
    """
    return _crypto().encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    """Descriptografa. Levanta CryptoError se token inválido/adulterado.

    Tenta cada chave em ordem — permite ler ciphertexts emitidos antes da
    rotação. Padrão da indústria pra zero-downtime key rotation.
    """
    try:
        return _crypto().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise CryptoError("Token criptografado inválido ou adulterado.") from exc


def rotate(ciphertext: str) -> str:
    """Re-criptografa um ciphertext existente com a chave PRIMÁRIA atual.

    Usado pelo script `rotate_asaas_keys` após adicionar nova chave ao .env.
    Idempotente: se já está com a chave primária, MultiFernet.rotate é no-op
    funcional (gera novo ciphertext mas com mesma chave).
    """
    return _crypto().rotate(ciphertext.encode()).decode()
