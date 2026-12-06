"""Tenant-scoped repository base.

Every query filters by account_id and excludes soft-deleted rows. Postgres
row-level security is planned as a backstop for the multi-user cloud phase.
"""

import uuid
from typing import Any, cast

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession


class TenantRepository[M]:
    def __init__(self, session: AsyncSession, model: type[M], account_id: uuid.UUID) -> None:
        if not all(hasattr(model, a) for a in ("account_id", "deleted_at", "id")):
            raise TypeError(f"{model.__name__} must be tenant-scoped and soft-deletable")
        self.session = session
        self.model = model
        self.account_id = account_id

    def _select(self) -> Select[Any]:
        m: Any = self.model
        stmt: Select[Any] = select(m).where(m.account_id == self.account_id, m.deleted_at.is_(None))
        return stmt

    def select_all(self) -> Select[Any]:
        return self._select()

    def select_by_id(self, id_: uuid.UUID) -> Select[Any]:
        m: Any = self.model
        return self._select().where(m.id == id_)

    async def list(self) -> list[M]:
        result = await self.session.scalars(self.select_all())
        return cast("list[M]", result.all())

    async def get(self, id_: uuid.UUID) -> M | None:
        result: M | None = await self.session.scalar(self.select_by_id(id_))
        return result
