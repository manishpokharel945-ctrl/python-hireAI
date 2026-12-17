"""Lightweight CRM customers and lead lifecycle service."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.exceptions import NotFoundError, ValidationError
from app.models.domain import (
    Conversation,
    Customer,
    CustomerNote,
    Lead,
    Message,
)
from app.schemas.crm import (
    CustomerMergeRequest,
    CustomerNoteCreate,
    CustomerUpdate,
    LeadCreate,
    LeadConvertRequest,
    LeadLostRequest,
    LeadSuggestionRequest,
    LeadUpdate,
)
from app.services.audit import AuditService


class CRMService:
    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.audit = AuditService(db)

    async def list_customers(
        self, q: str | None = None, platform: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        stmt = select(Customer).where(Customer.business_id == self.ctx.business_id)
        if platform:
            stmt = stmt.where(Customer.platform == platform)
        if q:
            pattern = f"%{q}%"
            stmt = stmt.where(func.coalesce(Customer.display_name, "").ilike(pattern))
        count = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = list((await self.db.execute(stmt.order_by(Customer.last_interaction_at.desc().nullslast()).offset(offset).limit(limit))).scalars().all())
        return [await self._serialize_customer(row) for row in rows], count

    async def _serialize_customer(self, customer: Customer) -> dict[str, Any]:
        note_rows = list((await self.db.execute(
            select(CustomerNote).where(CustomerNote.customer_id == customer.id).order_by(CustomerNote.created_at.desc())
        )).scalars().all())
        conversation_count = (await self.db.execute(
            select(func.count(Conversation.id)).where(
                Conversation.business_id == self.ctx.business_id,
                Conversation.customer_id == customer.id,
            )
        )).scalar_one()
        message_count = (await self.db.execute(
            select(func.count(Message.id)).join(Conversation, Message.conversation_id == Conversation.id).where(
                Conversation.business_id == self.ctx.business_id,
                Conversation.customer_id == customer.id,
            )
        )).scalar_one()
        return {
            "id": customer.id,
            "business_id": customer.business_id,
            "platform": customer.platform,
            "platform_user_id": customer.platform_user_id,
            "display_name": customer.display_name,
            "profile_picture_url": customer.profile_picture_url,
            "phone": customer.phone,
            "email": customer.email,
            "communication_preferences": customer.communication_preferences,
            "first_seen_at": customer.first_seen_at,
            "last_interaction_at": customer.last_interaction_at,
            "created_at": customer.created_at,
            "updated_at": customer.updated_at,
            "notes_history": [
                {"id": n.id, "author_id": n.author_id, "note": n.note, "created_at": n.created_at}
                for n in note_rows
            ],
            "conversation_count": conversation_count,
            "message_count": message_count,
        }

    async def get_customer(self, customer_id: UUID) -> dict[str, Any]:
        customer = (await self.db.execute(select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not customer:
            raise NotFoundError("Customer", str(customer_id))
        return await self._serialize_customer(customer)

    async def update_customer(self, customer_id: UUID, body: CustomerUpdate) -> dict[str, Any]:
        customer = (await self.db.execute(select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not customer:
            raise NotFoundError("Customer", str(customer_id))
        for key, value in body.model_dump(exclude_unset=True).items():
            setattr(customer, key, value)
        await self.db.commit()
        await self.db.refresh(customer)
        return await self._serialize_customer(customer)

    async def add_note(self, customer_id: UUID, body: CustomerNoteCreate) -> dict[str, Any]:
        customer = (await self.db.execute(select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not customer:
            raise NotFoundError("Customer", str(customer_id))
        note = CustomerNote(
            business_id=self.ctx.business_id,
            customer_id=customer.id,
            author_id=self.ctx.user_id,
            note=body.note,
        )
        self.db.add(note)
        await self.db.commit()
        await self.db.refresh(note)
        await self.audit.log(
            "customer.note_added",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="customer",
            entity_id=str(customer.id),
        )
        return {"id": note.id, "author_id": note.author_id, "note": note.note, "created_at": note.created_at}

    async def merge_customers(self, body: CustomerMergeRequest) -> dict[str, Any]:
        ids = [body.primary_customer_id, *body.duplicate_customer_ids]
        customers = list((await self.db.execute(select(Customer).where(
            Customer.business_id == self.ctx.business_id,
            Customer.id.in_(ids),
        ))).scalars().all())
        if len(customers) != len(set(ids)):
            raise ValidationError("One or more customers do not belong to this workspace")
        primary = next((c for c in customers if c.id == body.primary_customer_id), None)
        if not primary:
            raise NotFoundError("Customer", str(body.primary_customer_id))
        duplicates = [c for c in customers if c.id in body.duplicate_customer_ids]
        for duplicate in duplicates:
            await self.db.execute(
                Conversation.__table__.update()
                .where(Conversation.customer_id == duplicate.id)
                .values(customer_id=primary.id)
            )
            await self.db.execute(
                Lead.__table__.update()
                .where(Lead.customer_id == duplicate.id)
                .values(customer_id=primary.id)
            )
            await self.db.execute(
                CustomerNote.__table__.update()
                .where(CustomerNote.customer_id == duplicate.id)
                .values(customer_id=primary.id)
            )
            await self.db.delete(duplicate)
        await self.audit.log(
            "customer.merge",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="customer",
            entity_id=str(primary.id),
            details={"duplicate_customer_ids": [str(i) for i in body.duplicate_customer_ids]},
        )
        await self.db.commit()
        return await self._serialize_customer(primary)

    async def export_customer(self, customer_id: UUID) -> dict[str, Any]:
        customer = (await self.db.execute(select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not customer:
            raise NotFoundError("Customer", str(customer_id))
        conversations = list((await self.db.execute(select(Conversation).where(
            Conversation.customer_id == customer.id,
            Conversation.business_id == self.ctx.business_id,
        ))).scalars().all())
        messages = list((await self.db.execute(select(Message).join(
            Conversation, Message.conversation_id == Conversation.id
        ).where(
            Conversation.customer_id == customer.id,
            Conversation.business_id == self.ctx.business_id,
        ))).scalars().all())
        notes = list((await self.db.execute(select(CustomerNote).where(
            CustomerNote.customer_id == customer.id,
        ))).scalars().all())
        await self.audit.log(
            "customer.export",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="customer",
            entity_id=str(customer.id),
        )
        await self.db.commit()
        return {
            "customer": await self._serialize_customer(customer),
            "conversations": [{"id": str(c.id), "status": c.status, "created_at": c.created_at.isoformat()} for c in conversations],
            "messages": [{"id": str(m.id), "direction": m.direction, "body": m.body, "created_at": m.created_at.isoformat()} for m in messages],
            "notes": [{"id": str(n.id), "note": n.note, "author_id": str(n.author_id) if n.author_id else None, "created_at": n.created_at.isoformat()} for n in notes],
        }

    async def anonymize_customer(self, customer_id: UUID) -> None:
        customer = (await self.db.execute(select(Customer).where(
            Customer.id == customer_id,
            Customer.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not customer:
            raise NotFoundError("Customer", str(customer_id))
        customer.display_name = "Anonymous customer"
        customer.profile_picture_url = None
        customer.phone = None
        customer.email = None
        customer.communication_preferences = {"do_not_contact": True, "anonymized": True}
        customer.platform_user_id = f"anon-{customer.id}"
        await self.audit.log(
            "customer.anonymized",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="customer",
            entity_id=str(customer.id),
        )
        await self.db.commit()

    async def list_leads(self, status: str | None = None, assigned_to: UUID | None = None) -> tuple[list[Lead], int]:
        stmt = select(Lead).where(Lead.business_id == self.ctx.business_id)
        if status:
            stmt = stmt.where(Lead.status == status)
        if assigned_to:
            stmt = stmt.where(Lead.assigned_to == assigned_to)
        elif "inbox.view_assigned" in self.ctx.permissions and "customers.edit" not in self.ctx.permissions:
            stmt = stmt.where(Lead.assigned_to == self.ctx.user_id)
        rows = list((await self.db.execute(stmt.order_by(Lead.updated_at.desc()))).scalars().all())
        return rows, len(rows)

    async def create_lead(self, body: LeadCreate) -> Lead:
        lead = Lead(
            business_id=self.ctx.business_id,
            customer_id=body.customer_id,
            conversation_id=body.conversation_id,
            source=body.source,
            interested_product_id=body.interested_product_id,
            interest_text=body.interest_text,
            purchase_intent_score=body.purchase_intent_score,
            status=body.status,
            assigned_to=body.assigned_to,
            follow_up_at=body.follow_up_at,
            notes=body.notes,
            created_by_type="human",
        )
        self.db.add(lead)
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def get_lead(self, lead_id: UUID) -> Lead:
        lead = (await self.db.execute(select(Lead).where(
            Lead.id == lead_id,
            Lead.business_id == self.ctx.business_id,
        ))).scalar_one_or_none()
        if not lead:
            raise NotFoundError("Lead", str(lead_id))
        return lead

    async def update_lead(self, lead_id: UUID, body: LeadUpdate) -> Lead:
        lead = await self.get_lead(lead_id)
        for key, value in body.model_dump(exclude_unset=True).items():
            setattr(lead, key, value)
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def convert_lead(self, lead_id: UUID, body: LeadConvertRequest) -> Lead:
        lead = await self.get_lead(lead_id)
        lead.status = "converted"
        lead.converted_value = body.verified_value
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def lose_lead(self, lead_id: UUID, body: LeadLostRequest) -> Lead:
        lead = await self.get_lead(lead_id)
        lead.status = "lost"
        lead.lost_reason = body.reason
        if body.notes:
            lead.notes = f"{lead.notes}\n{body.notes}".strip() if lead.notes else body.notes
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def suggest_lead(self, body: LeadSuggestionRequest) -> Lead:
        lead = Lead(
            business_id=self.ctx.business_id,
            customer_id=body.customer_id,
            conversation_id=body.conversation_id,
            source=body.source,
            interested_product_id=body.interested_product_id,
            interest_text=body.interest_text,
            purchase_intent_score=body.purchase_intent_score,
            ai_confidence=body.purchase_intent_score,
            trigger_message_id=body.trigger_message_id,
            status="suggested",
            created_by_type="ai_suggestion",
        )
        self.db.add(lead)
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def confirm_suggestion(self, lead_id: UUID) -> Lead:
        lead = await self.get_lead(lead_id)
        if lead.created_by_type != "ai_suggestion" or lead.status != "suggested":
            raise ValidationError("Lead is not a pending AI suggestion")
        lead.status = "new"
        await self.db.commit()
        await self.db.refresh(lead)
        return lead

    async def dismiss_suggestion(self, lead_id: UUID) -> Lead:
        lead = await self.get_lead(lead_id)
        if lead.created_by_type != "ai_suggestion" or lead.status != "suggested":
            raise ValidationError("Lead is not a pending AI suggestion")
        lead.status = "dismissed"
        lead.dismissed_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(lead)
        return lead
