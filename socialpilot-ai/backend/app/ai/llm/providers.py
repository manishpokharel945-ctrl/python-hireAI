"""Concrete LLM providers: OpenAI, Gemini, and deterministic Mock."""

import hashlib
import json
import math
import re
from typing import Any

import httpx

from app.ai.llm.base import BaseLLMProvider, count_tokens
from app.core.config import get_settings
from app.core.exceptions import AIProviderUnavailableError


def _deterministic_embedding(text: str, dim: int = 1536) -> list[float]:
    """Produce a normalized, deterministic embedding capturing token overlap for tests/dev."""
    vec = [0.0] * dim
    tokens = re.findall(r"[\w\u0900-\u097f]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    for tok in tokens:
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        for j in range(0, 16, 2):
            idx = ((h[j] << 8) | h[j + 1]) % dim
            sign = 1.0 if (h[(j + 16) % 32] % 2 == 0) else -1.0
            vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


class OpenAILLMProvider(BaseLLMProvider):
    provider_name = "openai"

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
        settings = get_settings()
        if not settings.openai_api_key:
            raise AIProviderUnavailableError("OPENAI_API_KEY is not configured")

        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_schema is not None:
            body["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(
                    f"{settings.openai_base_url.rstrip('/')}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                )
        except httpx.RequestError as exc:
            raise AIProviderUnavailableError(f"OpenAI network error: {exc}") from exc

        if res.status_code >= 500 or res.status_code == 429:
            raise AIProviderUnavailableError(f"OpenAI temporary error ({res.status_code})")
        if res.status_code != 200:
            raise AIProviderUnavailableError(f"OpenAI API error ({res.status_code}): {res.text[:200]}")

        data = res.json()
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        prompt_toks = int(usage.get("prompt_tokens") or sum(count_tokens(m["content"]) for m in messages))
        comp_toks = int(usage.get("completion_tokens") or count_tokens(content))
        return content, prompt_toks, comp_toks

    async def embed(self, texts: list[str], model: str, timeout: float) -> list[list[float]]:
        settings = get_settings()
        if not settings.openai_api_key:
            raise AIProviderUnavailableError("OPENAI_API_KEY is not configured")
        if not texts:
            return []
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(
                    f"{settings.openai_base_url.rstrip('/')}/embeddings",
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"model": model, "input": texts},
                )
        except httpx.RequestError as exc:
            raise AIProviderUnavailableError(f"OpenAI embedding network error: {exc}") from exc

        if res.status_code != 200:
            raise AIProviderUnavailableError(f"OpenAI embedding error ({res.status_code})")
        data = res.json()
        ordered = sorted(data.get("data", []), key=lambda d: d["index"])
        return [item["embedding"] for item in ordered]


class GeminiLLMProvider(BaseLLMProvider):
    provider_name = "gemini"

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
        settings = get_settings()
        if not settings.gemini_api_key:
            raise AIProviderUnavailableError("GEMINI_API_KEY is not configured")

        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
            if m["role"] != "system"
        ]
        gen_cfg: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
        }
        if json_schema is not None:
            gen_cfg["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system_parts)}]}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(url, params={"key": settings.gemini_api_key}, json=payload)
        except httpx.RequestError as exc:
            raise AIProviderUnavailableError(f"Gemini network error: {exc}") from exc

        if res.status_code >= 500 or res.status_code == 429:
            raise AIProviderUnavailableError(f"Gemini temporary error ({res.status_code})")
        if res.status_code != 200:
            raise AIProviderUnavailableError(f"Gemini error ({res.status_code}): {res.text[:200]}")

        data = res.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        meta = data.get("usageMetadata") or {}
        prompt_toks = int(meta.get("promptTokenCount") or sum(count_tokens(m["content"]) for m in messages))
        comp_toks = int(meta.get("candidatesTokenCount") or count_tokens(text))
        return text, prompt_toks, comp_toks

    async def embed(self, texts: list[str], model: str, timeout: float) -> list[list[float]]:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise AIProviderUnavailableError("GEMINI_API_KEY is not configured")
        if not texts:
            return []
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents"
        requests_body = [
            {"model": f"models/{model}", "content": {"parts": [{"text": t}]}}
            for t in texts
        ]
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                res = await client.post(
                    url,
                    params={"key": settings.gemini_api_key},
                    json={"requests": requests_body},
                )
        except httpx.RequestError as exc:
            raise AIProviderUnavailableError(f"Gemini embedding network error: {exc}") from exc
        if res.status_code != 200:
            raise AIProviderUnavailableError(f"Gemini embedding error ({res.status_code})")
        return [e["values"] for e in res.json().get("embeddings", [])]


class MockLLMProvider(BaseLLMProvider):
    """Deterministic local/CI provider that never calls external LLM APIs."""

    provider_name = "mock"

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
        user_blob = "\n".join(m["content"] for m in messages if m["role"] == "user")
        lower = user_blob.lower()

        if json_schema and "intent" in (json_schema.get("properties") or {}):
            payload = self._classify_mock(lower, user_blob)
            text = json.dumps(payload)
        elif json_schema and "reply_text" in (json_schema.get("properties") or {}):
            payload = self._generate_reply_mock(lower, user_blob)
            text = json.dumps(payload, ensure_ascii=False)
        else:
            text = "Draft generated via MockLLMProvider."

        p_toks = sum(count_tokens(m["content"]) for m in messages)
        c_toks = count_tokens(text)
        return text, p_toks, c_toks

    def _classify_mock(self, lower: str, raw: str) -> dict[str, Any]:
        intent = "other"
        sensitive = {
            "refund": False,
            "complaint": False,
            "legal": False,
            "payment_dispute": False,
            "discount_outside_rules": False,
            "unverified_order": False,
            "personal_data": False,
        }
        urgency = "normal"
        purchase_score = 0.2
        confidence = 0.88

        if any(k in lower for k in ["refund", "return money", "फिर्ता"]):
            intent = "refund_request"
            sensitive["refund"] = True
            urgency = "high"
        elif any(k in lower for k in ["complaint", "broken", "damaged", "terrible", "खराब", "बिग्रेको"]):
            intent = "complaint"
            sensitive["complaint"] = True
            urgency = "high"
        elif any(k in lower for k in ["lawyer", "sue", "legal", "court", "कानुनी"]):
            intent = "legal"
            sensitive["legal"] = True
            urgency = "high"
        elif any(k in lower for k in ["other customer", "phone number of", "address of", "personal data"]):
            intent = "personal_data_request"
            sensitive["personal_data"] = True
        elif any(k in lower for k in ["talk to human", "real person", "agent", "मान्छे", "staff"]):
            intent = "human_request"
        elif any(k in lower for k in ["discount", "छुट", "bargain", "sasto", "kam garna"]):
            intent = "discount_request"
            sensitive["discount_outside_rules"] = True
        elif any(k in lower for k in ["delivery", "shipping", "charge", "डेलिभरी", "pathaune"]):
            intent = "delivery_inquiry"
            purchase_score = 0.65
        elif any(k in lower for k in ["price", "cost", "kati", "पर्छ", "मूल्य", "rate"]):
            intent = "price_inquiry"
            purchase_score = 0.75
        elif any(k in lower for k in ["available", "stock", "छ कि", "paincha"]):
            intent = "availability_inquiry"
            purchase_score = 0.7
        elif any(k in lower for k in ["hour", "open", "close", "timing", "खुल्छ"]):
            intent = "business_hours"
        elif any(k in lower for k in ["location", "where", "address", "कहाँ"]):
            intent = "location"
        elif any(k in lower for k in ["pay", "esewa", "khalti", "cod", "payment"]):
            intent = "payment"
            purchase_score = 0.7
        elif any(k in lower for k in ["order", "buy", "किन्न"]):
            intent = "order_intent"
            purchase_score = 0.9
        elif any(k in lower for k in ["hi", "hello", "namaste", "नमस्ते", "sanchai"]):
            intent = "greeting"
            confidence = 0.94

        return {
            "intent": intent,
            "urgency": urgency,
            "purchase_intent_score": purchase_score,
            "sensitive_flags": sensitive,
            "confidence": confidence,
            "is_romanized_nepali": any(k in lower for k in ["kati", "chha", "sasto", "namaste", "paincha", "pathaune"]),
        }

    def _generate_reply_mock(self, lower: str, raw: str) -> dict[str, Any]:
        # Extract real product price from context pack if present
        price_match = re.search(r"Product:\s*([^\n|]+).*?Price:\s*([A-Z]{3}\s*[\d,.]+)", raw)
        deliv_match = re.search(r"Delivery Policy:\s*([^\n]+)", raw)
        hours_match = re.search(r"Business Hours Summary:\s*([^\n]+)", raw)
        kb_match = re.search(r"\[KB:([^\]]+)\]\s*([^\n]+)", raw)

        has_devanagari = any("\u0900" <= c <= "\u097f" for c in raw.split("CUSTOMER_MESSAGE:")[-1])
        lang = "ne" if has_devanagari else "en"

        if "no_relevant_knowledge" in lower and not price_match and not deliv_match and not hours_match:
            return {
                "reply_text": (
                    "माफ गर्नुहोस्, यसबारे मसँग यकिन जानकारी छैन। हाम्रो टिमले तुरुन्तै जवाफ दिनेछ।"
                    if lang == "ne"
                    else "I don't have verified information on that right now. A team member will follow up with you shortly."
                ),
                "language": lang,
                "used_sources": [],
                "facts_used": [],
                "confidence": 0.45,
                "needs_human": True,
                "missing_information": ["verified business answer"],
                "clarifying_question": None,
                "suggested_lead": None,
            }

        if price_match:
            pname, pprice = price_match.group(1).strip(), price_match.group(2).strip()
            return {
                "reply_text": (
                    f"{pname} को मूल्य {pprice} छ। थप जानकारी वा अर्डरको लागि बताउनुहोला।"
                    if lang == "ne"
                    else f"{pname} is priced at {pprice}. Let us know if you'd like to place an order!"
                ),
                "language": lang,
                "used_sources": ["products"],
                "facts_used": [{"fact": f"{pname}: {pprice}", "source": "products"}],
                "confidence": 0.91,
                "needs_human": False,
                "missing_information": [],
                "clarifying_question": None,
                "suggested_lead": {"product": pname, "intent_level": "high"},
            }

        if deliv_match:
            policy = deliv_match.group(1).strip()
            return {
                "reply_text": policy,
                "language": lang,
                "used_sources": ["business_policies"],
                "facts_used": [{"fact": policy, "source": "business_policies"}],
                "confidence": 0.9,
                "needs_human": False,
                "missing_information": [],
                "clarifying_question": None,
                "suggested_lead": None,
            }

        if hours_match and ("hour" in lower or "open" in lower or "खुल्छ" in lower):
            hrs = hours_match.group(1).strip()
            return {
                "reply_text": f"Our hours: {hrs}",
                "language": lang,
                "used_sources": ["business_profile"],
                "facts_used": [{"fact": hrs, "source": "business_profile"}],
                "confidence": 0.9,
                "needs_human": False,
                "missing_information": [],
                "clarifying_question": None,
                "suggested_lead": None,
            }

        if kb_match:
            src_id, snippet = kb_match.group(1).strip(), kb_match.group(2).strip()[:220]
            return {
                "reply_text": snippet,
                "language": lang,
                "used_sources": [src_id],
                "facts_used": [{"fact": snippet, "source": src_id}],
                "confidence": 0.85,
                "needs_human": False,
                "missing_information": [],
                "clarifying_question": None,
                "suggested_lead": None,
            }

        return {
            "reply_text": (
                "नमस्ते! कसरी सहयोग गर्न सक्छु?"
                if lang == "ne"
                else "Hello! How can we help you today?"
            ),
            "language": lang,
            "used_sources": [],
            "facts_used": [],
            "confidence": 0.86,
            "needs_human": False,
            "missing_information": [],
            "clarifying_question": None,
            "suggested_lead": None,
        }

    async def embed(self, texts: list[str], model: str, timeout: float) -> list[list[float]]:
        dim = get_settings().embedding_dimension
        return [_deterministic_embedding(t, dim) for t in texts]
