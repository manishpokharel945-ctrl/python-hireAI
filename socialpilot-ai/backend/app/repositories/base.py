"""Tenant-scoped base repository and concrete repositories."""

from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import Select, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.exceptions import TenantMismatchError

ModelT = TypeVar("ModelT")


class BaseRepository(Generic[ModelT]):
    """
    Base repository enforcing tenant isolation at the data-access layer.

    Every query, insert, update, and delete automatically filters by or sets
    `business_id == ctx.business_id`, making cross-tenant data leaks via a
    forgotten WHERE clause impossible.
    """

    model: type[ModelT]

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        if ctx is None or not getattr(ctx, "business_id", None):
            raise ValueError("TenantContext with a valid business_id is required")
        if not hasattr(self.model, "business_id"):
            raise TypeError(f"{self.model.__name__} must have a business_id column")
        self.db = db
        self.ctx = ctx

    def scoped_select(self) -> Select[tuple[ModelT]]:
        """Return a SELECT statement pre-filtered to the active tenant."""
        return select(self.model).where(self.model.business_id == self.ctx.business_id)  # type: ignore[attr-defined]

    async def get_by_id(self, entity_id: UUID) -> ModelT | None:
        """Fetch a single entity by ID within the current tenant."""
        stmt = self.scoped_select().where(self.model.id == entity_id)  # type: ignore[attr-defined]
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_all(self, *, limit: int = 100, offset: int = 0) -> list[ModelT]:
        """List entities belonging to the current tenant."""
        stmt = self.scoped_select().limit(limit).offset(offset)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create(self, **kwargs) -> ModelT:
        """Create a new entity scoped to the current tenant."""
        if "business_id" in kwargs and kwargs["business_id"] != self.ctx.business_id:
            raise TenantMismatchError()
        kwargs["business_id"] = self.ctx.business_id
        instance = self.model(**kwargs)
        self.db.add(instance)
        await self.db.flush()
        return instance

    async def add(self, instance: ModelT) -> ModelT:
        """Persist an entity instance after verifying or setting its tenant."""
        existing_bid = getattr(instance, "business_id", None)
        if existing_bid is not None and existing_bid != self.ctx.business_id:
            raise TenantMismatchError()
        setattr(instance, "business_id", self.ctx.business_id)
        self.db.add(instance)
        await self.db.flush()
        return instance

    async def update_by_id(self, entity_id: UUID, **values) -> int:
        """Update an entity by ID within the current tenant. Returns affected row count."""
        if "business_id" in values and values["business_id"] != self.ctx.business_id:
            raise TenantMismatchError()
        values.pop("business_id", None)
        stmt = (
            update(self.model)
            .where(
                self.model.id == entity_id,  # type: ignore[attr-defined]
                self.model.business_id == self.ctx.business_id,  # type: ignore[attr-defined]
            )
            .values(**values)
        )
        result = await self.db.execute(stmt)
        return result.rowcount or 0

    async def delete_by_id(self, entity_id: UUID) -> int:
        """Delete an entity by ID within the current tenant. Returns affected row count."""
        stmt = delete(self.model).where(
            self.model.id == entity_id,  # type: ignore[attr-defined]
            self.model.business_id == self.ctx.business_id,  # type: ignore[attr-defined]
        )
        result = await self.db.execute(stmt)
        return result.rowcount or 0
