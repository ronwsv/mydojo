"""
Migração one-shot: corrige URLs de upload deixadas do rebrand BizCore → Bazarof.

Contexto:
  Antes do rebrand, o endpoint /api/v1/site/upload-image salvava URLs absolutas
  com o domínio antigo (http://api.bizcore.com.br/uploads/...). Após a troca de
  domínio para bazarof.com.br, essas URLs ficaram quebradas:
  - http (não https) → mixed-content quando a página é HTTPS
  - Mesmo se http funcionasse, o domínio bizcore.com.br fica redirecionando
    permanentemente, o que o <img> não segue em todos os contextos.

O que o script faz:
  1. Varre 3 tabelas: site_content (4 campos), site_testimonials (1 campo).
     site_services NÃO tem campo de imagem (verificado em app/models/site.py).
  2. Substitui prefixos:
       http://api.bizcore.com.br  →  https://api.bazarof.com.br
       https://api.bizcore.com.br →  https://api.bazarof.com.br
       http://bizcore.com.br      →  https://bazarof.com.br  (caso raro)
       https://bizcore.com.br     →  https://bazarof.com.br  (caso raro)
  3. Por padrão roda em MODO DRY-RUN (mostra o que mudaria sem alterar).
     Para executar de verdade: passar --apply.

Uso:
  # Ver o que será mudado (seguro):
  docker compose exec backend python -m scripts.fix_upload_urls_rebrand

  # Executar a migração:
  docker compose exec backend python -m scripts.fix_upload_urls_rebrand --apply

Idempotente: rodar 2x não causa efeito colateral (URLs já corrigidas ficam fora
do filtro LIKE).
"""
import sys

from sqlalchemy import text
from sqlmodel import Session

from app.database import engine


# Mapeamento de substituição: ordem importa — fazer prefixos mais específicos
# primeiro (com http://api...) para não pisar nos genéricos depois.
_REPLACEMENTS = [
    ("http://api.bizcore.com.br", "https://api.bazarof.com.br"),
    ("https://api.bizcore.com.br", "https://api.bazarof.com.br"),
    ("http://api.bazarof.com.br", "https://api.bazarof.com.br"),  # força HTTPS
    ("http://bizcore.com.br", "https://bazarof.com.br"),
    ("https://bizcore.com.br", "https://bazarof.com.br"),
]

# Tabelas e colunas afetadas. Cada tupla: (tabela, [colunas])
_TARGETS = [
    ("site_contents", ["photo_url", "gallery_image_1", "gallery_image_2", "gallery_image_3"]),
    ("site_testimonials", ["photo_url"]),
]


def _scan_and_fix(session: Session, apply: bool) -> int:
    """Varre tabelas, mostra diff e (se apply=True) executa UPDATE. Retorna nº de linhas afetadas."""
    total_changed = 0

    for table, columns in _TARGETS:
        for column in columns:
            # Busca linhas que contêm qualquer dos prefixos antigos.
            like_clauses = " OR ".join(
                f"{column} LIKE :p{i}" for i in range(len(_REPLACEMENTS))
            )
            params = {f"p{i}": f"%{old}%" for i, (old, _) in enumerate(_REPLACEMENTS)}
            rows = session.exec(
                text(f"SELECT id, {column} FROM {table} WHERE {like_clauses}").bindparams(**params)
            ).all()

            if not rows:
                continue

            print(f"\n=== {table}.{column} — {len(rows)} linhas para atualizar ===")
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
                total_changed += 1

                if apply:
                    session.exec(
                        text(f"UPDATE {table} SET {column} = :new WHERE id = :id")
                        .bindparams(new=new_value, id=row_id)
                    )

    return total_changed


def run(apply: bool = False) -> None:
    mode = "APPLY" if apply else "DRY-RUN"
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f" Fix de URLs de upload — rebrand BizCore → Bazarof  [{mode}]")
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    with Session(engine) as session:
        total = _scan_and_fix(session, apply)
        if apply and total > 0:
            session.commit()

    print(f"\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    if total == 0:
        print(" Nenhuma URL antiga encontrada. Banco já está consistente.")
    elif apply:
        print(f" ✓ {total} URLs corrigidas e commitadas.")
    else:
        print(f" {total} URLs serão corrigidas. Rodar de novo com --apply para executar.")
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")


if __name__ == "__main__":
    apply = "--apply" in sys.argv
    run(apply=apply)
