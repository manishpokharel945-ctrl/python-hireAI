"""LangGraph AI customer-reply pipeline with strict grounding & deterministic policy."""

import time
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from typing import Any, TypedDict
from zoneinfo import ZoneInfo

from langgraph.graph import END, StateGraph

from app.ai.llm.client import LLMClient
from app.ai.policy import PolicyDecision, PolicyEngine, PolicyInput
from app.ai.prompts.versions import (
    CLASSIFY_PROMPT_VERSION,
    REPLY_PROMPT_VERSION,
    ClassificationOutput,
    GeneratedReplyOutput,
    build_classification_messages,
    build_context_pack,
    build_reply_messages,
)
from app.ai.safety import (
    detect_language,
    detect_prompt_injection,
    sanitize_custom_instructions,
    validate_grounding,
)
from app.core.config import get_settings

DAY_KEYS_SHORT = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_KEYS_LONG = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def is_within_business_hours(
    timezone_str: str | None,
    business_hours: dict[str, Any] | None,
    holiday_exceptions: list[Any] | dict[str, Any] | None = None,
    now_utc: datetime | None = None,
) -> bool:
    """Evaluate whether current UTC instant falls within business hours & not a holiday."""
    if not business_hours:
        return True

    now = now_utc or datetime.now(timezone.utc)
    try:
        tz = ZoneInfo(timezone_str or "Asia/Kathmandu")
    except Exception:
        tz = timezone.utc

    local_now = now.astimezone(tz)
    date_str = local_now.strftime("%Y-%m-%d")

    # Check holiday exceptions
    exceptions_list: list[Any] = []
    if isinstance(holiday_exceptions, list):
        exceptions_list = holiday_exceptions
    elif isinstance(holiday_exceptions, dict):
        exceptions_list = list(holiday_exceptions.get("holidays") or holiday_exceptions.values())

    for item in exceptions_list:
        if isinstance(item, str) and item.strip() == date_str:
            return False
        if isinstance(item, dict) and str(item.get("date", "")).strip() == date_str:
            if item.get("closed", True):
                return False

    idx = local_now.weekday()
    day_cfg = (
        business_hours.get(DAY_KEYS_SHORT[idx])
        or business_hours.get(DAY_KEYS_LONG[idx])
        or business_hours.get(DAY_KEYS_SHORT[idx].capitalize())
        or business_hours.get(DAY_KEYS_LONG[idx].capitalize())
    )
    if not isinstance(day_cfg, dict):
        return True
    if day_cfg.get("closed") is True or day_cfg.get("is_open") is False:
        return False

    open_str = str(day_cfg.get("open") or day_cfg.get("start") or "00:00")
    close_str = str(day_cfg.get("close") or day_cfg.get("end") or "23:59")
    try:
        oh, om = [int(p) for p in open_str.split(":")[:2]]
        ch, cm = [int(p) for p in close_str.split(":")[:2]]
    except (ValueError, IndexError):
        return True

    current_mins = local_now.hour * 60 + local_now.minute
    return (oh * 60 + om) <= current_mins <= (ch * 60 + cm)


def format_business_hours_summary(business_hours: dict[str, Any] | None) -> str:
    """Format JSONB business hours into a concise human-readable line for grounding."""
    if not business_hours:
        return ""
    parts: list[str] = []
    for short, long_name in zip(DAY_KEYS_SHORT, DAY_KEYS_LONG, strict=True):
        cfg = (
            business_hours.get(short)
            or business_hours.get(long_name)
            or business_hours.get(short.capitalize())
        )
        if not isinstance(cfg, dict):
            continue
        if cfg.get("closed") is True or cfg.get("is_open") is False:
            parts.append(f"{short.upper()}: Closed")
        else:
            o = cfg.get("open") or cfg.get("start") or "09:00"
            c = cfg.get("close") or cfg.get("end") or "18:00"
            parts.append(f"{short.upper()}: {o}-{c}")
    return ", ".join(parts)


