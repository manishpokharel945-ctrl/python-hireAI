"""Pydantic schemas for AI Settings, Approval Queue, Rules, Runs, and Test Playground."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class BrandVoiceExample(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    answer: str = Field(..., min_length=1, max_length=1500)


class AISettingResponse(BaseModel):
    id: UUID
    business_id: UUID
    automation_mode: str
    brand_voice: str | None = None
    brand_voice_examples: list[dict[str, Any]] | None = None
    language_preferences: dict[str, Any] | None = None
    confidence_threshold: float
    max_auto_messages_per_conversation: int
    max_consecutive_auto_replies: int
    auto_reply_enabled: bool
    paused_at: datetime | None = None
    paused_by: UUID | None = None
    business_hours_only: bool
    out_of_hours_template: str | None = None
    handoff_message_template: str | None = None
    permitted_intents: list[str] | None = None
    restricted_intents: list[str] | None = None
    escalation_rules: dict[str, Any] | None = None
    custom_instructions: str | None = None
    ai_usage: dict[str, Any] | None = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class AISettingUpdate(BaseModel):
    automation_mode: Literal["manual", "assisted", "automatic"] | None = None
    confirm_automatic: bool = False
    brand_voice: str | None = Field(None, max_length=500)
    brand_voice_examples: list[BrandVoiceExample] | None = None
    language_preferences: dict[str, Any] | None = None
    confidence_threshold: float | None = Field(None, ge=0.1, le=1.0)
    max_auto_messages_per_conversation: int | None = Field(None, ge=1, le=25)
    max_consecutive_auto_replies: int | None = Field(None, ge=1, le=10)
    auto_reply_enabled: bool | None = None
    business_hours_only: bool | None = None
    out_of_hours_template: str | None = Field(None, max_length=1000)
    handoff_message_template: str | None = Field(None, max_length=1000)
    permitted_intents: list[str] | None = None
    restricted_intents: list[str] | None = None
    escalation_rules: dict[str, Any] | None = None
    custom_instructions: str | None = Field(None, max_length=1000)


class PauseAIRequest(BaseModel):
    reason: str | None = Field(None, max_length=300)


class AIRunResponse(BaseModel):
    id: UUID
    business_id: UUID
    conversation_id: UUID | None = None
    message_id: UUID | None = None
    detected_language: str | None = None
    detected_intent: str | None = None
    detected_urgency: str | None = None
    purchase_intent_score: float | None = None
    sensitive_flags: dict[str, Any] | None = None
    confidence: float | None = None
    retrieved_sources: list[dict[str, Any]] | dict[str, Any] | None = None
    model: str | None = None
    prompt_version: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_estimate: float | None = None
    cost_is_estimate: bool = True
    draft_reply: str | None = None
    grounding_passed: bool | None = None
    grounding_errors: list[str] | dict[str, Any] | None = None
    prompt_injection_detected: bool
    policy_decision: dict[str, Any] | None = None
    final_action: str | None = None
    approval_status: str
    reviewed_by: UUID | None = None
    reviewed_at: datetime | None = None
    rejection_reason: str | None = None
    latency_ms: int | None = None
    error: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class PendingApprovalItem(BaseModel):
    ai_run_id: UUID
    conversation_id: UUID | None = None
    message_id: UUID | None = None
    customer_name: str | None = None
    platform: str | None = None
    customer_message: str | None = None
    detected_intent: str | None = None
    detected_language: str | None = None
    confidence: float | None = None
    draft_reply: str | None = None
    grounding_passed: bool | None = None
    grounding_errors: list[str] = Field(default_factory=list)
    retrieved_sources: list[dict[str, Any]] = Field(default_factory=list)
    policy_reasons: list[str] = Field(default_factory=list)
    approval_status: str
    created_at: datetime


class ApproveDraftRequest(BaseModel):
    edited_reply: str | None = Field(None, min_length=1, max_length=2000)


class RejectDraftRequest(BaseModel):
    reason: str | None = Field(None, max_length=500)


class BulkApproveRequest(BaseModel):
    ai_run_ids: list[UUID] = Field(..., min_length=1, max_length=50)


class BulkApproveResponse(BaseModel):
    approved_ids: list[UUID]
    skipped_ids: list[UUID]


class AutomationRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    rule_type: str | None = Field("custom", max_length=50)
    intent: str | None = Field(None, max_length=100)
    action: Literal["auto_reply", "require_approval", "escalate", "tag"] = "require_approval"
    conditions: dict[str, Any] = Field(default_factory=dict)
    priority: int = Field(default=100, ge=0, le=10000)
    is_active: bool = True


class AutomationRuleUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    rule_type: str | None = Field(None, max_length=50)
    intent: str | None = Field(None, max_length=100)
    action: Literal["auto_reply", "require_approval", "escalate", "tag"] | None = None
    conditions: dict[str, Any] | None = None
    priority: int | None = Field(None, ge=0, le=10000)
    is_active: bool | None = None


class AutomationRuleResponse(BaseModel):
    id: UUID
    business_id: UUID
    name: str
    rule_type: str | None = None
    intent: str | None = None
    action: str
    conditions: dict[str, Any] | None = None
    priority: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AISuggestRequest(BaseModel):
    regenerate: bool = False


class AISuggestResponse(BaseModel):
    ai_run_id: UUID
    draft_reply: str
    detected_intent: str
    detected_language: str
    confidence: float
    grounding_passed: bool
    grounding_errors: list[str] = Field(default_factory=list)
    needs_human: bool = False
    retrieved_sources: list[dict[str, Any]] = Field(default_factory=list)
    policy_action: str
    policy_reasons: list[str] = Field(default_factory=list)
    has_relevant_knowledge: bool


class AITestPlaygroundRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    recent_history: list[dict[str, str]] = Field(default_factory=list)


class AITestPlaygroundResponse(BaseModel):
    ai_run_id: UUID
    draft_reply: str
    detected_language: str
    detected_intent: str
    detected_urgency: str
    confidence: float
    grounding_passed: bool
    grounding_errors: list[str] = Field(default_factory=list)
    prompt_injection_detected: bool
    has_relevant_knowledge: bool
    retrieved_sources: list[dict[str, Any]] = Field(default_factory=list)
    matched_products: list[dict[str, Any]] = Field(default_factory=list)
    policy_decision: dict[str, Any]
    latency_ms: int
    cost_estimate: float
    cost_is_estimate: bool = True


class ConversationAIToggleRequest(BaseModel):
    ai_enabled: bool
