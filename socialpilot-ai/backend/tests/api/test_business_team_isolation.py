"""API tests for tenant isolation, RBAC permissions, entitlements, and team invites."""

from unittest.mock import patch
from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.domain import Subscription, SubscriptionPlan


async def _auth_user(client: AsyncClient, email: str, name: str) -> str:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123", "full_name": name},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123"},
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


async def _create_business(client: AsyncClient, token: str, name: str) -> dict:
    res = await client.post(
        "/api/v1/businesses",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": name, "category": "retail_shop"},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _upgrade_business_plan(
    db_session: AsyncSession, business_id: str, plan_code: str
) -> None:
    plan = (
        await db_session.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code)
        )
    ).scalar_one()
    sub = (
        await db_session.execute(
            select(Subscription).where(Subscription.business_id == UUID(business_id))
        )
    ).scalar_one()
    sub.plan_id = plan.id
    await db_session.commit()


@pytest.mark.asyncio
class TestTenantIsolation:
    """Create two businesses and prove User A cannot read/update/delete Business B."""

    async def test_cross_tenant_access_blocked_across_endpoints(
        self, client: AsyncClient
    ):
        token_a = await _auth_user(client, "ownera@test.com", "Owner A")
        token_b = await _auth_user(client, "ownerb@test.com", "Owner B")

        biz_a = await _create_business(client, token_a, "Business A")
        biz_b = await _create_business(client, token_b, "Business B")

        # User A lists businesses -> sees only Business A
        list_a = await client.get(
            "/api/v1/businesses", headers={"Authorization": f"Bearer {token_a}"}
        )
        assert list_a.status_code == 200
        assert [b["id"] for b in list_a.json()["items"]] == [biz_a["id"]]

        # User A cannot GET, PATCH, DELETE, or switch to Business B
        for method, path, body in [
            ("GET", f"/api/v1/businesses/{biz_b['id']}", None),
            ("PATCH", f"/api/v1/businesses/{biz_b['id']}", {"name": "Hacked"}),
            ("DELETE", f"/api/v1/businesses/{biz_b['id']}", None),
            ("POST", f"/api/v1/businesses/{biz_b['id']}/switch", None),
        ]:
            res = await client.request(
                method,
                path,
                headers={"Authorization": f"Bearer {token_a}"},
                json=body,
            )
            assert res.status_code == 403, f"Expected 403 for {method} {path}, got {res.status_code}"

        # Even if User A passes their own X-Business-ID header alongside Business B's path ID -> 403 TENANT_MISMATCH
        mismatch = await client.get(
            f"/api/v1/businesses/{biz_b['id']}",
            headers={
                "Authorization": f"Bearer {token_a}",
                "X-Business-ID": biz_a["id"],
            },
        )
        assert mismatch.status_code == 403
        assert mismatch.json()["error"]["code"] == "TENANT_MISMATCH"

        # User A cannot access Business B's team members or invite staff to Business B
        team_b = await client.get(
            "/api/v1/team/members",
            headers={
                "Authorization": f"Bearer {token_a}",
                "X-Business-ID": biz_b["id"],
            },
        )
        assert team_b.status_code == 403

        invite_b = await client.post(
            "/api/v1/team/invite",
            headers={
                "Authorization": f"Bearer {token_a}",
                "X-Business-ID": biz_b["id"],
            },
            json={"email": "intruder@test.com", "role": "staff"},
        )
        assert invite_b.status_code == 403


