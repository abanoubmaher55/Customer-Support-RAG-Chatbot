"""Builds GET /admin/analytics from the question log, including topic clusters."""

import logging
import re
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from uuid import UUID

import numpy as np

from app.models.schemas import (
    AnalyticsResponse,
    AnalyticsSummary,
    DailyCount,
    FrequentQuestion,
    RecentQuestion,
    SourceUsage,
    TopicCluster,
    TopicClusterReport,
    TopicCount,
    TopicPoint,
)
from app.services import question_log
from app.services.question_log import LoggedQuestion
from app.ml.topic_clustering import MIN_QUESTIONS, ClusteringResult, assign_to_topics, cluster_questions
from app.ml.topic_labels import label_topics

logger = logging.getLogger(__name__)

DAY = 86_400
MAX_POINTS = 1500
TOP_N = 10
CACHE_TTL_SECONDS = 600

_cache: dict[tuple[UUID, int, int], tuple[tuple, float, AnalyticsResponse]] = {}
_lock = threading.Lock()  # one clustering run at a time


def build_analytics(
    company_id: UUID,
    days: int,
    tz_offset_minutes: int = 0,
    *,
    admin_id: UUID | None = None,
) -> AnalyticsResponse:
    """Build company-scoped analytics; `tz_offset_minutes` is JS Date#getTimezoneOffset()."""
    offset = tz_offset_minutes * 60
    now = time.time()
    today = _local_day(now, offset)
    since = (today - days + 1) * DAY + offset
    previous_since = since - days * DAY

    with _lock:
        rows = question_log.fetch_questions(
            company_id,
            previous_since,
            admin_id=admin_id,
        )
        fingerprint = (len(rows), rows[-1].id if rows else 0, today)
        cache_key = (company_id, days, tz_offset_minutes)
        cached = _cache.get(cache_key)
        if cached and cached[0] == fingerprint and now - cached[1] < CACHE_TTL_SECONDS:
            return cached[2]

        rows = question_log.ensure_embeddings(company_id, rows, admin_id=admin_id)
        current = [q for q in rows if q.asked_at >= since]
        previous = [q for q in rows if q.asked_at < since]
        response = AnalyticsResponse(
            range_days=days,
            summary=_summary(current),
            daily=_daily(current, today - days + 1, days, offset),
            hourly=_hourly(current, offset),
            top_questions=_frequent(current, key=lambda group: len(group))[:TOP_N],
            unanswered_questions=_unanswered(current)[:TOP_N],
            topics=[],
            top_sources=_sources(current),
            recent_questions=_recent(current),
            topic_clusters=_topic_report(current, previous, days),
        )
        response.topics = [
            TopicCount(topic=t.label, count=t.count) for t in response.topic_clusters.topics
        ]
        if response.topic_clusters.status != "unavailable":  # retry failed embedding/clustering next time
            _cache[cache_key] = (fingerprint, now, response)
        return response


def invalidate_cache(company_id: UUID | None = None) -> None:
    with _lock:
        if company_id is None:
            _cache.clear()
        else:
            for key in [k for k in _cache if k[0] == company_id]:
                _cache.pop(key, None)


# ---------------------------------------------------------------- topics


def _topic_report(current: list[LoggedQuestion], previous: list[LoggedQuestion], days: int) -> TopicClusterReport:
    generated_at = _iso(time.time())
    embedded = _with_vectors(current)
    base = {
        "question_count": len(current),
        "embedded_count": len(embedded),
        "noise_count": 0,
        "generated_at": generated_at,
    }

    if len(current) < MIN_QUESTIONS:
        return TopicClusterReport(
            status="not_enough_data",
            method="none",
            label_source="keywords",
            message=f"Topics appear once there are at least {MIN_QUESTIONS} questions in this range (now {len(current)}).",
            **base,
        )
    if len(embedded) < MIN_QUESTIONS:
        return TopicClusterReport(
            status="unavailable",
            method="none",
            label_source="keywords",
            message="Questions couldn't be embedded (check GEMINI_API_KEY and quota). They'll be retried on the next refresh.",
            **base,
        )

    texts = [q.question for q in embedded]
    matrix = np.stack([q.embedding for q in embedded])
    try:
        result = cluster_questions(matrix, texts)
    except Exception:
        logger.exception("Topic clustering failed.")
        return TopicClusterReport(
            status="unavailable", method="none", label_source="keywords", message="Topic clustering failed; see the backend log.", **base
        )

    label_source = label_topics(result.topics, texts)
    topics = _topic_rows(result, embedded, previous)
    return TopicClusterReport(
        status="ok" if topics else "not_enough_data",
        method=result.method,
        label_source=label_source,
        message=result.reason,
        insight=_insight(topics, days),
        params=result.params,
        topics=topics,
        points=_points(result, texts),
        **{**base, "noise_count": result.noise_count},
    )


def _topic_rows(result: ClusteringResult, embedded: list[LoggedQuestion], previous: list[LoggedQuestion]) -> list[TopicCluster]:
    previous_embedded = _with_vectors(previous, dim=len(embedded[0].embedding))
    previous_counts: Counter[int] = Counter()
    if previous_embedded:
        assigned = assign_to_topics(np.stack([q.embedding for q in previous_embedded]), result.topics)
        previous_counts.update(int(a) for a in assigned if a >= 0)

    total = len(embedded)
    rows: list[TopicCluster] = []
    for topic in result.topics:
        members = [embedded[i] for i in topic.member_indices]
        examples = _dedupe(embedded[i].question for i in topic.representative_indices)
        rows.append(
            TopicCluster(
                id=topic.id,
                label=topic.label,
                keywords=topic.keywords,
                count=topic.size,
                share=topic.size / total,
                previous_share=(previous_counts[topic.id] / len(previous_embedded)) if previous_embedded else None,
                answered_rate=sum(q.answered for q in members) / len(members),
                examples=examples[:4],
                centroid=TopicPoint(x=topic.centroid_2d[0], y=topic.centroid_2d[1], topic_id=topic.id, question=topic.label),
            )
        )
    return rows


