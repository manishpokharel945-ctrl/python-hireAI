"""Audit logging service — append-only structured audit trail."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import AuditLog


class AuditService:
    """Records security- and business-relevant actions to audit_logs."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def log(
        self,
        action: str,
        *,
        actor_user_id: UUID | None = None,
        actor_type: str = "user",
        business_id: UUID | None = None,
        entity_type: str | None = None,
        entity_id: str | None = None,
        metadata: dict | None = None,
        ip: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Create an audit log entry. Does NOT commit — caller owns the transaction."""
        entry = AuditLog(
            business_id=business_id,
            actor_user_id=actor_user_id,
            actor_type=actor_type,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id) if entity_id else None,
            metadata_=metadata,
            ip=ip,
            user_agent=user_agent,
        )
        self.db.add(entry)
        await self.db.flush()
