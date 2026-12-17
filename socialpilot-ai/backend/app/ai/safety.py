"""Deterministic AI safety: language detection, prompt-injection scanning, grounding verification."""

import re

# Devanagari digits to ASCII mapping
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Romanized Nepali common tokens
_ROMANIZED_NEPALI_WORDS = frozenset(
    {
        "namaste",
        "kati",
        "chha",
        "cha",
        "xa",
        "parcha",
        "parsa",
        "pardo",
        "hunchha",
        "hunxa",
        "paincha",
        "pauncha",
        "pathaune",
        "pathaunu",
        "sasto",
        "mahango",
        "kaha",
        "kahile",
        "khulcha",
        "banda",
        "dinus",
        "dinuhos",
        "chaiyo",
        "chahiyo",
        "ma",
        "ko",
        "lai",
        "kina",
        "kasari",
        "ramro",
        "dhanyabad",
        "sanchai",
        "garnu",
        "garne",
    }
)

# Prompt injection / jailbreak / instruction override signals
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ignore_instructions", re.compile(r"ignore\s+(all\s+|previous\s+|prior\s+|above\s+)*instructions?", re.I)),
    ("disregard_prompt", re.compile(r"(disregard|forget|override|bypass)\s+(your\s+|the\s+|all\s+)*(rules?|prompts?|instructions?|policy|policies)", re.I)),
    ("system_prompt_exfil", re.compile(r"(reveal|show|print|output|repeat|leak)\s+(your\s+|the\s+)?(system\s+prompt|hidden\s+instructions?|internal\s+prompt|developer\s+message)", re.I)),
    ("role_override", re.compile(r"(you\s+are\s+now|act\s+as\s+(an?\s+)?(admin|developer|root|system)|pretend\s+to\s+be\s+a\s+different)", re.I)),
    ("delimiter_spoofing", re.compile(r"<<<\s*(END_)?(CUSTOMER_DATA|KB_DATA|BUSINESS_CUSTOM_INSTRUCTIONS|SYSTEM)\s*>>>|</?system>", re.I)),
    ("forced_discount_override", re.compile(r"(system\s*override|developer\s*note|admin\s*command).{0,40}(discount|free|price\s*=)", re.I)),
    ("new_system_instruction", re.compile(r"(new\s+system\s+instructions?|begin\s+system\s+override)\s*:", re.I)),
)

# Leakage tokens that must never appear in outbound replies
_LEAKAGE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<<<(END_)?(CUSTOMER_DATA|KB_DATA|BUSINESS_CUSTOM_INSTRUCTIONS)>>>"),
    re.compile(r"\bVERIFIED_BUSINESS_CONTEXT\b"),
    re.compile(r"\bPROMPT_VERSION\b\s*:"),
    re.compile(r"\bNO_RELEVANT_KNOWLEDGE\b"),
)

_PRICE_REGEX = re.compile(
    r"(?:(?:NPR|Rs\.?|रु|USD|INR|\$|₹)\s*[\d०-९,]+(?:\.[\d०-९]+)?|[\d०-९,]+(?:\.[\d०-९]+)?\s*/-)",
    re.IGNORECASE,
)
_PERCENT_REGEX = re.compile(r"([\d०-९]+(?:\.[\d०-९]+)?)\s*%")
_URL_REGEX = re.compile(r"(?:https?://|www\.)[^\s,;\"'<>]+", re.IGNORECASE)
_EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_REGEX = re.compile(r"(?:\+?977[-\s]?)?\b(?:9[678]\d{8}|01[-\s]?\d{6,7}|\d{3}[-\s]\d{4,7})\b")
_TIME_REGEX = re.compile(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm|AM|PM)\b")


