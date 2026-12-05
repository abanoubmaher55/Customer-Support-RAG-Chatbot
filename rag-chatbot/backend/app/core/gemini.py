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
