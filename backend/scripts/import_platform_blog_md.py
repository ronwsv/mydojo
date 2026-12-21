"""
Importa os artigos do blog da plataforma que viviam em Markdown no repositório
(frontend/src/content/blog/*.md, agora em scripts/platform_blog_seed/) para a
tabela platform_posts, já PUBLICADOS, com o mesmo slug (nome do arquivo), a
data original (front-matter `date`) e o autor.

Idempotente: slug que já existe no banco é pulado (não sobrescreve edições
feitas depois no painel). Rascunhos (`draft: true`) são importados como
rascunho. Não avisa o IndexNow: as URLs não mudam.

Pré-requisito: o backend já ter reiniciado com o modelo novo (o startup cria
a tabela platform_posts; este script não faz DDL).

Uso:
    docker exec bizcore_backend python scripts/import_platform_blog_md.py --dry-run
    docker exec bizcore_backend python scripts/import_platform_blog_md.py
    # outra pasta:
    docker exec bizcore_backend python scripts/import_platform_blog_md.py --dir /caminho/dos/md
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session, select  # noqa: E402

import app.models.tenant  # noqa: E402,F401  (registra users/tenants: FK author_user_id → users.id)
import app.models.user  # noqa: E402,F401
from app.models.site import DEFAULT_PLATFORM_AUTHOR, PlatformPost, PostStatus  # noqa: E402

DEFAULT_DIR = Path(__file__).resolve().parent / "platform_blog_seed"


def parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Mesmo formato que o antigo src/lib/blog.ts lia: `chave: valor` por linha."""
    text = raw.replace("\r\n", "\n")
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        return {}, text
    meta: dict[str, str] = {}
    for line in text[4:end].split("\n"):
        key, sep, value = line.partition(":")
        if not sep or not key.strip():
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        meta[key.strip()] = value
    body = text[end + len("\n---"):].lstrip("\n")
    return meta, body


def post_from_markdown(slug: str, raw: str) -> PlatformPost:
    meta, body = parse_front_matter(raw)
    tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    draft = meta.get("draft", "").lower() == "true"
    # Data sem hora no front-matter: meio-dia UTC (9h em Brasília) não muda o
    # dia em nenhum fuso do Brasil.
    published_at = datetime.strptime(meta.get("date", "1970-01-01"), "%Y-%m-%d").replace(hour=12)
    return PlatformPost(
        slug=slug,
        title=meta.get("title") or slug,
        excerpt=meta.get("description") or None,
        category=tags[0].capitalize() if tags else None,
        author_name=meta.get("author") or DEFAULT_PLATFORM_AUTHOR,
        body_md=body,
        status=PostStatus.DRAFT if draft else PostStatus.PUBLISHED,
        published_at=None if draft else published_at,
        created_at=published_at,
        updated_at=published_at,
    )


def import_dir(session: Session, directory: Path, dry_run: bool = False) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {"created": [], "skipped": []}
    for path in sorted(directory.glob("*.md")):
        slug = path.stem
        exists = session.exec(select(PlatformPost.id).where(PlatformPost.slug == slug)).first()
        if exists:
            result["skipped"].append(slug)
            continue
        post = post_from_markdown(slug, path.read_text(encoding="utf-8"))
        if not dry_run:
            session.add(post)
        result["created"].append(slug)
    if not dry_run:
        session.commit()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--dry-run", action="store_true", help="Só mostra o que seria importado.")
    args = parser.parse_args()

    if not args.dir.is_dir():
        sys.exit(f"Pasta não encontrada: {args.dir}")

    from app.database import system_session

    with system_session() as session:
        result = import_dir(session, args.dir, dry_run=args.dry_run)

    prefix = "[dry-run] " if args.dry_run else ""
    for slug in result["created"]:
        print(f"{prefix}importado: {slug}")
    for slug in result["skipped"]:
        print(f"{prefix}já existe, pulado: {slug}")
    print(f"{prefix}{len(result['created'])} importado(s), {len(result['skipped'])} pulado(s).")


if __name__ == "__main__":
    main()