class AIPipelineState(TypedDict, total=False):
    # Inputs
    customer_message: str
    recent_history: list[dict[str, str]]
    business_profile: dict[str, Any]
    policy: dict[str, Any] | None
    ai_settings: dict[str, Any]
    automation_rules: list[dict[str, Any]]
    conv_ai_enabled: bool
    consecutive_ai_replies: int
    messaging_window_open: bool
    within_business_hours: bool
    budget_ok: bool
    budget_reason: str | None

    # Intermediate & outputs
    detected_language: str
    prompt_injection_detected: bool
    injection_reasons: list[str]
    kb_injection_detected: bool
    classification: dict[str, Any]
    kb_sources: list[dict[str, Any]]
    matched_products: list[dict[str, Any]]
    has_relevant_knowledge: bool
    context_pack: str
    generated_reply: dict[str, Any]
    draft_reply: str
    grounding_passed: bool
    grounding_errors: list[str]
    policy_decision: dict[str, Any]
    final_action: str
    requires_human: bool
    model_used: str
    prompt_version: str
    prompt_tokens: int
    completion_tokens: int
    cost_estimate: float
    latency_ms: int


RetrieveFn = Callable[[str], Awaitable[dict[str, Any]]]


def build_ai_graph(
    *,
    llm_client: LLMClient,
    retriever_fn: RetrieveFn,
):
    """Compile the deterministic-policy LangGraph StateGraph for AI reply generation."""
    policy_engine = PolicyEngine()

    async def node_language_and_injection(state: AIPipelineState) -> dict[str, Any]:
        msg = state.get("customer_message") or ""
        lang = detect_language(msg)
        inj_detected, reasons = detect_prompt_injection(msg)
        return {
            "detected_language": lang,
            "prompt_injection_detected": inj_detected,
            "injection_reasons": reasons,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost_estimate": 0.0,
        }

    async def node_classify_intent(state: AIPipelineState) -> dict[str, Any]:
        messages = build_classification_messages(
            customer_message=state.get("customer_message") or "",
            recent_history=state.get("recent_history") or [],
        )
        res = await llm_client.generate_structured(
            messages=messages,
            schema=ClassificationOutput,
            model_tier="fast",
            temperature=0.1,
            max_tokens=300,
        )
        cls_dict = res.data.model_dump()
        return {
            "classification": cls_dict,
            "prompt_tokens": (state.get("prompt_tokens") or 0) + res.usage.prompt_tokens,
            "completion_tokens": (state.get("completion_tokens") or 0) + res.usage.completion_tokens,
            "cost_estimate": round((state.get("cost_estimate") or 0.0) + res.usage.cost_usd, 6),
        }

    async def node_retrieve_context(state: AIPipelineState) -> dict[str, Any]:
        msg = state.get("customer_message") or ""
        retrieval = await retriever_fn(msg)
        raw_sources = retrieval.get("sources") or []
        matched_products = retrieval.get("matched_products") or []
        has_kb = bool(retrieval.get("has_relevant_knowledge"))

        safe_sources: list[dict[str, Any]] = []
        kb_injection = False
        inj_reasons = list(state.get("injection_reasons") or [])
        for src in raw_sources:
            detected, reasons = detect_prompt_injection(src.get("content") or "")
            if detected:
                kb_injection = True
                inj_reasons.extend(f"kb:{r}" for r in reasons)
            else:
                safe_sources.append(src)

        if not safe_sources:
            has_kb = False

        ai_cfg = state.get("ai_settings") or {}
        custom_instr = sanitize_custom_instructions(ai_cfg.get("custom_instructions"))
        context_pack = build_context_pack(
            business_profile=state.get("business_profile") or {},
            policy=state.get("policy"),
            products=matched_products,
            kb_sources=safe_sources,
            has_relevant_knowledge=has_kb,
            custom_instructions=custom_instr or None,
        )
        return {
            "kb_sources": safe_sources,
            "matched_products": matched_products,
            "has_relevant_knowledge": has_kb,
            "kb_injection_detected": kb_injection,
            "injection_reasons": inj_reasons,
            "context_pack": context_pack,
        }

    async def node_generate_reply(state: AIPipelineState) -> dict[str, Any]:
        ai_cfg = state.get("ai_settings") or {}
        lang = state.get("detected_language") or "en"
        handoff = ai_cfg.get("handoff_message_template") or (
            "माफ गर्नुहोस्, यसबारे हाम्रो टिमले तुरुन्तै सहयोग गर्नेछ।"
            if lang == "ne"
            else "Thank you for reaching out. A team member will review this and get back to you shortly."
        )

        # Short-circuit safely if budget exhausted or prompt injection detected
        if (
            not state.get("budget_ok", True)
            or state.get("prompt_injection_detected")
            or state.get("kb_injection_detected")
        ):
            fallback = GeneratedReplyOutput(
                reply_text=handoff,
                language=lang if lang in ("en", "ne", "romanized_ne", "mixed") else "en",
                confidence=0.0,
                needs_human=True,
                missing_information=["human review required"],
            )
            return {
                "generated_reply": fallback.model_dump(),
                "draft_reply": fallback.reply_text,
                "model_used": "policy_handoff",
                "prompt_version": f"{CLASSIFY_PROMPT_VERSION}+{REPLY_PROMPT_VERSION}",
            }

        lang_prefs = ai_cfg.get("language_preferences") or {}
        reply_lang_pref = str(lang_prefs.get("reply_mode") or "match_customer")
        messages = build_reply_messages(
            customer_message=state.get("customer_message") or "",
            recent_history=state.get("recent_history") or [],
            context_pack=state.get("context_pack") or "",
            brand_voice=ai_cfg.get("brand_voice") or "Helpful, warm, concise",
            brand_voice_examples=ai_cfg.get("brand_voice_examples") or [],
            detected_language=lang,
            language_preference=reply_lang_pref,
            classification=state.get("classification") or {},
            out_of_hours=not state.get("within_business_hours", True),
            out_of_hours_template=ai_cfg.get("out_of_hours_template"),
        )
        res = await llm_client.generate_structured(
            messages=messages,
            schema=GeneratedReplyOutput,
            model_tier="strong",
            temperature=0.25,
            max_tokens=700,
        )
        gen_dict = res.data.model_dump()
        return {
            "generated_reply": gen_dict,
            "draft_reply": res.data.reply_text,
            "model_used": res.usage.model,
            "prompt_version": f"{CLASSIFY_PROMPT_VERSION}+{REPLY_PROMPT_VERSION}",
            "prompt_tokens": (state.get("prompt_tokens") or 0) + res.usage.prompt_tokens,
            "completion_tokens": (state.get("completion_tokens") or 0) + res.usage.completion_tokens,
            "cost_estimate": round((state.get("cost_estimate") or 0.0) + res.usage.cost_usd, 6),
        }

    async def node_validate_grounding(state: AIPipelineState) -> dict[str, Any]:
        biz = state.get("business_profile") or {}
        pol = state.get("policy") or {}
        contact_info = pol.get("contact_info") or {}
        allowed_urls = {u for u in [biz.get("website"), contact_info.get("website")] if u}
        allowed_emails = {e for e in [biz.get("email"), contact_info.get("email")] if e}
        allowed_phones = {p for p in [biz.get("phone"), contact_info.get("phone")] if p}

        passed, errors = validate_grounding(
            state.get("draft_reply") or "",
            context_blob=state.get("context_pack") or "",
            allowed_urls=allowed_urls,
            allowed_emails=allowed_emails,
            allowed_phones=allowed_phones,
        )
        return {
            "grounding_passed": passed,
            "grounding_errors": errors,
        }

    async def node_policy_decision(state: AIPipelineState) -> dict[str, Any]:
        ai_cfg = state.get("ai_settings") or {}
        cls = state.get("classification") or {}
        gen = state.get("generated_reply") or {}
        pol = state.get("policy") or {}

        esc_rules = ai_cfg.get("escalation_rules") or {}
        esc_keywords = esc_rules.get("keywords") if isinstance(esc_rules, dict) else []

        has_structured = bool(state.get("matched_products")) or bool(
            pol.get("delivery_policy")
            or pol.get("return_policy")
            or pol.get("payment_methods")
            or pol.get("contact_info")
            or pol.get("delivery_charges")
        ) or (
            cls.get("intent") == "business_hours"
            and bool((state.get("business_profile") or {}).get("business_hours_summary"))
        ) or (
            cls.get("intent") == "location"
            and bool((state.get("business_profile") or {}).get("address"))
        )

        decision: PolicyDecision = policy_engine.evaluate(
            PolicyInput(
                automation_mode=str(ai_cfg.get("automation_mode") or "assisted"),
                auto_reply_enabled=bool(ai_cfg.get("auto_reply_enabled", False)),
                paused_at=ai_cfg.get("paused_at"),
                conv_ai_enabled=bool(state.get("conv_ai_enabled", True)),
                consecutive_ai_replies=int(state.get("consecutive_ai_replies", 0)),
                max_consecutive_auto_replies=int(ai_cfg.get("max_consecutive_auto_replies", 3)),
                intent=str(cls.get("intent") or "other"),
                classify_confidence=float(cls.get("confidence", 0.5)),
                reply_confidence=float(gen.get("confidence", 0.5)),
                confidence_threshold=float(ai_cfg.get("confidence_threshold", 0.75)),
                needs_human=bool(gen.get("needs_human", False)),
                sensitive_flags=dict(cls.get("sensitive_flags") or {}),
                prompt_injection_detected=bool(state.get("prompt_injection_detected", False)),
                kb_injection_detected=bool(state.get("kb_injection_detected", False)),
                grounding_passed=bool(state.get("grounding_passed", False)),
                grounding_errors=list(state.get("grounding_errors") or []),
                has_relevant_knowledge=bool(state.get("has_relevant_knowledge", False)),
                has_structured_policy_or_product=has_structured,
                within_business_hours=bool(state.get("within_business_hours", True)),
                permitted_intents=list(ai_cfg.get("permitted_intents") or []),
                restricted_intents=list(ai_cfg.get("restricted_intents") or []),
                escalation_keywords=list(esc_keywords or []),
                message_text=state.get("customer_message") or "",
                messaging_window_open=bool(state.get("messaging_window_open", True)),
                budget_ok=bool(state.get("budget_ok", True)),
                budget_reason=state.get("budget_reason"),
                automation_rules=list(state.get("automation_rules") or []),
            )
        )
        return {
            "policy_decision": {
                "action": decision.action,
                "reasons": decision.reasons,
                "requires_human": decision.requires_human,
                "rule_matched": decision.rule_matched,
                "apply_tags": decision.apply_tags,
            },
            "final_action": decision.action,
            "requires_human": decision.requires_human,
        }

    graph = StateGraph(AIPipelineState)
    graph.add_node("language_and_injection", node_language_and_injection)
    graph.add_node("classify_intent", node_classify_intent)
    graph.add_node("retrieve_context", node_retrieve_context)
    graph.add_node("generate_reply", node_generate_reply)
    graph.add_node("validate_grounding", node_validate_grounding)
    graph.add_node("policy_decision", node_policy_decision)

    graph.set_entry_point("language_and_injection")
    graph.add_edge("language_and_injection", "classify_intent")
    graph.add_edge("classify_intent", "retrieve_context")
    graph.add_edge("retrieve_context", "generate_reply")
    graph.add_edge("generate_reply", "validate_grounding")
    graph.add_edge("validate_grounding", "policy_decision")
    graph.add_edge("policy_decision", END)

    return graph.compile()


async def run_ai_pipeline(
    initial_state: AIPipelineState,
    *,
    llm_client: LLMClient | None = None,
    retriever_fn: RetrieveFn,
) -> AIPipelineState:
    """Execute the full compiled LangGraph AI pipeline and attach wall-clock latency_ms."""
    started = time.perf_counter()
    client = llm_client or LLMClient(provider_override=get_settings().llm_provider)
    compiled = build_ai_graph(llm_client=client, retriever_fn=retriever_fn)
    result = await compiled.ainvoke(initial_state)
    result["latency_ms"] = int((time.perf_counter() - started) * 1000)
    return result
