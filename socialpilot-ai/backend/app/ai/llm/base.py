"""Provider-agnostic LLM interfaces, pricing, token counting, and circuit breaker."""

import json
import math
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Literal, TypeVar

from pydantic import BaseModel

from app.core.config import get_settings

ModelTier = Literal["fast", "strong"]
SchemaT = TypeVar("SchemaT", bound=BaseModel)


@dataclass
class LLMUsage:
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    cost_estimate_usd: float
    latency_ms: int

    @property
    def cost_usd(self) -> float:
        return self.cost_estimate_usd


@dataclass
class LLMTextResult:
    text: str
    usage: LLMUsage


@dataclass
class LLMStructuredResult:
    data: Any
    usage: LLMUsage
    raw_json: str = ""


def count_tokens(text: str) -> int:
    """
    Estimate token count with Devanagari awareness.
    Latin text averages ~4 chars/token; Devanagari averages ~1.8 chars/token.
    """
    if not text:
        return 0
    devanagari_chars = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    other_chars = len(text) - devanagari_chars
    est = math.ceil(other_chars / 4.0) + math.ceil(devanagari_chars / 1.8)
    return max(1, est)


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Calculate estimated USD cost from configurable LLM_PRICING_JSON."""
    settings = get_settings()
    try:
        pricing_map = json.loads(settings.llm_pricing_json)
    except Exception:
        pricing_map = {}

    entry = pricing_map.get(model) or {}
    in_rate = float(entry.get("input_per_1m", 0.0))
    out_rate = float(entry.get("output_per_1m", 0.0))
    cost = (prompt_tokens / 1_000_000.0) * in_rate + (completion_tokens / 1_000_000.0) * out_rate
    return round(cost, 6)


@dataclass
class CircuitBreaker:
    """Simple per-provider failure circuit breaker."""

    threshold: int = 5
    reset_seconds: int = 60
    _failures: dict[str, int] = field(default_factory=dict)
    _opened_at: dict[str, float] = field(default_factory=dict)

    def is_open(self, provider: str) -> bool:
        opened = self._opened_at.get(provider)
        if opened is None:
            return False
        if time.monotonic() - opened >= self.reset_seconds:
            # Half-open: allow next attempt
            self._opened_at.pop(provider, None)
            self._failures[provider] = 0
            return False
        return True

    def record_success(self, provider: str) -> None:
        self._failures[provider] = 0
        self._opened_at.pop(provider, None)

    def record_failure(self, provider: str) -> None:
        count = self._failures.get(provider, 0) + 1
        self._failures[provider] = count
        if count >= self.threshold:
            self._opened_at[provider] = time.monotonic()

    def reset(self) -> None:
        self._failures.clear()
        self._opened_at.clear()


class BaseLLMProvider(ABC):
    """Abstract provider implemented by OpenAI, Gemini, and Mock providers."""

    provider_name: str

    @abstractmethod
    async def raw_complete(
        self,
        *,
        messages: list[dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        timeout: float,
        json_schema: dict[str, Any] | None = None,
    ) -> tuple[str, int, int]:
        """Return (content_text, prompt_tokens, completion_tokens)."""
        ...

    @abstractmethod
    async def embed(self, texts: list[str], model: str, timeout: float) -> list[list[float]]:
        """Return embedding vectors for a batch of texts."""
        ...
