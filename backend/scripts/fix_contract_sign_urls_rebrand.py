"""
Migração one-shot: corrige URLs de assinatura DocuSeal em contratos
deixadas do rebrand BizCore → Bazarof.

Contexto:
  Os contratos enviados antes da troca de domínio guardam
  `contracts.docuseal_sign_url` apontando pra `docuseal.bizcore.com.br`,
  que está fora do ar — o aluno não consegue assinar (caso reportado por
  professor: aluno do contrato #17 falhou em 2026-05-31).

  Causa raiz: o `embed_src` retornado pela API do DocuSeal usa o host da
  config global salva DENTRO do DocuSeal (não acompanha o env do nosso
  backend). O bugfix em `app/services/docuseal.py` força host
  `DOCUSEAL_PUBLIC_URL` em NOVOS contratos. Este script corrige os
  EXISTENTES preservando o slug (formato `/s/<slug>` é estável e
  o DocuSeal aceita o mesmo slug em qualquer host configurado).

O que o script faz:
  1. Varre `contracts.docuseal_sign_url`.
  2. Substitui prefixo:
       https://docuseal.bizcore.com.br → https://docuseal.bazarof.com.br
       http://docuseal.bizcore.com.br  → https://docuseal.bazarof.com.br
  3. Por padrão MODO DRY-RUN. --apply para executar.

Uso:
  docker compose exec backend python -m scripts.fix_contract_sign_urls_rebrand
  docker compose exec backend python -m scripts.fix_contract_sign_urls_rebrand --apply

Idempotente: rodar 2x não causa efeito colateral.
"""
import sys

from sqlalchemy import text
from sqlmodel import Session

from app.database import engine


_REPLACEMENTS = [
    ("http://docuseal.bizcore.com.br", "https://docuseal.bazarof.com.br"),
    ("https://docuseal.bizcore.com.br", "https://docuseal.bazarof.com.br"),
]


def _scan_and_fix(session: Session, apply: bool) -> int:
    like_clauses = " OR ".join(
        f"docuseal_sign_url LIKE :p{i}" for i in range(len(_REPLACEMENTS))
    )
    params = {f"p{i}": f"%{old}%" for i, (old, _) in enumerate(_REPLACEMENTS)}
    rows = session.exec(
        text(
            f"SELECT id, docuseal_sign_url FROM contracts WHERE {like_clauses}"
        ).bindparams(**params)
    ).all()

    if not rows:
        return 0

    print(f"\n=== contracts.docuseal_sign_url — {len(rows)} linhas para atualizar ===")
    changed = 0
    for row in rows:
        row_id, old_value = row[0], row[1]
        new_value = old_value
        for old_prefix, new_prefix in _REPLACEMENTS:
            new_value = new_value.replace(old_prefix, new_prefix)
        if new_value == old_value:
            continue
        print(f"  id={row_id}:")
        print(f"    de:    {old_value}")
        print(f"    para:  {new_value}")
        changed += 1

        if apply:
            session.exec(
                text(
                    "UPDATE contracts SET docuseal_sign_url = :new WHERE id = :id"
                ).bindparams(new=new_value, id=row_id)
            )

    return changed


def run(apply: bool = False) -> None:
    mode = "APPLY" if apply else "DRY-RUN"
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f" Fix de URLs DocuSeal — rebrand BizCore → Bazarof  [{mode}]")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    with Session(engine) as session:
        total = _scan_and_fix(session, apply)
        if apply and total > 0:
            session.commit()

    print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    if total == 0:
        print(" Nenhuma URL antiga encontrada. Banco já está consistente.")
    elif apply:
        print(f" ✓ {total} URLs corrigidas e commitadas.")
    else:
        print(f" {total} URLs serão corrigidas. Rodar de novo com --apply para executar.")
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")


if __name__ == "__main__":
    apply_flag = "--apply" in sys.argv
    run(apply=apply_flag)