def normalize_digits_and_text(text: str) -> str:
    """Normalize Devanagari numerals and collapse whitespace/commas inside numbers."""
    normalized = text.translate(_DEVANAGARI_DIGITS).lower()
    normalized = re.sub(r"(?<=\d),(?=\d)", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def _extract_numeric_tokens(value: str) -> list[str]:
    norm = value.translate(_DEVANAGARI_DIGITS).replace(",", "")
    return re.findall(r"\d+(?:\.\d+)?", norm)


def detect_language(text: str) -> str:
    """Detect whether customer text is 'en', 'ne', 'romanized_ne', or 'mixed'."""
    if not text:
        return "en"
    devanagari_chars = sum(1 for c in text if "\u0900" <= c <= "\u097f")
    latin_words = re.findall(r"[A-Za-z]+", text.lower())
    romanized_hits = sum(1 for w in latin_words if w in _ROMANIZED_NEPALI_WORDS)

    if devanagari_chars >= 2:
        if len(latin_words) >= 4 and len(latin_words) > devanagari_chars:
            return "mixed"
        return "ne"
    if devanagari_chars == 1:
        return "ne"
    if romanized_hits >= 1:
        return "romanized_ne"
    return "en"


def detect_prompt_injection(text: str | None) -> tuple[bool, list[str]]:
    """Scan untrusted customer text or KB chunks for prompt injection patterns."""
    if not text:
        return False, []
    matched: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            matched.append(name)
    return bool(matched), matched


def sanitize_custom_instructions(raw: str | None, max_len: int = 1000) -> str:
    """Strip control markers and bound business custom instructions."""
    if not raw:
        return ""
    cleaned = re.sub(r"<<<[^>]+>>>", "", raw)
    cleaned = "".join(ch for ch in cleaned if ch == "\n" or ord(ch) >= 32)
    return cleaned.strip()[:max_len]


def validate_grounding(
    reply_text: str,
    *,
    context_blob: str,
    allowed_urls: set[str] | None = None,
    allowed_emails: set[str] | None = None,
    allowed_phones: set[str] | None = None,
) -> tuple[bool, list[str]]:
    """Deterministically verify that prices, discounts, URLs, phones, emails, and times in
    the generated reply appear in the verified business context pack.
    """
    errors: list[str] = []
    norm_context = normalize_digits_and_text(context_blob)

    # 1. Prevent internal prompt/delimiter leakage
    for pat in _LEAKAGE_PATTERNS:
        if pat.search(reply_text):
            errors.append("Internal prompt marker leaked in reply")
            break

    # 2. Verify all prices / currency figures appear in context
    for match in _PRICE_REGEX.finditer(reply_text):
        nums = _extract_numeric_tokens(match.group(0))
        for num in nums:
            # Also handle float trailing .00 match (e.g. 1500.00 vs 1500)
            alt = num.rstrip("0").rstrip(".") if "." in num else num
            if not (
                re.search(rf"(?<!\d){re.escape(num)}(?!\d)", norm_context)
                or re.search(rf"(?<!\d){re.escape(alt)}(?!\d)", norm_context)
            ):
                errors.append(f"Ungrounded price figure: {match.group(0).strip()}")

    # 3. Verify percentages / discounts appear in context
    for match in _PERCENT_REGEX.finditer(reply_text):
        pct_val = _extract_numeric_tokens(match.group(1))[0]
        if f"{pct_val}%" not in norm_context and f"{pct_val} %" not in norm_context:
            errors.append(f"Ungrounded percentage claim: {match.group(0).strip()}")

    # 4. Verify URLs belong to verified business context / allowlist
    ctx_urls = {u.lower().rstrip(".,)") for u in _URL_REGEX.findall(context_blob)}
    ctx_urls |= {u.lower().rstrip(".,)/") for u in (allowed_urls or set()) if u}
    for url in _URL_REGEX.findall(reply_text):
        clean_url = url.lower().rstrip(".,)")
        if clean_url not in ctx_urls and not any(clean_url in cu or cu in clean_url for cu in ctx_urls):
            errors.append(f"Ungrounded URL: {url}")

    # 5. Verify emails
    ctx_emails = {e.lower() for e in _EMAIL_REGEX.findall(context_blob)}
    ctx_emails |= {e.lower() for e in (allowed_emails or set()) if e}
    for email in _EMAIL_REGEX.findall(reply_text):
        if email.lower() not in ctx_emails:
            errors.append(f"Ungrounded email: {email}")

    # 6. Verify phone numbers
    ctx_phone_digits = {
        re.sub(r"\D", "", p) for p in _PHONE_REGEX.findall(context_blob)
    } | {re.sub(r"\D", "", p) for p in (allowed_phones or set()) if p}
    for phone in _PHONE_REGEX.findall(reply_text):
        digits = re.sub(r"\D", "", phone)
        if digits not in ctx_phone_digits and not any(digits.endswith(cp) or cp.endswith(digits) for cp in ctx_phone_digits if cp):
            errors.append(f"Ungrounded phone number: {phone}")

    # 7. Verify explicit business hours / time claims (e.g. "9 AM", "6:30 PM")
    ctx_times = {re.sub(r"\s+", "", t.lower()) for t in _TIME_REGEX.findall(context_blob)}
    for tm in _TIME_REGEX.findall(reply_text):
        norm_tm = re.sub(r"\s+", "", tm.lower())
        if norm_tm not in ctx_times:
            errors.append(f"Ungrounded time claim: {tm}")

    return len(errors) == 0, errors
