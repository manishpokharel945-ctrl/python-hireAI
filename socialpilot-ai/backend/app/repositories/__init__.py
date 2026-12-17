"""Concrete tenant-scoped repositories."""

from uuid import UUID


from app.models.business import BusinessMember
from app.models.domain import (
    AIRun,
    AISetting,
    AuditLog,
    AutomationRule,
    BusinessPolicy,
    Conversation,
    Customer,
    KnowledgeChunk,
    KnowledgeDocument,
    Message,
    Product,
    SocialAccount,
    Subscription,
    UsageRecord,
)
from app.repositories.base import BaseRepository


class BusinessMemberRepository(BaseRepository[BusinessMember]):
    model = BusinessMember

    async def get_by_user(self, user_id: UUID) -> BusinessMember | None:
        stmt = self.scoped_select().where(BusinessMember.user_id == user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_invited_by_email(self, email: str) -> BusinessMember | None:
        stmt = self.scoped_select().where(
            BusinessMember.invitation_email == email.lower().strip(),
            BusinessMember.status == "invited",
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class SocialAccountRepository(BaseRepository[SocialAccount]):
    model = SocialAccount

    async def get_by_platform_account(
        self, platform: str, platform_account_id: str
    ) -> SocialAccount | None:
        stmt = self.scoped_select().where(
            SocialAccount.platform == platform,
            SocialAccount.platform_account_id == platform_account_id,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_connected(self) -> list[SocialAccount]:
        stmt = self.scoped_select().order_by(SocialAccount.created_at.desc())
        result = await self.db.execute(stmt)
        return list(result.scalars().all())


class CustomerRepository(BaseRepository[Customer]):
    model = Customer

    async def get_by_platform_user(
        self, platform: str, platform_user_id: str
    ) -> Customer | None:
        stmt = self.scoped_select().where(
            Customer.platform == platform,
            Customer.platform_user_id == platform_user_id,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class ConversationRepository(BaseRepository[Conversation]):
    model = Conversation

    def inbox_scoped_select(self):
        """Enforce inbox.view_all vs inbox.view_assigned at the repository query layer."""
        stmt = self.scoped_select()
        if not self.ctx.has_permission("inbox.view_all"):
            stmt = stmt.where(Conversation.assigned_to == self.ctx.user_id)
        return stmt

    async def get_visible_by_id(self, conversation_id: UUID) -> Conversation | None:
        stmt = self.inbox_scoped_select().where(Conversation.id == conversation_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_account_and_customer(
        self, social_account_id: UUID, customer_id: UUID
    ) -> Conversation | None:
        stmt = self.scoped_select().where(
            Conversation.social_account_id == social_account_id,
            Conversation.customer_id == customer_id,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class MessageRepository(BaseRepository[Message]):
    model = Message

    async def get_by_platform_message_id(
        self, social_account_id: UUID, platform_message_id: str
    ) -> Message | None:
        stmt = self.scoped_select().where(
            Message.social_account_id == social_account_id,
            Message.platform_message_id == platform_message_id,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_client_idempotency_key(
        self, conversation_id: UUID, client_idempotency_key: str
    ) -> Message | None:
        stmt = self.scoped_select().where(
            Message.conversation_id == conversation_id,
            Message.client_idempotency_key == client_idempotency_key,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class ProductRepository(BaseRepository[Product]):
    model = Product


class BusinessPolicyRepository(BaseRepository[BusinessPolicy]):
    model = BusinessPolicy

    async def get_for_business(self) -> BusinessPolicy | None:
        stmt = self.scoped_select().limit(1)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class KnowledgeDocumentRepository(BaseRepository[KnowledgeDocument]):
    model = KnowledgeDocument


class KnowledgeChunkRepository(BaseRepository[KnowledgeChunk]):
    model = KnowledgeChunk

    async def list_by_document(self, document_id: UUID) -> list[KnowledgeChunk]:
        stmt = (
            self.scoped_select()
            .where(KnowledgeChunk.document_id == document_id)
            .order_by(KnowledgeChunk.chunk_index.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())


class AISettingRepository(BaseRepository[AISetting]):
    model = AISetting

    async def get_for_business(self) -> AISetting | None:
        stmt = self.scoped_select().limit(1)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class AIRunRepository(BaseRepository[AIRun]):
    model = AIRun

    async def get_by_message_id(self, message_id: UUID) -> AIRun | None:
        stmt = self.scoped_select().where(AIRun.message_id == message_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


class AutomationRuleRepository(BaseRepository[AutomationRule]):
    model = AutomationRule


class SubscriptionRepository(BaseRepository[Subscription]):
    model = Subscription


class UsageRecordRepository(BaseRepository[UsageRecord]):
    model = UsageRecord


class AuditLogRepository(BaseRepository[AuditLog]):
    model = AuditLog
