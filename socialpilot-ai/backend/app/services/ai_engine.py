"""AI Engine Service — inbound automation, approval workflow, pause/resume, playground & takeover."""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm.client import LLMClient
from app.ai.pipeline import (
    AIPipelineState,
    format_business_hours_summary,
    is_within_business_hours,
    run_ai_pipeline,
)
from app.ai.safety import sanitize_custom_instructions
from app.core.config import get_settings
from app.core.dependencies import TenantContext, set_rls_context
from app.core.exceptions import AIProviderUnavailableError, NotFoundError, ValidationError
from app.core.state_store import publish_sse_event
from app.integrations.social.registry import get_adapter
from app.models.business import Business
from app.models.domain import (
    AIRun,
    AISetting,
    AutomationRule,
    BusinessPolicy,
    Customer,
    Message,
    PlatformAlert,
    SocialAccount,
)
from app.repositories import (
    AIRunRepository,
    AISettingRepository,
    AutomationRuleRepository,
    BusinessPolicyRepository,
    ConversationRepository,
    MessageRepository,
)
from app.schemas.ai import AISettingUpdate, AutomationRuleCreate, AutomationRuleUpdate
from app.services.audit import AuditService
from app.services.entitlement import EntitlementService
from app.services.inbox import _enqueue_outbound_task
from app.services.knowledge import KnowledgeRetriever

logger = structlog.get_logger(__name__)

DEFAULT_PERMITTED_INTENTS = [
    "greeting",
    "product_inquiry",
    "price_inquiry",
    "availability_inquiry",
    "delivery_inquiry",
    "business_hours",
    "location",
    "payment",
]
DEFAULT_RESTRICTED_INTENTS = [
    "refund_request",
    "complaint",
    "legal",
    "personal_data_request",
    "discount_request",
    "human_request",
    "order_status",
]


def _serialize_policy(pol: BusinessPolicy | None) -> dict[str, Any] | None:
    if pol is None:
        return None
    return {
        "delivery_policy": pol.delivery_policy,
        "delivery_charges": pol.delivery_charges,
        "return_policy": pol.return_policy,
        "payment_methods": pol.payment_methods,
        "contact_info": pol.contact_info,
        "hours_exceptions": pol.hours_exceptions,
        "discount_rules": pol.discount_rules,
    }


def _serialize_business(biz: Business) -> dict[str, Any]:
    return {
        "name": biz.name,
        "category": biz.category,
        "description": biz.description,
        "address": biz.address,
        "phone": biz.phone,
        "email": biz.email,
        "website": biz.website,
        "timezone": biz.timezone,
        "currency": biz.currency,
        "business_hours": biz.business_hours,
        "business_hours_summary": format_business_hours_summary(biz.business_hours),
    }


def _serialize_ai_setting(cfg: AISetting) -> dict[str, Any]:
    return {
        "automation_mode": cfg.automation_mode,
        "brand_voice": cfg.brand_voice,
        "brand_voice_examples": cfg.brand_voice_examples or [],
        "language_preferences": cfg.language_preferences or {},
        "confidence_threshold": cfg.confidence_threshold,
        "max_auto_messages_per_conversation": cfg.max_auto_messages_per_conversation,
        "max_consecutive_auto_replies": cfg.max_consecutive_auto_replies,
        "auto_reply_enabled": cfg.auto_reply_enabled,
        "paused_at": cfg.paused_at,
        "business_hours_only": cfg.business_hours_only,
        "out_of_hours_template": cfg.out_of_hours_template,
        "handoff_message_template": cfg.handoff_message_template,
        "permitted_intents": cfg.permitted_intents or DEFAULT_PERMITTED_INTENTS,
        "restricted_intents": cfg.restricted_intents or DEFAULT_RESTRICTED_INTENTS,
        "escalation_rules": cfg.escalation_rules or {},
        "custom_instructions": cfg.custom_instructions,
    }


