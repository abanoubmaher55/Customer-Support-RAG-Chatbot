"""Human-readable names for question topics, written by Gemini in one batched call.

Falls back to the c-TF-IDF keyword labels the clustering already set, so the
dashboard keeps working when the LLM is unavailable or over quota.
"""

import hashlib
import json
import logging
import threading
from collections import OrderedDict

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.core.config import settings
from app.services.topic_clustering import Topic

logger = logging.getLogger(__name__)

EXAMPLES_PER_TOPIC = 10
CACHE_SIZE = 256

_cache: OrderedDict[str, str] = OrderedDict()
_cache_lock = threading.Lock()

_PROMPT = """You name clusters of customer-support questions for an analytics dashboard.
For each topic below, write a short, specific label (2 to 4 words) naming the customer's
problem or request, e.g. "Shipping delays", "Refund status", "Password reset".
Write each label in the same language as most of that topic's questions.
Don't add numbers, quotes or trailing punctuation. Return one entry per topic id.

Topics:
{topics}"""


class _Label(BaseModel):
    id: int
    label: str


def label_topics(topics: list[Topic], texts: list[str]) -> str:
    """Set topic.label in place. Returns "llm", "keywords" or "mixed"."""
    if not topics:
        return "keywords"

    keys = {topic.id: _cache_key(topic, texts) for topic in topics}
    with _cache_lock:
        cached = {topic.id: _cache[keys[topic.id]] for topic in topics if keys[topic.id] in _cache}

    missing = [topic for topic in topics if topic.id not in cached]
    fresh: dict[int, str] = {}
    if missing:
        try:
            fresh = _ask_llm(missing, texts)
        except Exception as exc:  # quota, network, malformed output
            logger.warning("Topic labelling via Gemini failed, keeping keyword labels: %s", exc)

    with _cache_lock:
        for topic_id, label in fresh.items():
            _cache[keys[topic_id]] = label
            _cache.move_to_end(keys[topic_id])
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)

    named = {**cached, **fresh}
    for topic in topics:
        if topic.id in named:
            topic.label = named[topic.id]
    if len(named) == len(topics):
        return "llm"
    return "mixed" if named else "keywords"


def _ask_llm(topics: list[Topic], texts: list[str]) -> dict[int, str]:
    payload = [
        {
            "id": topic.id,
            "keywords": topic.keywords,
            "example_questions": [texts[i] for i in topic.representative_indices[:EXAMPLES_PER_TOPIC]],
        }
        for topic in topics
    ]
    client = genai.Client(api_key=settings.gemini_api_key or None)
    response = client.models.generate_content(
        model=settings.gemini_chat_model,
        contents=_PROMPT.format(topics=json.dumps(payload, ensure_ascii=False, indent=1)),
        config=types.GenerateContentConfig(
            temperature=0.2,
            response_mime_type="application/json",
            response_schema=list[_Label],
        ),
    )
    wanted = {topic.id for topic in topics}
    labels: dict[int, str] = {}
    for item in json.loads(response.text or "[]"):
        parsed = _Label.model_validate(item)
        label = parsed.label.strip().strip("\"'.").strip()
        if parsed.id in wanted and 0 < len(label) <= 60:
            labels[parsed.id] = label
    return labels


def _cache_key(topic: Topic, texts: list[str]) -> str:
    """Same core questions -> same name, even when the topic gains a few new members."""
    core = sorted(texts[i] for i in topic.representative_indices[:EXAMPLES_PER_TOPIC])
    return hashlib.sha256("\n".join(core).encode("utf-8")).hexdigest()
