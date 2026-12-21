"""
Rotaciona criptografia das chaves Asaas dos tenants.

Quando rodar:
  Depois de adicionar uma nova chave em ASAAS_ENCRYPTION_KEYS como primária
  e antes de remover a antiga do .env. Re-criptografa todos os tenants
  com a chave nova, permitindo retirar a antiga depois.

Como rodar:
  docker compose exec backend python -m app.scripts.rotate_asaas_keys

O que faz:
  Pra cada tenant com asaas_api_key_enc não-nulo:
    1. SELECT FOR UPDATE (lock pessimista — outro deploy não pode ler/escrever no meio)
    2. Decrypt usando MultiFernet (tenta primária, depois legadas)
    3. Encrypt usando MultiFernet primária
    4. UPDATE
    5. COMMIT
  Idempotente: rodar de novo é seguro (já estaria com chave primária).

Falhas:
  Se algum tenant tem ciphertext que NENHUMA chave abre (chave perdida ou
  corrupção), o script PULA esse tenant e loga — não aborta. Você decide
  se restaura backup ou pede pro tenant reconectar Asaas pelo painel.
"""
import logging
import sys

from sqlmodel import Session, select

from app.core.crypto import CryptoError, decrypt, encrypt
from app.database import system_session
from app.models.tenant import Tenant


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="[rotate_asaas_keys] %(message)s")
    log = logging.getLogger(__name__)

    rotated = 0
    skipped_already_current = 0
    failed = []

    with system_session() as session:
        # SELECT FOR UPDATE em tenants com asaas_api_key_enc preenchido.
        stmt = (
            select(Tenant)
            .where(Tenant.asaas_api_key_enc.is_not(None))  # type: ignore[union-attr]
            .with_for_update()
        )
        tenants = session.exec(stmt).all()
        log.info("encontrei %d tenant(s) com chave Asaas criptografada", len(tenants))

        for tenant in tenants:
            try:
                plaintext = decrypt(tenant.asaas_api_key_enc)
            except CryptoError as exc:
                log.error(
                    "tenant_id=%s subdomain=%s: NÃO foi possível descriptografar (%s). PULANDO.",
                    tenant.id, tenant.subdomain, exc,
                )
                failed.append(tenant.id)
                continue

            new_ciphertext = encrypt(plaintext)
            if new_ciphertext == tenant.asaas_api_key_enc:
                # Não deveria acontecer (Fernet inclui timestamp aleatório), mas
                # cobre caso teórico de no-op.
                skipped_already_current += 1
                continue

            tenant.asaas_api_key_enc = new_ciphertext
            session.add(tenant)
            rotated += 1

        session.commit()

    log.info("=== resumo ===")
    log.info("rotacionados: %d", rotated)
    log.info("já estavam atualizados: %d", skipped_already_current)
    log.info("falharam (chave não abre): %d %s", len(failed), failed)
    return 0 if not failed else 2


if __name__ == "__main__":
    sys.exit(main())