def _insight(topics: list[TopicCluster], days: int) -> str | None:
    if not topics:
        return None
    top = topics[0]
    period = "this week" if days == 7 else f"in the last {days} days"
    sentence = f"{round(top.share * 100)}% of customer questions {period} are about {top.label}"
    if top.previous_share is not None:
        before = "the week before" if days == 7 else f"the previous {days} days"
        delta = round((top.share - top.previous_share) * 100)
        if delta >= 1:
            sentence += f", up from {round(top.previous_share * 100)}% {before}"
        elif delta <= -1:
            sentence += f", down from {round(top.previous_share * 100)}% {before}"
    return sentence + "."


def _points(result: ClusteringResult, texts: list[str]) -> list[TopicPoint]:
    indices = np.arange(len(texts))
    if len(indices) > MAX_POINTS:
        indices = np.sort(np.random.default_rng(0).choice(indices, MAX_POINTS, replace=False))
    return [
        TopicPoint(
            x=float(result.coords_2d[i, 0]),
            y=float(result.coords_2d[i, 1]),
            topic_id=int(result.labels[i]),
            question=texts[i][:160],
        )
        for i in indices
    ]


def _with_vectors(questions: list[LoggedQuestion], dim: int | None = None) -> list[LoggedQuestion]:
    """Questions that have an embedding of the dominant (or given) dimension."""
    with_vectors = [q for q in questions if q.embedding is not None]
    if not with_vectors:
        return []
    if dim is None:
        dim = Counter(len(q.embedding) for q in with_vectors).most_common(1)[0][0]
    return [q for q in with_vectors if len(q.embedding) == dim]


# ---------------------------------------------------------------- simple aggregates


def _summary(questions: list[LoggedQuestion]) -> AnalyticsSummary:
    sessions = {q.session_id or f"anon-{q.id}" for q in questions}
    latencies = [q.response_ms for q in questions if q.response_ms is not None]
    return AnalyticsSummary(
        total_questions=len(questions),
        total_conversations=len(sessions),
        answered_questions=sum(q.answered for q in questions),
        avg_response_ms=float(np.mean(latencies)) if latencies else 0.0,
    )


def _daily(questions: list[LoggedQuestion], first_day: int, days: int, offset: int) -> list[DailyCount]:
    totals: Counter[int] = Counter()
    misses: Counter[int] = Counter()
    for q in questions:
        day = _local_day(q.asked_at, offset)
        totals[day] += 1
        misses[day] += not q.answered
    return [
        DailyCount(
            date=datetime.fromtimestamp(day * DAY, tz=timezone.utc).date().isoformat(),
            questions=totals[day],
            unanswered=misses[day],
        )
        for day in range(first_day, first_day + days)
    ]


def _hourly(questions: list[LoggedQuestion], offset: int) -> list[int]:
    hours = [0] * 24
    for q in questions:
        hours[int(((q.asked_at - offset) % DAY) // 3600)] += 1
    return hours


def _groups(questions: list[LoggedQuestion]) -> list[list[LoggedQuestion]]:
    grouped: dict[str, list[LoggedQuestion]] = defaultdict(list)
    for q in questions:
        grouped[_normalise(q.question)].append(q)
    return list(grouped.values())


def _frequent(questions: list[LoggedQuestion], key) -> list[FrequentQuestion]:
    rows = []
    for group in sorted(_groups(questions), key=lambda g: (-key(g), -g[-1].asked_at)):
        if key(group) == 0:
            continue
        rows.append(
            FrequentQuestion(
                question=group[-1].question,
                count=key(group),
                answered_rate=sum(q.answered for q in group) / len(group),
                last_asked=_iso(group[-1].asked_at),
            )
        )
    return rows


def _unanswered(questions: list[LoggedQuestion]) -> list[FrequentQuestion]:
    # `count` here is how many times the question went unanswered.
    return _frequent(questions, key=lambda group: sum(not q.answered for q in group))


def _sources(questions: list[LoggedQuestion]) -> list[SourceUsage]:
    counts = Counter(name for q in questions for name in q.sources)
    return [SourceUsage(filename=name, citations=n) for name, n in counts.most_common(TOP_N)]


def _recent(questions: list[LoggedQuestion]) -> list[RecentQuestion]:
    return [
        RecentQuestion(
            question=q.question,
            asked_at=_iso(q.asked_at),
            answered=q.answered,
            response_ms=q.response_ms or 0.0,
            conversation_id=str(q.conversation_id) if q.conversation_id is not None else None,
        )
        for q in reversed(questions[-TOP_N:])
    ]


def _local_day(timestamp: float, offset: int) -> int:
    return int((timestamp - offset) // DAY)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.casefold())).strip()


def _dedupe(texts) -> list[str]:
    seen: set[str] = set()
    unique = []
    for text in texts:
        key = _normalise(text)
        if key not in seen:
            seen.add(key)
            unique.append(text)
    return unique


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat().replace("+00:00", "Z")
