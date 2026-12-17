"""Unit tests for BaseRepository tenant isolation and security helpers."""


import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import TenantContext
from app.core.exceptions import TenantMismatchError
from app.core.security import generate_csrf_token, verify_csrf_token
from app.models.business import Business, BusinessMember
from app.models.user import User
from app.repositories import BusinessMemberRepository


class TestCSRFTokens:
    def test_csrf_verify_matching_tokens(self):
        token = generate_csrf_token()
        assert verify_csrf_token(token, token) is True

    def test_csrf_verify_mismatch(self):
        assert verify_csrf_token("token-a", "token-b") is False

    def test_csrf_verify_missing(self):
        assert verify_csrf_token(None, "token") is False
        assert verify_csrf_token("token", None) is False


@pytest.mark.asyncio
class TestBaseRepositoryIsolation:
    """Prove BaseRepository makes cross-tenant queries/mutations impossible."""

    async def test_requires_valid_tenant_context(self, db_session: AsyncSession):
        with pytest.raises(ValueError):
            BusinessMemberRepository(db_session, None)  # type: ignore[arg-type]

    async def test_repository_blocks_cross_tenant_reads_and_writes(
        self, db_session: AsyncSession
    ):
        user_a = User(email="a@repo.test", password_hash="x", full_name="User A")
        user_b = User(email="b@repo.test", password_hash="x", full_name="User B")
        biz_a = Business(name="Biz A", slug="biz-a-repo")
        biz_b = Business(name="Biz B", slug="biz-b-repo")
        db_session.add_all([user_a, user_b, biz_a, biz_b])
        await db_session.flush()

        member_b = BusinessMember(
            business_id=biz_b.id, user_id=user_b.id, role="owner", status="active"
        )
        db_session.add(member_b)
        await db_session.commit()

        ctx_a = TenantContext(
            user_id=user_a.id,
            business_id=biz_a.id,
            role="owner",
            permissions=["team.view"],
        )
        repo_a = BusinessMemberRepository(db_session, ctx_a)

        # Cannot read Business B's member through Business A's repository
        assert await repo_a.get_by_id(member_b.id) is None
        assert await repo_a.list_all() == []

        # Cannot update or delete Business B's member
        assert await repo_a.update_by_id(member_b.id, role="staff") == 0
        assert await repo_a.delete_by_id(member_b.id) == 0

        # Cannot create a record tagged with Business B's ID
        with pytest.raises(TenantMismatchError):
            await repo_a.create(
                business_id=biz_b.id,
                user_id=user_a.id,
                role="staff",
                status="active",
            )

        # Creating without business_id automatically stamps ctx_a.business_id
        created = await repo_a.create(
            user_id=user_a.id, role="owner", status="active"
        )
        assert created.business_id == biz_a.id
        assert len(await repo_a.list_all()) == 1
