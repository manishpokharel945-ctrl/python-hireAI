"""Deterministic AI Automation Policy Engine — code, never LLM, owns all decisions."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from app.ai.prompts.versions import FACTUAL_INTENTS

PolicyAction = Literal[
    "AUTO_SEND",
    "REQUIRE_APPROVAL",
    "SUGGEST_ONLY",
    "ESCALATE",
    "BLOCK",
]

ALWAYS_HUMAN_INTENTS: frozenset[str] = frozenset(
    {
        "refund_request",
        "complaint",
        "legal",
        "human_request",
        "personal_data_request",
        "discount_request",
        "order_status",
    }
)


@dataclass(slots=True)
class PolicyInput:
    automation_mode: str  # manual | assisted | automatic
    auto_reply_enabled: bool
    paused_at: datetime | None
    conv_ai_enabled: bool
    consecutive_ai_replies: int
    max_consecutive_auto_replies: int
    intent: str
    classify_confidence: float
    reply_confidence: float
    confidence_threshold: float
    needs_human: bool
    sensitive_flags: dict[str, bool]
    prompt_injection_detected: bool
    kb_injection_detected: bool
    grounding_passed: bool
    grounding_errors: list[str]
    has_relevant_knowledge: bool
    has_structured_policy_or_product: bool
    within_business_hours: bool
    permitted_intents: list[str]
    restricted_intents: list[str]
    escalation_keywords: list[str]
    message_text: str
    messaging_window_open: bool
    budget_ok: bool
    budget_reason: str | None = None
    automation_rules: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class PolicyDecision:
    action: PolicyAction
    reasons: list[str]
    requires_human: bool
    rule_matched: str | None = None
    apply_tags: list[str] = field(default_factory=list)


class PolicyEngine:
    """Pure deterministic policy evaluator deciding exact action per inbound message."""

    def evaluate(self, inp: PolicyInput) -> PolicyDecision:
        reasons: list[str] = []
        apply_tags: list[str] = []
        matched_rule: str | None = None

        lower_msg = (inp.message_text or "").lower()

        # 1. Quota/budget check blocks automatic reply; manual suggest may still record reason
        if not inp.budget_ok:
            reasons.append(inp.budget_reason or "ai_usage_limit_reached")
            return PolicyDecision(
                action="BLOCK",
                reasons=reasons,
                requires_human=True,
            )

        # 2. Conversation-level AI disabled (staff took over)
        if not inp.conv_ai_enabled:
            reasons.append("conversation_ai_disabled")
            return PolicyDecision(
                action="BLOCK",
                reasons=reasons,
                requires_human=False,
            )

        # 3. Prompt injection in customer message or retrieved KB chunk -> immediate human escalation
        if inp.prompt_injection_detected or inp.kb_injection_detected:
            if inp.prompt_injection_detected:
                reasons.append("customer_prompt_injection_detected")
            if inp.kb_injection_detected:
                reasons.append("kb_prompt_injection_detected")
            return PolicyDecision(
                action="ESCALATE",
                reasons=reasons,
                requires_human=True,
            )

        # 4. Configured escalation keywords
        for kw in inp.escalation_keywords or []:
            k = (kw or "").strip().lower()
            if k and k in lower_msg:
                reasons.append(f"escalation_keyword:{k}")
                return PolicyDecision(
                    action="ESCALATE",
                    reasons=reasons,
                    requires_human=True,
                )

        # 5. Sensitive categories always require human review/handling
        flagged = [k for k, v in (inp.sensitive_flags or {}).items() if v]
        if flagged:
            reasons.extend(f"sensitive_flag:{f}" for f in flagged)
        if inp.intent in ALWAYS_HUMAN_INTENTS:
            reasons.append(f"always_human_intent:{inp.intent}")
        if flagged or inp.intent in ALWAYS_HUMAN_INTENTS:
            return PolicyDecision(
                action="ESCALATE",
                reasons=reasons,
                requires_human=True,
            )

        # 6. Evaluate explicit business AutomationRules in priority order
        rule_action_override: str | None = None
        for rule in sorted(
            inp.automation_rules,
            key=lambda r: int(r.get("priority", 100)),
        ):
            if not rule.get("is_active", True):
                continue
            cond = dict(rule.get("conditions") or {})
            if rule.get("intent") and not cond.get("intents"):
                cond["intents"] = [rule["intent"]]
            act = rule.get("actions") or {}
            action_type = rule.get("action") or act.get("action")
            tag_val = cond.get("tag") or act.get("tag")
            if self._rule_matches(cond, inp, lower_msg):
                matched_rule = str(rule.get("name") or rule.get("id") or "rule")
                if tag_val:
                    apply_tags.append(str(tag_val))
                if action_type == "escalate":
                    reasons.append(f"automation_rule_escalate:{matched_rule}")
                    return PolicyDecision(
                        action="ESCALATE",
                        reasons=reasons,
                        requires_human=True,
                        rule_matched=matched_rule,
                        apply_tags=apply_tags,
                    )
                if action_type in ("require_approval", "auto_reply"):
                    rule_action_override = action_type
                    break

        # 7. Grounding failure never sends automatically
        if not inp.grounding_passed:
            reasons.append("grounding_validation_failed")
            return PolicyDecision(
                action="ESCALATE" if inp.automation_mode == "automatic" else "REQUIRE_APPROVAL",
                reasons=reasons,
                requires_human=True,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        # 8. Missing relevant knowledge for factual inquiry
        requires_kb = inp.intent in FACTUAL_INTENTS
        if requires_kb and not inp.has_relevant_knowledge and not inp.has_structured_policy_or_product:
            reasons.append("insufficient_verified_knowledge")
            return PolicyDecision(
                action="ESCALATE",
                reasons=reasons,
                requires_human=True,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        # 9. Model itself flagged uncertainty / needs human
        if inp.needs_human:
            reasons.append("model_requested_human_review")
            return PolicyDecision(
                action="ESCALATE" if inp.automation_mode == "automatic" else "REQUIRE_APPROVAL",
                reasons=reasons,
                requires_human=True,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        # 10. Mode-based dispatch (Manual -> Assisted -> Automatic)
        if inp.automation_mode == "manual":
            reasons.append("mode_manual_suggest_only")
            return PolicyDecision(
                action="SUGGEST_ONLY",
                reasons=reasons,
                requires_human=False,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        # Explicit rule override requiring approval even in automatic mode
        if rule_action_override == "require_approval":
            reasons.append(f"automation_rule_require_approval:{matched_rule}")
            return PolicyDecision(
                action="REQUIRE_APPROVAL",
                reasons=reasons,
                requires_human=True,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        if inp.automation_mode == "assisted":
            reasons.append("mode_assisted_approval_required")
            return PolicyDecision(
                action="REQUIRE_APPROVAL",
                reasons=reasons,
                requires_human=True,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        # 11. Automatic mode: ALL 11 safety checks must pass
        if inp.paused_at is not None:
            reasons.append("ai_globally_paused")
        if not inp.auto_reply_enabled:
            reasons.append("auto_reply_disabled")
        if not inp.messaging_window_open:
            reasons.append("messaging_window_closed")
        if inp.consecutive_ai_replies >= inp.max_consecutive_auto_replies:
            reasons.append("max_consecutive_auto_replies_reached")
        if inp.intent in (inp.restricted_intents or []):
            reasons.append(f"restricted_intent:{inp.intent}")
        if inp.permitted_intents and inp.intent not in inp.permitted_intents:
            reasons.append(f"intent_not_permitted:{inp.intent}")
        effective_conf = min(inp.classify_confidence, inp.reply_confidence)
        if effective_conf < inp.confidence_threshold:
            reasons.append(
                f"confidence_below_threshold:{effective_conf:.2f}<{inp.confidence_threshold:.2f}"
            )

        if reasons:
            # Cannot safely auto-send -> escalate if max replies reached or window closed, else queue approval
            escalate_reasons = {
                "max_consecutive_auto_replies_reached",
                "messaging_window_closed",
            }
            if any(r in escalate_reasons or r.startswith("restricted_intent:") for r in reasons):
                return PolicyDecision(
                    action="ESCALATE",
                    reasons=reasons,
                    requires_human=True,
                    rule_matched=matched_rule,
                    apply_tags=apply_tags,
                )
            return PolicyDecision(
                action="REQUIRE_APPROVAL",
                reasons=reasons,
                requires_human=True,
                rule_matched=matched_rule,
                apply_tags=apply_tags,
            )

        reasons.append("all_automatic_safety_checks_passed")
        return PolicyDecision(
            action="AUTO_SEND",
            reasons=reasons,
            requires_human=False,
            rule_matched=matched_rule,
            apply_tags=apply_tags,
        )

    @staticmethod
    def _rule_matches(cond: dict[str, Any], inp: PolicyInput, lower_msg: str) -> bool:
        if not cond:
            return False
        intents = cond.get("intents")
        if intents and inp.intent not in intents:
            return False
        keywords = cond.get("keywords")
        if keywords and not any((k or "").lower() in lower_msg for k in keywords):
            return False
        min_conf = cond.get("min_confidence")
        if min_conf is not None and inp.classify_confidence < float(min_conf):
            return False
        out_of_hours_only = cond.get("out_of_hours_only")
        if out_of_hours_only is True and inp.within_business_hours:
            return False
        return True