@pytest.mark.asyncio
class TestEntitlementsAndInvitesAndRBAC:
    """Test Starter/Growth limits, invite acceptance, and role/permission enforcement."""

    async def test_entitlement_limits_workspaces_and_staff(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        token = await _auth_user(client, "planowner@test.com", "Plan Owner")
        biz = await _create_business(client, token, "Starter Biz")

        # Starter allows max_workspaces = 1 -> creating a 2nd workspace fails
        second = await client.post(
            "/api/v1/businesses",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "Second Biz"},
        )
        assert second.status_code == 403
        assert second.json()["error"]["code"] == "ENTITLEMENT_EXCEEDED"

        # Starter allows max_staff_members = 0 -> inviting staff fails
        inv = await client.post(
            "/api/v1/team/invite",
            headers={
                "Authorization": f"Bearer {token}",
                "X-Business-ID": biz["id"],
            },
            json={"email": "staff1@test.com", "role": "staff"},
        )
        assert inv.status_code == 403
        assert inv.json()["error"]["code"] == "ENTITLEMENT_EXCEEDED"

        # Upgrade to Growth (max_workspaces=2, max_staff_members=3)
        await _upgrade_business_plan(db_session, biz["id"], "growth")

        second_ok = await client.post(
            "/api/v1/businesses",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "Second Biz"},
        )
        assert second_ok.status_code == 201

    async def test_invite_flow_and_rbac_permissions(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        owner_token = await _auth_user(client, "boss@test.com", "Boss")
        biz = await _create_business(client, owner_token, "Nepali Fashion Store")
        await _upgrade_business_plan(db_session, biz["id"], "growth")

        sent_emails: list[str] = []

        class _FakeEmail:
            async def send(self, to: str, subject: str, body_text: str, body_html=None):
                sent_emails.append(body_text)
                return True

        with patch("app.services.team.get_email_backend", return_value=_FakeEmail()):
            inv_res = await client.post(
                "/api/v1/team/invite",
                headers={
                    "Authorization": f"Bearer {owner_token}",
                    "X-Business-ID": biz["id"],
                },
                json={"email": "staff@test.com", "role": "staff"},
            )
            assert inv_res.status_code == 201, inv_res.text
            staff_member_id = inv_res.json()["id"]
            assert inv_res.json()["status"] == "invited"

            # Duplicate invite rejected
            dup = await client.post(
                "/api/v1/team/invite",
                headers={
                    "Authorization": f"Bearer {owner_token}",
                    "X-Business-ID": biz["id"],
                },
                json={"email": "staff@test.com", "role": "staff"},
            )
            assert dup.status_code == 409

        invite_token = sent_emails[-1].split("token=")[1].split()[0]

        # Accept invite as new user
        accept_res = await client.post(
            f"/api/v1/team/invitations/{invite_token}/accept",
            json={"full_name": "Staff Member", "password": "StaffPassword1"},
        )
        assert accept_res.status_code == 200, accept_res.text

        # Reusing invite token fails
        reuse_res = await client.post(
            f"/api/v1/team/invitations/{invite_token}/accept",
            json={"full_name": "Staff Member", "password": "StaffPassword1"},
        )
        assert reuse_res.status_code == 404

        # Staff logs in and switches to business
        staff_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "staff@test.com", "password": "StaffPassword1"},
        )
        staff_token = staff_login.json()["access_token"]

        switch_res = await client.post(
            f"/api/v1/businesses/{biz['id']}/switch",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
        assert switch_res.status_code == 200
        assert switch_res.json()["membership"]["role"] == "staff"
        assert "business.view" in switch_res.json()["membership"]["permissions"]
        assert "business.edit" not in switch_res.json()["membership"]["permissions"]

        # Staff CAN view business and team members
        assert (
            await client.get(
                f"/api/v1/businesses/{biz['id']}",
                headers={"Authorization": f"Bearer {staff_token}"},
            )
        ).status_code == 200
        assert (
            await client.get(
                "/api/v1/team/members",
                headers={
                    "Authorization": f"Bearer {staff_token}",
                    "X-Business-ID": biz["id"],
                },
            )
        ).status_code == 200

        # Staff CANNOT edit business, delete business, or invite members
        edit_denied = await client.patch(
            f"/api/v1/businesses/{biz['id']}",
            headers={"Authorization": f"Bearer {staff_token}"},
            json={"name": "Renamed By Staff"},
        )
        assert edit_denied.status_code == 403
        assert edit_denied.json()["error"]["code"] == "PERMISSION_DENIED"

        del_denied = await client.delete(
            f"/api/v1/businesses/{biz['id']}",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
        assert del_denied.status_code == 403

        inv_denied = await client.post(
            "/api/v1/team/invite",
            headers={
                "Authorization": f"Bearer {staff_token}",
                "X-Business-ID": biz["id"],
            },
            json={"email": "another@test.com", "role": "staff"},
        )
        assert inv_denied.status_code == 403

        # Owner grants business.edit to staff via custom permissions
        perm_res = await client.patch(
            f"/api/v1/team/members/{staff_member_id}/permissions",
            headers={
                "Authorization": f"Bearer {owner_token}",
                "X-Business-ID": biz["id"],
            },
            json={"permissions": {"granted": ["business.edit"], "revoked": []}},
        )
        assert perm_res.status_code == 200

        # Now staff CAN edit business
        edit_ok = await client.patch(
            f"/api/v1/businesses/{biz['id']}",
            headers={"Authorization": f"Bearer {staff_token}"},
            json={"description": "Updated by authorized staff"},
        )
        assert edit_ok.status_code == 200

        # Owner removes staff -> staff loses access immediately
        rem_res = await client.delete(
            f"/api/v1/team/members/{staff_member_id}",
            headers={
                "Authorization": f"Bearer {owner_token}",
                "X-Business-ID": biz["id"],
            },
        )
        assert rem_res.status_code == 200

        after_rem = await client.get(
            f"/api/v1/businesses/{biz['id']}",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
        assert after_rem.status_code == 403
