"""
Limpeza automática de escolas "fantasma".

Contexto: em 31/10/2026 alguém criou 3 escolas-lixo com e-mail descartável
(fldubai.com); duas nunca confirmaram o e-mail e ficaram paradas no banco.
O cadastro agora barra descartáveis (app/core/email_validation.py) e esta
rotina remove o que sobrar.

Escola fantasma = TODAS as condições abaixo:
  - criada há mais de `min_age_days` dias (padrão 7);
  - tem pelo menos 1 usuário, e NENHUM usuário dela confirmou o e-mail
    (is_verified falso e verified_at nulo) nem fez login (last_login nulo);
  - assinatura TRIAL ou INACTIVE e billing_exempt falso;
  - sem platform_payments, sem alunos, sem faturas;
  - sem vínculo com o Asaas (platform_asaas_customer_id,
    platform_asaas_subscription_id e asaas_api_key_enc vazios).

Cada escola é apagada na sua própria transação, com o critério reavaliado
sob lock (SELECT … FOR UPDATE) — se alguém confirmar o e-mail no meio, ela
fica. Só são apagadas as tabelas que uma escola que nunca entrou no painel
pode ter (ver _apaga_dependentes). Se houver qualquer outro dado preso à
escola, a FK do Postgres aborta a transação e a escola é PULADA (log de
warning) — nunca apagamos em cascata algo que não previmos.

Uso manual (inspeção sem apagar):
  docker exec bizcore_worker python scripts/cleanup_ghost_tenants.py --dry-run
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Callable, Optional

from sqlalchemy import delete, exists, or_, text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.models.contract_modality import ContractModality
from app.models.financial import Invoice
from app.models.notification import NotificationLog, TenantNotificationConfig
from app.models.platform import PlatformPayment
from app.models.site import SiteContent
from app.models.student import Student
from app.models.tenant import SubscriptionStatus, Tenant
from app.models.user import StaffBackupCode, SuperadminBackupCode, User

logger = logging.getLogger(__name__)

DEFAULT_MIN_AGE_DAYS = 7


def _vazio(col):
    return or_(col.is_(None), col == "")


def _criterio_fantasma(cutoff: datetime) -> list:
    """Condições SQL do docstring do módulo, usadas na busca e na reavaliação."""
    usuario_ativo = (
        exists()
        .where(User.tenant_id == Tenant.id)
        .where(or_(User.is_verified == True,  # noqa: E712
                   User.verified_at.is_not(None),
                   User.last_login.is_not(None)))
    )
    return [
        Tenant.created_at < cutoff,
        Tenant.subscription_status.in_([SubscriptionStatus.TRIAL, SubscriptionStatus.INACTIVE]),
        Tenant.billing_exempt == False,  # noqa: E712
        _vazio(Tenant.platform_asaas_customer_id),
        _vazio(Tenant.platform_asaas_subscription_id),
        _vazio(Tenant.asaas_api_key_enc),
        exists().where(User.tenant_id == Tenant.id),
        ~usuario_ativo,
        ~exists().where(Student.tenant_id == Tenant.id),
        ~exists().where(Invoice.tenant_id == Tenant.id),
        ~exists().where(PlatformPayment.tenant_id == Tenant.id),
    ]


def _apaga_dependentes(session: Session, tenant_id: int) -> None:
    """Apaga o que uma escola que nunca logou pode ter, filhos antes dos pais."""
    user_ids = list(session.exec(select(User.id).where(User.tenant_id == tenant_id)).all())
    if user_ids:
        session.exec(delete(StaffBackupCode).where(StaffBackupCode.user_id.in_(user_ids)))
        session.exec(delete(SuperadminBackupCode).where(SuperadminBackupCode.user_id.in_(user_ids)))
        # password_reset_tokens não é modelo SQLModel (criada por SQL em database.py)
        # e pode não existir em bancos novos: só apaga se a tabela existir.
        if session.exec(text("SELECT to_regclass('password_reset_tokens')")).one()[0] is not None:
            session.exec(
                text("DELETE FROM password_reset_tokens WHERE user_id = ANY(:ids)"),
                params={"ids": user_ids},
            )
    # Logs de e-mail (verificação, avisos de trial do expire_trials).
    session.exec(delete(NotificationLog).where(NotificationLog.tenant_id == tenant_id))
    session.exec(delete(TenantNotificationConfig).where(TenantNotificationConfig.tenant_id == tenant_id))
    session.exec(delete(SiteContent).where(SiteContent.tenant_id == tenant_id))
    session.exec(delete(ContractModality).where(ContractModality.tenant_id == tenant_id))
    session.exec(delete(User).where(User.tenant_id == tenant_id))
    session.exec(delete(Tenant).where(Tenant.id == tenant_id))


def find_ghost_tenants(session: Session, cutoff: datetime) -> list[Tenant]:
    return list(session.exec(
        select(Tenant).where(*_criterio_fantasma(cutoff)).order_by(Tenant.id)
    ).all())


def cleanup_ghost_tenants(
    *,
    dry_run: bool = False,
    min_age_days: int = DEFAULT_MIN_AGE_DAYS,
    session_factory: Optional[Callable[[], Session]] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Apaga (ou só lista, com dry_run) as escolas fantasma.

    Retorna {"dry_run", "cutoff", "found", "deleted", "skipped", "tenants": [...]}.
    """
    if session_factory is None:
        from app.database import system_session  # bypass de RLS (vê todas as escolas)
        session_factory = system_session
    cutoff = (now or datetime.utcnow()) - timedelta(days=min_age_days)

    with session_factory() as session:
        candidatos = [(t.id, t.subdomain, t.created_at) for t in find_ghost_tenants(session, cutoff)]

    deleted: list[dict] = []
    skipped: list[dict] = []
    for tenant_id, subdomain, created_at in candidatos:
        info = {"id": tenant_id, "subdomain": subdomain, "created_at": created_at.isoformat()}
        if dry_run:
            logger.info("cleanup_ghost_tenants [dry-run]: apagaria tenant id=%s subdomain=%s criado_em=%s",
                        tenant_id, subdomain, created_at.isoformat())
            deleted.append(info)
            continue
        with session_factory() as session:
            try:
                # Lock + reavaliação: se o dono confirmou o e-mail entre a busca e
                # agora, o critério deixa de valer e a escola fica.
                ainda_fantasma = session.exec(
                    select(Tenant.id)
                    .where(Tenant.id == tenant_id, *_criterio_fantasma(cutoff))
                    .with_for_update(of=Tenant)
                ).first()
                if ainda_fantasma is None:
                    session.rollback()
                    logger.info("cleanup_ghost_tenants: tenant id=%s deixou de ser fantasma — mantido", tenant_id)
                    skipped.append({**info, "reason": "criterio_mudou"})
                    continue
                _apaga_dependentes(session, tenant_id)
                session.commit()
            except IntegrityError as exc:
                # Algum dado não previsto preso à escola (FK): não apaga nada dela.
                session.rollback()
                logger.warning("cleanup_ghost_tenants: tenant id=%s subdomain=%s NÃO apagado — dados "
                               "dependentes não previstos (%s)", tenant_id, subdomain,
                               str(exc.orig).splitlines()[0] if exc.orig else type(exc).__name__)
                skipped.append({**info, "reason": "dependentes"})
                continue
        logger.info("cleanup_ghost_tenants: tenant apagado id=%s subdomain=%s criado_em=%s",
                    tenant_id, subdomain, created_at.isoformat())
        deleted.append(info)

    result = {
        "dry_run": dry_run,
        "cutoff": cutoff.isoformat(),
        "found": len(candidatos),
        "deleted": len(deleted),
        "skipped": len(skipped),
        "tenants": deleted,
        "skipped_tenants": skipped,
    }
    logger.info("cleanup_ghost_tenants: %d encontradas, %d %s, %d puladas (cutoff=%s)",
                len(candidatos), len(deleted), "listadas (dry-run)" if dry_run else "apagadas",
                len(skipped), cutoff.isoformat())
    return result
