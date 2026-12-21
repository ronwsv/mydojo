"""Busca por texto sem diferenciar maiúsculas nem acentos ("jose" acha "José").

O Postgres daqui não tem a extensão `unaccent`; `translate` cobre os acentos
do português e as maiúsculas acentuadas (o `lower` não as converte quando a
collation do banco é C).
"""
import unicodedata

from sqlalchemy import func

_FROM = "ÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑáàâãäéèêëíìîïóòôõöúùûüçñ"
_TO = "AAAAAEEEEIIIIOOOOOUUUUCNaaaaaeeeeiiiiooooouuuucn"


def fold_sql(column):
    """Expressão SQL da coluna sem acentos e em minúsculas."""
    return func.lower(func.translate(column, _FROM, _TO))


def like_pattern(term: str) -> str:
    """Termo digitado → padrão LIKE já sem acentos, minúsculo e escapado."""
    folded = "".join(
        ch for ch in unicodedata.normalize("NFKD", term.strip())
        if not unicodedata.combining(ch)
    ).lower()
    escaped = folded.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
