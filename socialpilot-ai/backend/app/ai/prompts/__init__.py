"""Versioned prompt templates and output schemas for SocialPilot AI."""

from app.ai.prompts.versions import (
    CLASSIFY_PROMPT_VERSION,
    INTENT_CHOICES,
    REPLY_PROMPT_VERSION,
    ClassificationOutput,
    FactUsed,
    GeneratedReplyOutput,
    SensitiveFlags,
    build_classification_messages,
    build_context_pack,
    build_reply_messages,
)

__all__ = [
    "CLASSIFY_PROMPT_VERSION",
    "INTENT_CHOICES",
    "REPLY_PROMPT_VERSION",
    "ClassificationOutput",
    "FactUsed",
    "GeneratedReplyOutput",
    "SensitiveFlags",
    "build_classification_messages",
    "build_context_pack",
    "build_reply_messages",
]
