"""Seed script — creates demo data clearly labelled as such.

Usage: python -m app.seeds
Requires DATABASE_URL_SYNC environment variable.
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def seed():
    """Populate the database with clearly labelled demo data."""
    from sqlalchemy import select, text
    from app.core.database import async_session_factory
    from app.core.security import hash_password
    from app.models.user import User
    from app.models.business import Business, BusinessMember
    from app.models.domain import SubscriptionPlan, Subscription, AISetting
    from datetime import datetime, timedelta, timezone

    async with async_session_factory() as db:
        # Enable RLS bypass for seeding transaction
        await db.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))

        # --- Subscription Plans ---
        plans_data = [
            {
                "code": "starter",
                "name": "Starter",
                "price_amount": 999.00,
                "currency": "NPR",
                "billing_interval": "monthly",
                "sort_order": 1,
                "entitlements": {
                    "max_social_accounts": 2,
                    "max_staff_members": 0,
                    "max_workspaces": 1,
                    "monthly_ai_replies": 50,
                    "monthly_content_generations": 10,
                    "features": ["basic_inbox", "basic_analytics"],
                },
            },
            {
                "code": "growth",
                "name": "Growth",
                "price_amount": 1999.00,
                "currency": "NPR",
                "billing_interval": "monthly",
                "sort_order": 2,
                "entitlements": {
                    "max_social_accounts": 5,
                    "max_staff_members": 3,
                    "max_workspaces": 2,
                    "monthly_ai_replies": 200,
                    "monthly_content_generations": 50,
                    "features": [
                        "basic_inbox", "advanced_inbox", "basic_analytics",
                        "content_scheduling", "lead_management",
                    ],
                },
            },
            {
                "code": "professional",
                "name": "Professional",
                "price_amount": 3999.00,
                "currency": "NPR",
                "billing_interval": "monthly",
                "sort_order": 3,
                "entitlements": {
                    "max_social_accounts": 15,
                    "max_staff_members": 10,
                    "max_workspaces": 5,
                    "monthly_ai_replies": 1000,
                    "monthly_content_generations": 200,
                    "features": [
                        "basic_inbox", "advanced_inbox", "basic_analytics",
                        "advanced_analytics", "content_scheduling",
                        "lead_management", "team_access", "automation",
                        "priority_support",
                    ],
                },
            },
        ]

        for plan_data in plans_data:
            result = await db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.code == plan_data["code"])
            )
            if result.scalar_one_or_none() is None:
                plan = SubscriptionPlan(**plan_data)
                db.add(plan)
                print(f"  ✓ Created plan: {plan_data['name']}")
            else:
                print(f"  - Plan already exists: {plan_data['name']}")

        await db.commit()

        # --- Demo User (clearly labelled) ---
        result = await db.execute(
            select(User).where(User.email == "demo@socialpilotai.dev")
        )
        demo_user = result.scalar_one_or_none()
        if demo_user is None:
            demo_user = User(
                email="demo@socialpilotai.dev",
                password_hash=hash_password("demo1234"),
                full_name="[DEMO] Demo User",
                is_active=True,
                email_verified_at=datetime.now(timezone.utc),
            )
            db.add(demo_user)
            await db.flush()
            print("  ✓ Created demo user: demo@socialpilotai.dev / demo1234")
        else:
            print("  - Demo user already exists")

        # --- Demo Business (clearly labelled) ---
        result = await db.execute(
            select(Business).where(Business.slug == "demo-business")
        )
        demo_business = result.scalar_one_or_none()
        if demo_business is None:
            demo_business = Business(
                name="[DEMO] Demo Business",
                slug="demo-business",
                category="retail_shop",
                description="This is a demo business for development. All data is test data.",
                country="NP",
                timezone="Asia/Kathmandu",
                currency="NPR",
            )
            db.add(demo_business)
            await db.flush()

            # Owner membership
            member = BusinessMember(
                business_id=demo_business.id,
                user_id=demo_user.id,
                role="owner",
                status="active",
                joined_at=datetime.now(timezone.utc),
            )
            db.add(member)

            # AI Settings
            ai_settings = AISetting(business_id=demo_business.id)
            db.add(ai_settings)

            # Trial subscription
            starter = await db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.code == "starter")
            )
            plan = starter.scalar_one()
            now = datetime.now(timezone.utc)
            sub = Subscription(
                business_id=demo_business.id,
                plan_id=plan.id,
                status="trialing",
                current_period_start=now,
                current_period_end=now + timedelta(days=14),
            )
            db.add(sub)

            print("  ✓ Created demo business: [DEMO] Demo Business")
        else:
            print("  - Demo business already exists")

        await db.commit()
        print("\n✅ Seed complete!")


if __name__ == "__main__":
    asyncio.run(seed())
