"""Unified LLM client with tier selection, validation retry, backoff, circuit breaker, and fallback."""

import asyncio
import json
import random
import time
from typing import Type

from pydantic import ValidationError

from app.ai.llm.base import (
    BaseLLMProvider,
    CircuitBreaker,
    LLMStructuredResult,
    LLMTextResult,
    LLMUsage,
    ModelTier,
    SchemaT,
    estimate_cost_usd,
)
from app.ai.llm.providers import GeminiLLMProvider, MockLLMProvider, OpenAILLMProvider
from app.core.config import get_settings
from app.core.exceptions import AIProviderUnavailableError

_circuit_breaker = CircuitBreaker()


def get_circuit_breaker() -> CircuitBreaker:
    return _circuit_breaker


def _get_provider_instance(name: str) -> BaseLLMProvider:
    key = name.lower().strip()
    if key == "openai":
        return OpenAILLMProvider()
    if key == "gemini":
        return GeminiLLMProvider()
    if key == "mock":
        settings = get_settings()
        if settings.is_production:
            raise AIProviderUnavailableError("Mock LLM provider cannot be used in production")
        return MockLLMProvider()
    raise AIProviderUnavailableError(f"Unknown LLM provider: {name}")


class LLMClient:
    """High-level provider-agnostic LLM client used by AI pipeline & Content Studio."""

    def __init__(self, provider_override: str | None = None):
        settings = get_settings()
        self.primary_name = provider_override or settings.llm_provider
        self.fallback_name = settings.llm_fallback_provider.strip() or None
        self.embedding_name = provider_override or settings.embedding_provider
        _circuit_breaker.threshold = settings.llm_circuit_breaker_threshold
        _circuit_breaker.reset_seconds = settings.llm_circuit_breaker_reset_seconds

    def _model_for_tier(self, tier: ModelTier) -> str:
        settings = get_settings()
        return settings.llm_fast_model if tier == "fast" else settings.llm_strong_model

    async def _call_with_retry_and_fallback(
        self,
        *,
        messages: list[dict[str, str]],
        tier: ModelTier,
        temperature: float,
        max_tokens: int,
        timeout: float | None,
        json_schema: dict | None = None,
    ) -> tuple[str, LLMUsage]:
        settings = get_settings()
        effective_timeout = float(timeout or settings.llm_timeout_seconds)
        model = self._model_for_tier(tier)

        providers_to_try = [self.primary_name]
        if self.fallback_name and self.fallback_name != self.primary_name:
            providers_to_try.append(self.fallback_name)

        last_error: Exception | None = None
        for pname in providers_to_try:
            if _circuit_breaker.is_open(pname):
                last_error = AIProviderUnavailableError(f"Circuit breaker open for provider '{pname}'")
                continue

            provider = _get_provider_instance(pname)
            for attempt in range(3):
                t0 = time.perf_counter()
                try:
                    content, p_toks, c_toks = await provider.raw_complete(
                        messages=messages,
                        model=model,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        timeout=effective_timeout,
                        json_schema=json_schema,
                    )
                    latency_ms = int((time.perf_counter() - t0) * 1000)
                    _circuit_breaker.record_success(pname)
                    usage = LLMUsage(
                        model=model,
                        provider=pname,
                        prompt_tokens=p_toks,
                        completion_tokens=c_toks,
                        cost_estimate_usd=estimate_cost_usd(model, p_toks, c_toks),
                        latency_ms=latency_ms,
                    )
                    return content, usage
                except AIProviderUnavailableError as exc:
                    last_error = exc
                    _circuit_breaker.record_failure(pname)
                    if attempt < 2 and not _circuit_breaker.is_open(pname):
                        await asyncio.sleep(0.2 * (2 ** attempt) + random.uniform(0, 0.1))
                    else:
                        break

        raise AIProviderUnavailableError(str(last_error) if last_error else "All LLM providers unavailable")

    async def generate_structured(
        self,
        *,
        messages: list[dict[str, str]],
        schema: Type[SchemaT],
        model_tier: ModelTier = "fast",
        temperature: float = 0.1,
        max_tokens: int = 800,
        timeout: float | None = None,
    ) -> LLMStructuredResult:
        """Call LLM for structured JSON output, validate with Pydantic, retry once on schema error."""
        json_schema = schema.model_json_schema()
        attempt_messages = list(messages)
        total_p = 0
        total_c = 0
        total_cost = 0.0
        total_latency = 0

        for validation_attempt in range(2):
            raw_text, usage = await self._call_with_retry_and_fallback(
                messages=attempt_messages,
                tier=model_tier,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout,
                json_schema=json_schema,
            )
            total_p += usage.prompt_tokens
            total_c += usage.completion_tokens
            total_cost += usage.cost_estimate_usd
            total_latency += usage.latency_ms

            try:
                # Strip markdown code fences if a provider wraps JSON
                cleaned = raw_text.strip()
                if cleaned.startswith("```"):
                    cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
                parsed = schema.model_validate_json(cleaned)
                merged_usage = LLMUsage(
                    model=usage.model,
                    provider=usage.provider,
                    prompt_tokens=total_p,
                    completion_tokens=total_c,
                    cost_estimate_usd=round(total_cost, 6),
                    latency_ms=total_latency,
                )
                return LLMStructuredResult(data=parsed, usage=merged_usage, raw_json=cleaned)
            except (ValidationError, json.JSONDecodeError) as exc:
                if validation_attempt == 0:
                    attempt_messages = [
                        *attempt_messages,
                        {"role": "assistant", "content": raw_text},
                        {
                            "role": "user",
                            "content": (
                                f"Your previous JSON failed Pydantic validation: {exc}. "
                                f"Return ONLY valid JSON matching schema: {json.dumps(json_schema)}"
                            ),
                        },
                    ]
                    continue
                raise AIProviderUnavailableError(
                    f"Structured output validation failed after retry: {exc}"
                ) from exc

        raise AIProviderUnavailableError("Structured generation failed")

    async def generate_text(
        self,
        *,
        messages: list[dict[str, str]],
        model_tier: ModelTier = "strong",
        temperature: float = 0.6,
        max_tokens: int = 1000,
        timeout: float | None = None,
    ) -> LLMTextResult:
        """Generate free-form text (used by Content Studio in Milestone 5)."""
        text, usage = await self._call_with_retry_and_fallback(
            messages=messages,
            tier=model_tier,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
            json_schema=None,
        )
        return LLMTextResult(text=text, usage=usage)

    async def embed(self, texts: list[str], batch_size: int = 32) -> list[list[float]]:
        """Embed a list of texts in batches."""
        if not texts:
            return []
        settings = get_settings()
        provider = _get_provider_instance(self.embedding_name)
        vectors: list[list[float]] = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            batch_vecs = await provider.embed(
                batch,
                model=settings.embedding_model,
                timeout=float(settings.llm_timeout_seconds),
            )
            vectors.extend(batch_vecs)
        return vectors