class AIEngineService:
    """Tenant-scoped service coordinating AI configuration, execution, approvals & pause."""

    def __init__(self, db: AsyncSession, ctx: TenantContext):
        self.db = db
        self.ctx = ctx
        self.setting_repo = AISettingRepository(db, ctx)
        self.run_repo = AIRunRepository(db, ctx)
        self.rule_repo = AutomationRuleRepository(db, ctx)
        self.policy_repo = BusinessPolicyRepository(db, ctx)
        self.conv_repo = ConversationRepository(db, ctx)
        self.msg_repo = MessageRepository(db, ctx)
        self.audit = AuditService(db)
        self.entitlement = EntitlementService(db)

    async def get_or_create_settings(self) -> AISetting:
        cfg = await self.setting_repo.get_for_business()
        if cfg is None:
            cfg = await self.setting_repo.create(
                automation_mode="assisted",
                brand_voice="Warm, polite, concise, honest",
                brand_voice_examples=[],
                language_preferences={"reply_mode": "match_customer", "primary": "en"},
                confidence_threshold=0.75,
                max_auto_messages_per_conversation=5,
                max_consecutive_auto_replies=3,
                auto_reply_enabled=False,
                business_hours_only=True,
                permitted_intents=list(DEFAULT_PERMITTED_INTENTS),
                restricted_intents=list(DEFAULT_RESTRICTED_INTENTS),
                escalation_rules={"keywords": ["lawyer", "refund", "scam", "complaint"]},
            )
            await self.db.commit()
            await self.db.refresh(cfg)
        return cfg

    async def get_settings_with_usage(self) -> dict[str, Any]:
        cfg = await self.get_or_create_settings()
        usage = await self.entitlement.get_ai_usage_summary(self.ctx.business_id)
        return {
            "id": cfg.id,
            "business_id": cfg.business_id,
            "automation_mode": cfg.automation_mode,
            "brand_voice": cfg.brand_voice,
            "brand_voice_examples": cfg.brand_voice_examples,
            "language_preferences": cfg.language_preferences,
            "confidence_threshold": cfg.confidence_threshold,
            "max_auto_messages_per_conversation": cfg.max_auto_messages_per_conversation,
            "max_consecutive_auto_replies": cfg.max_consecutive_auto_replies,
            "auto_reply_enabled": cfg.auto_reply_enabled,
            "paused_at": cfg.paused_at,
            "paused_by": cfg.paused_by,
            "business_hours_only": cfg.business_hours_only,
            "out_of_hours_template": cfg.out_of_hours_template,
            "handoff_message_template": cfg.handoff_message_template,
            "permitted_intents": cfg.permitted_intents,
            "restricted_intents": cfg.restricted_intents,
            "escalation_rules": cfg.escalation_rules,
            "custom_instructions": cfg.custom_instructions,
            "ai_usage": usage,
            "updated_at": cfg.updated_at,
        }

    async def update_settings(self, data: AISettingUpdate) -> dict[str, Any]:
        cfg = await self.get_or_create_settings()
        updates = data.model_dump(exclude_unset=True)
        confirm_auto = bool(updates.pop("confirm_automatic", False))

        new_mode = updates.get("automation_mode", cfg.automation_mode)
        new_auto_enabled = updates.get("auto_reply_enabled", cfg.auto_reply_enabled)
        if (
            (new_mode == "automatic" and cfg.automation_mode != "automatic")
            or (new_auto_enabled and not cfg.auto_reply_enabled)
        ) and not confirm_auto:
            raise ValidationError(
                "Enabling automatic replies requires explicit confirmation (confirm_automatic=true)."
            )

        if "custom_instructions" in updates:
            updates["custom_instructions"] = sanitize_custom_instructions(
                updates["custom_instructions"]
            )
        if "brand_voice_examples" in updates and updates["brand_voice_examples"] is not None:
            updates["brand_voice_examples"] = [
                ex.model_dump() if hasattr(ex, "model_dump") else ex
                for ex in updates["brand_voice_examples"]
            ]

        for k, v in updates.items():
            setattr(cfg, k, v)

        await self.audit.log(
            "ai.settings_updated",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="ai_setting",
            entity_id=str(cfg.id),
            metadata={"automation_mode": cfg.automation_mode, "auto_reply_enabled": cfg.auto_reply_enabled},
        )
        await self.db.commit()
        await self.db.refresh(cfg)
        return await self.get_settings_with_usage()

    async def pause_ai(self, reason: str | None = None) -> dict[str, Any]:
        cfg = await self.get_or_create_settings()
        cfg.paused_at = datetime.now(timezone.utc)
        cfg.paused_by = self.ctx.user_id
        await self.audit.log(
            "ai.paused",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="ai_setting",
            entity_id=str(cfg.id),
            metadata={"reason": reason},
        )
        await self.db.commit()
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"ai_paused_{int(datetime.now(timezone.utc).timestamp())}",
                "type": "ai.paused",
                "business_id": str(self.ctx.business_id),
                "paused_at": cfg.paused_at.isoformat(),
            },
        )
        return await self.get_settings_with_usage()

    async def resume_ai(self) -> dict[str, Any]:
        cfg = await self.get_or_create_settings()
        cfg.paused_at = None
        cfg.paused_by = None
        await self.audit.log(
            "ai.resumed",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="ai_setting",
            entity_id=str(cfg.id),
        )
        await self.db.commit()
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"ai_resumed_{int(datetime.now(timezone.utc).timestamp())}",
                "type": "ai.resumed",
                "business_id": str(self.ctx.business_id),
            },
        )
        return await self.get_settings_with_usage()

    async def _build_initial_state(
        self,
        *,
        customer_message: str,
        recent_history: list[dict[str, str]],
        conv_ai_enabled: bool = True,
        consecutive_ai_replies: int = 0,
        messaging_window_open: bool = True,
        check_budget: bool = True,
    ) -> AIPipelineState:
        biz = (
            await self.db.execute(
                select(Business).where(Business.id == self.ctx.business_id)
            )
        ).scalar_one()
        pol = await self.policy_repo.get_for_business()
        cfg = await self.get_or_create_settings()
        rules = await self.rule_repo.list_all(limit=100)
        rule_dicts = [
            {
                "id": str(r.id),
                "name": r.name,
                "rule_type": r.rule_type,
                "intent": r.intent,
                "action": r.action,
                "conditions": r.conditions or {},
                "priority": r.priority,
                "is_active": r.is_active,
            }
            for r in rules
        ]

        budget_ok = True
        budget_reason: str | None = None
        if check_budget:
            budget_ok = await self.entitlement.check_ai_reply_allowance(self.ctx.business_id)
            if not budget_ok:
                budget_reason = "monthly_ai_reply_quota_exceeded"

        within_hours = is_within_business_hours(
            biz.timezone,
            biz.business_hours,
            pol.hours_exceptions if pol else None,
        )
        return {
            "customer_message": customer_message,
            "recent_history": recent_history,
            "business_profile": _serialize_business(biz),
            "policy": _serialize_policy(pol),
            "ai_settings": _serialize_ai_setting(cfg),
            "automation_rules": rule_dicts,
            "conv_ai_enabled": conv_ai_enabled,
            "consecutive_ai_replies": consecutive_ai_replies,
            "messaging_window_open": messaging_window_open,
            "within_business_hours": within_hours,
            "budget_ok": budget_ok,
            "budget_reason": budget_reason,
        }

    async def _get_recent_history(self, conversation_id: UUID) -> list[dict[str, str]]:
        limit = get_settings().ai_context_window_messages
        stmt = (
            self.msg_repo.scoped_select()
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        msgs = list((await self.db.execute(stmt)).scalars().all())
        msgs.reverse()
        return [
            {"sender_type": m.sender_type, "body": m.body or ""}
            for m in msgs
            if m.content_type != "system" and m.body
        ]

    async def process_inbound_message(
        self,
        conversation_id: UUID,
        message_id: UUID,
        *,
        llm_client: LLMClient | None = None,
    ) -> AIRun | None:
        """Execute inbound AI pipeline idempotently for a newly stored customer message."""
        existing = await self.run_repo.get_by_message_id(message_id)
        if existing is not None:
            return existing

        conv = await self.conv_repo.get_by_id(conversation_id)
        msg = await self.msg_repo.get_by_id(message_id)
        if conv is None or msg is None or msg.direction != "inbound":
            return None

        window_open = True
        if conv.social_account_id:
            acc = (
                await self.db.execute(
                    select(SocialAccount).where(
                        SocialAccount.id == conv.social_account_id,
                        SocialAccount.business_id == self.ctx.business_id,
                    )
                )
            ).scalar_one_or_none()
            if acc:
                window_open = get_adapter(acc.platform).get_messaging_window(conv).is_open

        history = await self._get_recent_history(conv.id)
        initial_state = await self._build_initial_state(
            customer_message=msg.body or "",
            recent_history=history,
            conv_ai_enabled=conv.ai_enabled,
            consecutive_ai_replies=conv.consecutive_ai_replies,
            messaging_window_open=window_open,
            check_budget=True,
        )

        retriever = KnowledgeRetriever(self.db, self.ctx)
        try:
            res = await run_ai_pipeline(
                initial_state,
                llm_client=llm_client,
                retriever_fn=lambda q: retriever.retrieve(q, top_k=5),
            )
        except AIProviderUnavailableError as exc:
            # Safe degradation: never fail silently, never fake a reply, alert staff
            run = await self.run_repo.create(
                conversation_id=conv.id,
                message_id=msg.id,
                detected_language=initial_state.get("detected_language"),
                final_action="provider_unavailable",
                approval_status="none",
                error=str(exc),
            )
            conv.ai_unavailable_flag = True
            conv.ai_status_note = "AI unavailable, needs staff"
            if conv.status in ("new", "open", "ai_handling"):
                conv.status = "waiting_for_staff"
            alert = PlatformAlert(
                business_id=self.ctx.business_id,
                alert_type="ai_provider_unavailable",
                severity="error",
                message=f"AI provider unavailable for conversation {conv.id}: {exc}",
                metadata_={"conversation_id": str(conv.id), "message_id": str(msg.id)},
            )
            self.db.add(alert)
            await self.db.commit()
            await self.db.refresh(run)
            await publish_sse_event(
                str(self.ctx.business_id),
                {
                    "id": f"conv_ai_unavail_{conv.id}",
                    "type": "conversation.updated",
                    "business_id": str(self.ctx.business_id),
                    "conversation_id": str(conv.id),
                    "status": conv.status,
                    "ai_unavailable_flag": True,
                    "ai_status_note": conv.ai_status_note,
                },
            )
            return run

        msg.detected_language = res.get("detected_language")
        cls = res.get("classification") or {}
        decision = res.get("policy_decision") or {}
        action = str(decision.get("action") or "SUGGEST_ONLY")
        reasons = list(decision.get("reasons") or [])
        now = datetime.now(timezone.utc)

        approval_status = "none"
        final_action = action.lower()
        if action == "AUTO_SEND":
            approval_status = "auto_sent"
            final_action = "auto_replied"
        elif action == "REQUIRE_APPROVAL":
            approval_status = "pending"
            final_action = "pending_approval"
        elif action == "ESCALATE":
            final_action = "escalated"

        sources_summary = [
            {
                "document_id": str(s.get("document_id")) if s.get("document_id") else None,
                "document_title": s.get("document_title"),
                "chunk_id": str(s.get("chunk_id")) if s.get("chunk_id") else None,
                "page": s.get("page"),
                "score": s.get("score"),
            }
            for s in (res.get("kb_sources") or [])
        ]

        run = await self.run_repo.create(
            conversation_id=conv.id,
            message_id=msg.id,
            detected_language=res.get("detected_language"),
            detected_intent=cls.get("intent"),
            detected_urgency=cls.get("urgency"),
            purchase_intent_score=cls.get("purchase_intent_score"),
            sensitive_flags=cls.get("sensitive_flags"),
            confidence=min(
                float(cls.get("confidence", 0.0)),
                float((res.get("generated_reply") or {}).get("confidence", 0.0)),
            ),
            retrieved_sources=sources_summary,
            model=res.get("model_used"),
            prompt_version=res.get("prompt_version"),
            prompt_tokens=res.get("prompt_tokens"),
            completion_tokens=res.get("completion_tokens"),
            cost_estimate=res.get("cost_estimate"),
            draft_reply=res.get("draft_reply"),
            grounding_passed=res.get("grounding_passed"),
            grounding_errors=res.get("grounding_errors"),
            prompt_injection_detected=bool(
                res.get("prompt_injection_detected") or res.get("kb_injection_detected")
            ),
            policy_decision=decision,
            final_action=final_action,
            approval_status=approval_status,
            latency_ms=res.get("latency_ms"),
        )

        conv.ai_unavailable_flag = False
        conv.ai_status_note = None
        outbound_msg: Message | None = None

        if action == "AUTO_SEND":
            outbound_msg = await self.msg_repo.create(
                conversation_id=conv.id,
                social_account_id=conv.social_account_id,
                direction="outbound",
                sender_type="ai",
                content_type="text",
                body=res.get("draft_reply"),
                delivery_status="queued",
                platform_timestamp=now,
                metadata_={
                    "ai_run_id": str(run.id),
                    "ai_mode": "auto",
                    "used_sources": sources_summary,
                    "confidence": run.confidence,
                },
            )
            conv.status = "ai_handling"
            conv.consecutive_ai_replies = (conv.consecutive_ai_replies or 0) + 1
            conv.last_outbound_at = now
            conv.last_message_at = now
            await self.entitlement.increment_ai_reply_usage(self.ctx.business_id, 1)
            await self.audit.log(
                "ai.auto_reply_sent",
                actor_user_id=None,
                business_id=self.ctx.business_id,
                entity_type="ai_run",
                entity_id=str(run.id),
                metadata={"conversation_id": str(conv.id), "intent": run.detected_intent},
            )
        elif action == "ESCALATE":
            conv.status = "waiting_for_staff"
            conv.ai_status_note = f"Needs staff review: {', '.join(reasons[:3])}"
            await self.msg_repo.create(
                conversation_id=conv.id,
                social_account_id=conv.social_account_id,
                direction="outbound",
                sender_type="system",
                content_type="system",
                body=f"AI escalated to staff ({', '.join(reasons[:3])})",
                delivery_status="sent",
                platform_timestamp=now,
            )
            await self.audit.log(
                "ai.escalated",
                actor_user_id=None,
                business_id=self.ctx.business_id,
                entity_type="ai_run",
                entity_id=str(run.id),
                metadata={"reasons": reasons},
            )
        elif action == "BLOCK" and "monthly_ai_reply_quota_exceeded" in reasons:
            conv.status = "waiting_for_staff"
            conv.ai_status_note = "Monthly AI reply quota reached — staff handling required"

        await self.db.commit()
        await self.db.refresh(run)

        if outbound_msg is not None:
            await self.db.refresh(outbound_msg)
            await publish_sse_event(
                str(self.ctx.business_id),
                {
                    "id": str(outbound_msg.id),
                    "type": "message.created",
                    "business_id": str(self.ctx.business_id),
                    "conversation_id": str(conv.id),
                    "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                    "message": {
                        "id": str(outbound_msg.id),
                        "conversation_id": str(conv.id),
                        "direction": "outbound",
                        "sender_type": "ai",
                        "body": outbound_msg.body,
                        "delivery_status": outbound_msg.delivery_status,
                        "created_at": outbound_msg.created_at.isoformat(),
                    },
                },
            )
            _enqueue_outbound_task(self.ctx.business_id, outbound_msg.id)

        if action == "REQUIRE_APPROVAL":
            await publish_sse_event(
                str(self.ctx.business_id),
                {
                    "id": f"ai_approval_{run.id}",
                    "type": "ai.approval_pending",
                    "business_id": str(self.ctx.business_id),
                    "conversation_id": str(conv.id),
                    "ai_run_id": str(run.id),
                },
            )

        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"conv_ai_{conv.id}_{run.id}",
                "type": "conversation.updated",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "status": conv.status,
                "ai_unavailable_flag": conv.ai_unavailable_flag,
                "ai_status_note": conv.ai_status_note,
            },
        )
        return run

    async def suggest_reply(
        self,
        conversation_id: UUID,
        *,
        regenerate: bool = False,
        llm_client: LLMClient | None = None,
    ) -> dict[str, Any]:
        """Generate or fetch an AI suggestion card draft for a conversation inside the inbox."""
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))

        latest_inbound = (
            await self.db.execute(
                self.msg_repo.scoped_select()
                .where(
                    Message.conversation_id == conv.id,
                    Message.direction == "inbound",
                )
                .order_by(Message.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_inbound is None:
            raise ValidationError("No customer message in this conversation to suggest a reply for.")

        existing = await self.run_repo.get_by_message_id(latest_inbound.id)
        if existing and not regenerate and existing.draft_reply:
            decision = existing.policy_decision or {}
            return {
                "ai_run_id": existing.id,
                "draft_reply": existing.draft_reply,
                "detected_intent": existing.detected_intent or "other",
                "detected_language": existing.detected_language or "en",
                "confidence": float(existing.confidence or 0.0),
                "grounding_passed": bool(existing.grounding_passed),
                "grounding_errors": list(existing.grounding_errors or []),
                "needs_human": bool(decision.get("requires_human", False)),
                "retrieved_sources": list(existing.retrieved_sources or []),
                "policy_action": str(decision.get("action") or "SUGGEST_ONLY"),
                "policy_reasons": list(decision.get("reasons") or []),
                "has_relevant_knowledge": bool(existing.retrieved_sources),
            }

        history = await self._get_recent_history(conv.id)
        initial_state = await self._build_initial_state(
            customer_message=latest_inbound.body or "",
            recent_history=history,
            conv_ai_enabled=True,  # Staff manually asked for suggestion
            consecutive_ai_replies=conv.consecutive_ai_replies,
            messaging_window_open=True,
            check_budget=False,
        )
        retriever = KnowledgeRetriever(self.db, self.ctx)
        res = await run_ai_pipeline(
            initial_state,
            llm_client=llm_client,
            retriever_fn=lambda q: retriever.retrieve(q, top_k=5),
        )

        cls = res.get("classification") or {}
        decision = res.get("policy_decision") or {}
        sources_summary = [
            {
                "document_id": str(s.get("document_id")) if s.get("document_id") else None,
                "document_title": s.get("document_title"),
                "chunk_id": str(s.get("chunk_id")) if s.get("chunk_id") else None,
                "page": s.get("page"),
                "score": s.get("score"),
            }
            for s in (res.get("kb_sources") or [])
        ]
        conf = min(
            float(cls.get("confidence", 0.0)),
            float((res.get("generated_reply") or {}).get("confidence", 0.0)),
        )

        if existing is not None:
            existing.detected_language = res.get("detected_language")
            existing.detected_intent = cls.get("intent")
            existing.detected_urgency = cls.get("urgency")
            existing.purchase_intent_score = cls.get("purchase_intent_score")
            existing.sensitive_flags = cls.get("sensitive_flags")
            existing.confidence = conf
            existing.retrieved_sources = sources_summary
            existing.model = res.get("model_used")
            existing.prompt_version = res.get("prompt_version")
            existing.prompt_tokens = res.get("prompt_tokens")
            existing.completion_tokens = res.get("completion_tokens")
            existing.cost_estimate = res.get("cost_estimate")
            existing.draft_reply = res.get("draft_reply")
            existing.grounding_passed = res.get("grounding_passed")
            existing.grounding_errors = res.get("grounding_errors")
            existing.prompt_injection_detected = bool(
                res.get("prompt_injection_detected") or res.get("kb_injection_detected")
            )
            existing.policy_decision = decision
            existing.final_action = "suggested"
            existing.latency_ms = res.get("latency_ms")
            run = existing
        else:
            run = await self.run_repo.create(
                conversation_id=conv.id,
                message_id=latest_inbound.id,
                detected_language=res.get("detected_language"),
                detected_intent=cls.get("intent"),
                detected_urgency=cls.get("urgency"),
                purchase_intent_score=cls.get("purchase_intent_score"),
                sensitive_flags=cls.get("sensitive_flags"),
                confidence=conf,
                retrieved_sources=sources_summary,
                model=res.get("model_used"),
                prompt_version=res.get("prompt_version"),
                prompt_tokens=res.get("prompt_tokens"),
                completion_tokens=res.get("completion_tokens"),
                cost_estimate=res.get("cost_estimate"),
                draft_reply=res.get("draft_reply"),
                grounding_passed=res.get("grounding_passed"),
                grounding_errors=res.get("grounding_errors"),
                prompt_injection_detected=bool(
                    res.get("prompt_injection_detected") or res.get("kb_injection_detected")
                ),
                policy_decision=decision,
                final_action="suggested",
                approval_status="none",
                latency_ms=res.get("latency_ms"),
            )

        await self.db.commit()
        await self.db.refresh(run)
        return {
            "ai_run_id": run.id,
            "draft_reply": run.draft_reply or "",
            "detected_intent": run.detected_intent or "other",
            "detected_language": run.detected_language or "en",
            "confidence": float(run.confidence or 0.0),
            "grounding_passed": bool(run.grounding_passed),
            "grounding_errors": list(run.grounding_errors or []),
            "needs_human": bool(decision.get("requires_human", False)),
            "retrieved_sources": sources_summary,
            "policy_action": str(decision.get("action") or "SUGGEST_ONLY"),
            "policy_reasons": list(decision.get("reasons") or []),
            "has_relevant_knowledge": bool(res.get("has_relevant_knowledge")),
        }

    async def summarize_conversation(self, conversation_id: UUID) -> dict[str, Any]:
        """Generate and store an AI-labelled conversation summary."""
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))
        messages = list((
            await self.db.execute(
                self.msg_repo.scoped_select()
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.desc())
                .limit(20)
            )
        ).scalars().all())
        messages.reverse()
        transcript = "\n".join(
            f"{message.direction.upper()} {message.body or ''}"
            for message in messages
            if message.body
        )
        if not transcript:
            raise ValidationError("Conversation has no text messages to summarize")
        llm = LLMClient()
        prompt = (
            "Summarize this customer conversation for staff. Return concise sections:\n"
            "SUMMARY:\nCUSTOMER NEED:\nOPEN QUESTIONS:\nRECOMMENDED NEXT STEP:\n\n"
            f"{transcript}"
        )
        text = await llm.complete(prompt, max_tokens=500)
        conv.summary = text.strip()
        await self.db.commit()
        await self.db.refresh(conv)

        try:
            from app.services.analytics import increment_usage
            await increment_usage(self.db, self.ctx.business_id, "ai_runs", 1)
        except Exception:
            pass
        return {"conversation_id": conv.id, "summary": conv.summary, "generated_by": "ai"}

    async def test_playground(
        self,
        message: str,
        recent_history: list[dict[str, str]] | None = None,
        *,
        llm_client: LLMClient | None = None,
    ) -> dict[str, Any]:
        """Dry-run customer message against current KB, Policies, Products, and PolicyEngine."""
        initial_state = await self._build_initial_state(
            customer_message=message,
            recent_history=recent_history or [],
            conv_ai_enabled=True,
            consecutive_ai_replies=0,
            messaging_window_open=True,
            check_budget=True,
        )
        retriever = KnowledgeRetriever(self.db, self.ctx)
        res = await run_ai_pipeline(
            initial_state,
            llm_client=llm_client,
            retriever_fn=lambda q: retriever.retrieve(q, top_k=5),
        )
        cls = res.get("classification") or {}
        decision = res.get("policy_decision") or {}
        sources_summary = [
            {
                "document_id": str(s.get("document_id")) if s.get("document_id") else None,
                "document_title": s.get("document_title"),
                "chunk_id": str(s.get("chunk_id")) if s.get("chunk_id") else None,
                "page": s.get("page"),
                "score": s.get("score"),
            }
            for s in (res.get("kb_sources") or [])
        ]
        conf = min(
            float(cls.get("confidence", 0.0)),
            float((res.get("generated_reply") or {}).get("confidence", 0.0)),
        )
        run = await self.run_repo.create(
            conversation_id=None,
            message_id=None,
            detected_language=res.get("detected_language"),
            detected_intent=cls.get("intent"),
            detected_urgency=cls.get("urgency"),
            purchase_intent_score=cls.get("purchase_intent_score"),
            sensitive_flags=cls.get("sensitive_flags"),
            confidence=conf,
            retrieved_sources=sources_summary,
            model=res.get("model_used"),
            prompt_version=res.get("prompt_version"),
            prompt_tokens=res.get("prompt_tokens"),
            completion_tokens=res.get("completion_tokens"),
            cost_estimate=res.get("cost_estimate"),
            draft_reply=res.get("draft_reply"),
            grounding_passed=res.get("grounding_passed"),
            grounding_errors=res.get("grounding_errors"),
            prompt_injection_detected=bool(
                res.get("prompt_injection_detected") or res.get("kb_injection_detected")
            ),
            policy_decision=decision,
            final_action="playground_test",
            approval_status="none",
            latency_ms=res.get("latency_ms"),
        )
        await self.db.commit()
        await self.db.refresh(run)

        return {
            "ai_run_id": run.id,
            "draft_reply": run.draft_reply or "",
            "detected_language": run.detected_language or "en",
            "detected_intent": run.detected_intent or "other",
            "detected_urgency": run.detected_urgency or "normal",
            "confidence": float(run.confidence or 0.0),
            "grounding_passed": bool(run.grounding_passed),
            "grounding_errors": list(run.grounding_errors or []),
            "prompt_injection_detected": run.prompt_injection_detected,
            "has_relevant_knowledge": bool(res.get("has_relevant_knowledge")),
            "retrieved_sources": sources_summary,
            "matched_products": list(res.get("matched_products") or []),
            "policy_decision": decision,
            "latency_ms": int(run.latency_ms or 0),
            "cost_estimate": float(run.cost_estimate or 0.0),
            "cost_is_estimate": True,
        }

    async def list_pending_approvals(self, limit: int = 50) -> list[dict[str, Any]]:
        stmt = (
            self.run_repo.scoped_select()
            .where(AIRun.approval_status == "pending")
            .order_by(AIRun.created_at.desc())
            .limit(limit)
        )
        runs = list((await self.db.execute(stmt)).scalars().all())
        items: list[dict[str, Any]] = []
        for run in runs:
            conv = (
                await self.conv_repo.get_by_id(run.conversation_id)
                if run.conversation_id
                else None
            )
            customer_name = None
            platform = None
            if conv:
                if conv.customer_id:
                    cust = (
                        await self.db.execute(
                            select(Customer).where(
                                Customer.id == conv.customer_id,
                                Customer.business_id == self.ctx.business_id,
                            )
                        )
                    ).scalar_one_or_none()
                    if cust:
                        customer_name = cust.display_name
                        platform = cust.platform
                if not platform and conv.social_account_id:
                    acc = (
                        await self.db.execute(
                            select(SocialAccount).where(
                                SocialAccount.id == conv.social_account_id,
                                SocialAccount.business_id == self.ctx.business_id,
                            )
                        )
                    ).scalar_one_or_none()
                    if acc:
                        platform = acc.platform
            cust_msg = (
                await self.msg_repo.get_by_id(run.message_id) if run.message_id else None
            )
            decision = run.policy_decision or {}
            items.append(
                {
                    "ai_run_id": run.id,
                    "conversation_id": run.conversation_id,
                    "message_id": run.message_id,
                    "customer_name": customer_name,
                    "platform": platform,
                    "customer_message": cust_msg.body if cust_msg else None,
                    "detected_intent": run.detected_intent,
                    "detected_language": run.detected_language,
                    "confidence": run.confidence,
                    "draft_reply": run.draft_reply,
                    "grounding_passed": run.grounding_passed,
                    "grounding_errors": list(run.grounding_errors or []),
                    "retrieved_sources": list(run.retrieved_sources or []),
                    "policy_reasons": list(decision.get("reasons") or []),
                    "approval_status": run.approval_status,
                    "created_at": run.created_at,
                }
            )
        return items

    async def pending_approvals_count(self) -> int:
        from sqlalchemy import func

        stmt = select(func.count(AIRun.id)).where(
            AIRun.business_id == self.ctx.business_id,
            AIRun.approval_status == "pending",
        )
        return int((await self.db.execute(stmt)).scalar_one() or 0)

    async def approve_draft(
        self, ai_run_id: UUID, edited_reply: str | None = None
    ) -> dict[str, Any]:
        run = await self.run_repo.get_by_id(ai_run_id)
        if run is None:
            raise NotFoundError("AIRun", str(ai_run_id))
        if run.approval_status != "pending":
            raise ValidationError(f"AI draft is already '{run.approval_status}'")
        if not run.conversation_id:
            raise ValidationError("AI run has no associated conversation")

        conv = await self.conv_repo.get_visible_by_id(run.conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(run.conversation_id))

        if not await self.entitlement.check_ai_reply_allowance(self.ctx.business_id):
            raise ValidationError("Monthly AI reply quota exceeded")

        final_body = (edited_reply or run.draft_reply or "").strip()
        if not final_body:
            raise ValidationError("Reply body cannot be empty")

        now = datetime.now(timezone.utc)
        was_edited = bool(edited_reply and edited_reply.strip() != (run.draft_reply or "").strip())
        run.approval_status = "edited" if was_edited else "approved"
        run.final_action = "approved_sent"
        run.draft_reply = final_body
        run.reviewed_by = self.ctx.user_id
        run.reviewed_at = now

        outbound = await self.msg_repo.create(
            conversation_id=conv.id,
            social_account_id=conv.social_account_id,
            direction="outbound",
            sender_type="ai",
            sender_user_id=self.ctx.user_id,
            content_type="text",
            body=final_body,
            delivery_status="queued",
            platform_timestamp=now,
            metadata_={
                "ai_run_id": str(run.id),
                "ai_mode": "approved",
                "human_approved": True,
                "edited": was_edited,
            },
        )
        conv.last_outbound_at = now
        conv.last_message_at = now
        conv.consecutive_ai_replies = 0
        if conv.status in ("new", "open", "waiting_for_staff", "ai_handling"):
            conv.status = "waiting_for_customer"

        await self.entitlement.increment_ai_reply_usage(self.ctx.business_id, 1)
        await self.audit.log(
            "ai.approval_approved",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="ai_run",
            entity_id=str(run.id),
            metadata={"edited": was_edited, "conversation_id": str(conv.id)},
        )
        await self.db.commit()
        await self.db.refresh(run)
        await self.db.refresh(outbound)

        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": str(outbound.id),
                "type": "message.created",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "assigned_to": str(conv.assigned_to) if conv.assigned_to else None,
                "message": {
                    "id": str(outbound.id),
                    "conversation_id": str(conv.id),
                    "direction": "outbound",
                    "sender_type": "ai",
                    "body": outbound.body,
                    "delivery_status": outbound.delivery_status,
                    "created_at": outbound.created_at.isoformat(),
                },
            },
        )
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"ai_resolved_{run.id}",
                "type": "ai.approval_resolved",
                "business_id": str(self.ctx.business_id),
                "ai_run_id": str(run.id),
                "approval_status": run.approval_status,
            },
        )
        _enqueue_outbound_task(self.ctx.business_id, outbound.id)
        return {"ai_run_id": run.id, "approval_status": run.approval_status, "message_id": outbound.id}

    async def reject_draft(
        self, ai_run_id: UUID, reason: str | None = None
    ) -> dict[str, Any]:
        run = await self.run_repo.get_by_id(ai_run_id)
        if run is None:
            raise NotFoundError("AIRun", str(ai_run_id))
        if run.approval_status != "pending":
            raise ValidationError(f"AI draft is already '{run.approval_status}'")

        now = datetime.now(timezone.utc)
        run.approval_status = "rejected"
        run.final_action = "rejected"
        run.rejection_reason = reason
        run.reviewed_by = self.ctx.user_id
        run.reviewed_at = now

        if run.conversation_id:
            conv = await self.conv_repo.get_by_id(run.conversation_id)
            if conv and conv.status in ("new", "open", "ai_handling"):
                conv.status = "waiting_for_staff"

        await self.audit.log(
            "ai.approval_rejected",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="ai_run",
            entity_id=str(run.id),
            metadata={"reason": reason},
        )
        await self.db.commit()
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"ai_rejected_{run.id}",
                "type": "ai.approval_resolved",
                "business_id": str(self.ctx.business_id),
                "ai_run_id": str(run.id),
                "approval_status": "rejected",
            },
        )
        return {"ai_run_id": run.id, "approval_status": "rejected"}

    async def bulk_approve(self, ai_run_ids: list[UUID]) -> dict[str, list[UUID]]:
        approved: list[UUID] = []
        skipped: list[UUID] = []
        for rid in ai_run_ids:
            try:
                await self.approve_draft(rid)
                approved.append(rid)
            except Exception:
                skipped.append(rid)
        return {"approved_ids": approved, "skipped_ids": skipped}

    async def list_runs(self, limit: int = 50, conversation_id: UUID | None = None) -> list[AIRun]:
        stmt = self.run_repo.scoped_select().order_by(desc(AIRun.created_at)).limit(limit)
        if conversation_id:
            stmt = stmt.where(AIRun.conversation_id == conversation_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def list_rules(self) -> list[AutomationRule]:
        stmt = self.rule_repo.scoped_select().order_by(AutomationRule.priority.asc())
        return list((await self.db.execute(stmt)).scalars().all())

    async def create_rule(self, data: AutomationRuleCreate) -> AutomationRule:
        rule = await self.rule_repo.create(**data.model_dump())
        await self.audit.log(
            "ai.rule_created",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="automation_rule",
            entity_id=str(rule.id),
            metadata={"name": rule.name, "action": rule.action},
        )
        await self.db.commit()
        await self.db.refresh(rule)
        return rule

    async def update_rule(self, rule_id: UUID, data: AutomationRuleUpdate) -> AutomationRule:
        rule = await self.rule_repo.get_by_id(rule_id)
        if rule is None:
            raise NotFoundError("AutomationRule", str(rule_id))
        for k, v in data.model_dump(exclude_unset=True).items():
            setattr(rule, k, v)
        await self.db.commit()
        await self.db.refresh(rule)
        return rule

    async def delete_rule(self, rule_id: UUID) -> None:
        deleted = await self.rule_repo.delete_by_id(rule_id)
        if not deleted:
            raise NotFoundError("AutomationRule", str(rule_id))
        await self.db.commit()

    async def toggle_conversation_ai(
        self, conversation_id: UUID, ai_enabled: bool
    ) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))
        conv.ai_enabled = ai_enabled
        if ai_enabled:
            conv.consecutive_ai_replies = 0
            conv.ai_unavailable_flag = False
            conv.ai_status_note = None
        else:
            if conv.status == "ai_handling":
                conv.status = "open"
        await self.audit.log(
            "conversation.ai_toggled",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="conversation",
            entity_id=str(conv.id),
            metadata={"ai_enabled": ai_enabled},
        )
        await self.db.commit()
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"conv_toggle_{conv.id}_{int(datetime.now(timezone.utc).timestamp())}",
                "type": "conversation.updated",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "ai_enabled": conv.ai_enabled,
                "status": conv.status,
            },
        )
        return {"conversation_id": conv.id, "ai_enabled": conv.ai_enabled, "status": conv.status}

    async def takeover_conversation(self, conversation_id: UUID) -> dict[str, Any]:
        conv = await self.conv_repo.get_visible_by_id(conversation_id)
        if conv is None:
            raise NotFoundError("Conversation", str(conversation_id))
        now = datetime.now(timezone.utc)
        conv.ai_enabled = False
        conv.consecutive_ai_replies = 0
        conv.ai_unavailable_flag = False
        conv.ai_status_note = "Staff took over"
        if conv.status in ("ai_handling", "waiting_for_staff", "new"):
            conv.status = "open"

        # Cancel pending approvals for this conversation
        pending = (
            await self.db.execute(
                self.run_repo.scoped_select().where(
                    AIRun.conversation_id == conv.id,
                    AIRun.approval_status == "pending",
                )
            )
        ).scalars().all()
        for run in pending:
            run.approval_status = "rejected"
            run.final_action = "rejected"
            run.rejection_reason = "Staff took over conversation"
            run.reviewed_by = self.ctx.user_id
            run.reviewed_at = now

        await self.msg_repo.create(
            conversation_id=conv.id,
            social_account_id=conv.social_account_id,
            direction="outbound",
            sender_type="system",
            content_type="system",
            body="Staff member took over conversation from AI.",
            delivery_status="sent",
            platform_timestamp=now,
        )
        await self.audit.log(
            "conversation.ai_takeover",
            actor_user_id=self.ctx.user_id,
            business_id=self.ctx.business_id,
            entity_type="conversation",
            entity_id=str(conv.id),
        )
        await self.db.commit()
        await publish_sse_event(
            str(self.ctx.business_id),
            {
                "id": f"conv_takeover_{conv.id}_{int(now.timestamp())}",
                "type": "conversation.updated",
                "business_id": str(self.ctx.business_id),
                "conversation_id": str(conv.id),
                "ai_enabled": False,
                "status": conv.status,
            },
        )
        return {"conversation_id": conv.id, "ai_enabled": False, "status": conv.status}


