import re
import threading

from google import genai

from app.core.config import settings

MAX_RETRY_DELAY_SECONDS = 65.0

_RATE_LIMIT_MARKERS = (
    "429",
    "quota",
    "rate limit",
    "resource exhausted",
    "resource_exhausted",
)
_DAILY_QUOTA_MARKERS = ("perday", "per_day", "daily")
_RETRY_DELAY_PATTERNS = (
    re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE),
    re.compile(r"['\"]retryDelay['\"]\s*:\s*['\"](\d+(?:\.\d+)?)s['\"]", re.IGNORECASE),
)

_client_lock = threading.Lock()
_client_cache: dict[str | None, genai.Client] = {}


def get_gemini_client(api_key: str | None = None) -> genai.Client:
    """Return a cached thread-safe Google GenAI client for the given or configured API key."""
    resolved_key = api_key if api_key is not None else (settings.gemini_api_key or None)
    with _client_lock:
        client = _client_cache.get(resolved_key)
        if client is None:
            client = genai.Client(api_key=resolved_key)
            _client_cache[resolved_key] = client
        return client


def clear_gemini_client_cache() -> None:
    """Clear cached GenAI clients (useful in tests or config reloads)."""
    with _client_lock:
        _client_cache.clear()


def is_rate_limit_error(error_text: str) -> bool:
    lowered = error_text.lower()
    return any(marker in lowered for marker in _RATE_LIMIT_MARKERS)


def is_daily_quota_error(error_text: str) -> bool:
    lowered = error_text.lower()
    return any(marker in lowered for marker in _DAILY_QUOTA_MARKERS)


def parse_retry_delay(error_text: str) -> float | None:
    """Extract provider-suggested retry delay in seconds from a 429 error message."""
    for pattern in _RETRY_DELAY_PATTERNS:
        match = pattern.search(error_text)
        if match:
            return float(match.group(1))
    return None


def compute_retry_delay(
    error_text: str,
    attempt: int,
    base_delay: float,
    max_delay: float = MAX_RETRY_DELAY_SECONDS,
) -> float:
    """Compute bounded retry delay honoring provider retryDelay when present."""
    suggested = parse_retry_delay(error_text)
    if suggested is not None and base_delay > 0:
        return min(suggested + 1.0, max_delay)
    return min(base_delay * (2**attempt), max_delay)


# Chat generation uses structured output so the service can validate grounding and citations.
import json
import time
from pydantic import BaseModel, Field
from google.genai import types


class StructuredAnswer(BaseModel):
    answer: str = Field(description="A concise answer in the user's language.")
    grounded: bool = Field(description="True only when the supplied context answers the question.")
    cited_indices: list[int] = Field(default_factory=list, description="Zero-based context block indices supporting the answer.")


def _generate_with_retry(prompt: str, *, response_schema=None, temperature: float = 0.1):
    """Call Gemini with a small bounded retry for transient 429 rate limits."""
    client = get_gemini_client()
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            return client.models.generate_content(
                model=settings.gemini_chat_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature,
                    response_mime_type="application/json",
                    response_schema=response_schema,
                ),
            )
        except Exception as exc:
            error_text = str(exc)
            if not is_rate_limit_error(error_text) or is_daily_quota_error(error_text) or attempt >= max_attempts - 1:
                raise
            delay = compute_retry_delay(error_text, attempt, base_delay=2.0, max_delay=MAX_RETRY_DELAY_SECONDS)
            time.sleep(delay)

def contextualize_question(message: str, history: list[tuple[str, str]]) -> str:
    """Rewrite a follow-up into a standalone search query using recent conversation turns."""
    if not history:
        return message
    transcript = "\n".join(f"User: {q}\nAssistant: {a}" for q, a in history[-6:])
    prompt = (
        "Rewrite the latest customer question as a standalone search query. "
        "Preserve its language and intent. Do not answer it. Return JSON with one field: search_query.\n\n"
        f"Conversation:\n{transcript}\nLatest question: {message}"
    )
    class QueryRewrite(BaseModel):
        search_query: str
    response = _generate_with_retry(prompt, response_schema=QueryRewrite, temperature=0.1)
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        value = getattr(parsed, "search_query", None) or (parsed.get("search_query") if isinstance(parsed, dict) else None)
    else:
        try:
            value = json.loads(response.text or "{}").get("search_query")
        except (ValueError, TypeError):
            value = None
    return str(value).strip() if value and str(value).strip() else message

def generate_grounded_answer(message: str, context_blocks: list[str]) -> StructuredAnswer:
    """Generate a customer-support answer strictly grounded in numbered retrieved chunks."""
    context = "\n\n".join(context_blocks)
    prompt = (
        "You are a customer-support assistant. Answer ONLY using the context below; never use outside knowledge. "
        "Reply in the same language as the user's question (Arabic or English). Be clear, concise, and helpful. "
        "If the context does not contain enough information to answer, set grounded=false, provide a polite brief not-found answer, "
        "and return cited_indices=[]. If grounded=true, cite only the numbered context blocks that support the answer. "
        "Return the required structured JSON.\n\n"
        f"Question: {message}\n\nContext:\n{context}"
    )
    response = _generate_with_retry(prompt, response_schema=StructuredAnswer, temperature=0.15)
    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, StructuredAnswer):
        return parsed
    if parsed is not None:
        return StructuredAnswer.model_validate(parsed)
    return StructuredAnswer.model_validate_json(response.text or "{}")
