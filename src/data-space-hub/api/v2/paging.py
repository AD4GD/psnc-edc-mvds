from dataclasses import dataclass
from typing import Annotated

from fastapi import Query
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


@dataclass(frozen=True)
class Paging:
    offset: int
    limit: int


def paging(offset: Annotated[int, Query()] = 0, limit: Annotated[int, Query()] = DEFAULT_LIMIT) -> Paging:
    """Out-of-range values are clamped rather than refused, as the portal's mock does."""
    return Paging(offset=max(0, offset), limit=min(max(1, limit), MAX_LIMIT))


async def fetch_page(db: AsyncSession, statement: Select, page: Paging) -> tuple[list, int]:
    """The rows of one page of `statement`, which must be ordered, and the total without paging."""
    total = await db.scalar(select(func.count()).select_from(statement.order_by(None).subquery()))
    rows = (await db.scalars(statement.offset(page.offset).limit(page.limit))).unique().all()
    return list(rows), total or 0


def contains(column, text: str):
    """Case-insensitive substring match, with LIKE's wildcards taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")