def enqueue_ai_inbound_task(business_id: UUID, conversation_id: UUID, message_id: UUID) -> None:
    """Enqueue Celery inbound AI task cleanly, logging errors instead of breaking webhooks."""
    try:
        from app.workers.tasks import process_inbound_message_ai

        process_inbound_message_ai.delay(str(business_id), str(conversation_id), str(message_id))
    except Exception as exc:
        logger.warning(
            "ai_task_enqueue_failed",
            business_id=str(business_id),
            conversation_id=str(conversation_id),
            error=str(exc),
        )


async def handle_inbound_message_stored(payload: dict[str, Any]) -> None:
    """Domain event subscriber invoked when webhook ingestion commits a customer message."""
    b_id = payload.get("business_id")
    c_id = payload.get("conversation_id")
    m_id = payload.get("message_id")
    if not (b_id and c_id and m_id):
        return
    enqueue_ai_inbound_task(UUID(str(b_id)), UUID(str(c_id)), UUID(str(m_id)))


async def process_inbound_message_ai_async(
    db: AsyncSession,
    business_id: UUID,
    conversation_id: UUID,
    message_id: UUID,
) -> dict[str, Any]:
    """Worker entrypoint with explicit RLS tenant context."""
    await set_rls_context(db, business_id=business_id)
    ctx = TenantContext(
        user_id=UUID("00000000-0000-0000-0000-000000000000"),
        business_id=business_id,
        role="system",
        permissions=frozenset(),
        is_superadmin=False,
    )
    svc = AIEngineService(db, ctx)
    run = await svc.process_inbound_message(conversation_id, message_id)
    return {
        "ai_run_id": str(run.id) if run else None,
        "final_action": run.final_action if run else None,
        "approval_status": run.approval_status if run else None,
    }
