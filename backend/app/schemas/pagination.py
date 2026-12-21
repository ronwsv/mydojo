"""Envelope genérico para respostas paginadas.

Uso:
    from app.schemas.pagination import Page

    @router.get("/", response_model=Page[StudentList])
    def list_students(...) -> Page[StudentList]:
        items = session.exec(query.offset(skip).limit(limit)).all()
        total = session.exec(select(func.count()).select_from(count_query)).one()
        return Page(items=items, total=total, skip=skip, limit=limit)
"""
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int  # total que match os filtros (sem skip/limit)
    skip: int
    limit: int
