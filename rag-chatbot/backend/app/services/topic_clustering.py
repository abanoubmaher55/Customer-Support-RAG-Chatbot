"""Topic clustering for customer questions: UMAP -> HDBSCAN, with a K-Means fallback.

Pipeline (pure functions, no I/O, so it is easy to test):
  1. UMAP reduces the question embeddings to a few dimensions (cosine metric),
     which makes density-based clustering work on high-dimensional text vectors.
  2. HDBSCAN finds dense groups of any shape and marks outliers as noise (-1).
  3. If HDBSCAN finds fewer than two topics, or calls most questions noise
     (common with small or very uniform logs), K-Means takes over with k picked
     by silhouette score, so every question gets a topic.
  4. A second, 2-D UMAP projection gives the dashboard's topic map.
  5. Each topic gets c-TF-IDF keywords and the questions closest to its centre.
"""

import logging
import threading
import warnings
from dataclasses import dataclass, field

import numpy as np
from sklearn.cluster import HDBSCAN, KMeans
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from sklearn.metrics import silhouette_score

logger = logging.getLogger(__name__)

MIN_QUESTIONS = 12
MAX_KMEANS_K = 10
MAX_NOISE_SHARE = 0.5
MIN_TOPIC_SIZE = 5
MIN_TOPIC_SHARE = 0.05
# New questions join a topic when they are about as close to its centre as its own members are.
SIMILARITY_MARGIN = 0.05
RANDOM_STATE = 42
# UMAP's numba kernels abort the process when two threads run them at once
# (e.g. the start-up warm-up and a dashboard request), so every call is serialised.
_UMAP_LOCK = threading.Lock()

# A few high-frequency Arabic function words, so keywords stay meaningful for Arabic questions.
_ARABIC_STOP_WORDS = {
    "في", "من", "على", "عن", "الى", "إلى", "ان", "أن", "هل", "ما", "ماذا", "كيف", "لماذا", "متى", "هو", "هي",
    "انا", "أنا", "انت", "لي", "لا", "مش", "ده", "دي", "اللي", "عايز", "عاوز", "ممكن", "يا", "و", "او", "أو",
    "مع", "كان", "تم", "بعد", "قبل", "هذا", "هذه", "ايه", "إيه", "فين", "امتى", "ليه", "إزاي", "ازاي",
}
STOP_WORDS = sorted(set(ENGLISH_STOP_WORDS) | _ARABIC_STOP_WORDS | {"hi", "hello", "please", "thanks", "thank", "want", "need", "know", "just", "did", "does", "can", "ve", "don", "doesn", "didn", "won", "isn", "hasn"})


@dataclass
class Topic:
    id: int
    size: int
    member_indices: list[int]
    keywords: list[str]
    representative_indices: list[int]
    centroid_2d: tuple[float, float]
    centroid: np.ndarray = field(repr=False)
    # Similarity to the centre a new question needs to count as this topic (used for trends).
    similarity_floor: float = 0.0
    label: str = ""
    # Cluster id as the clustering algorithm numbered it, before sorting by size.
    source_label: int = field(default=-1, repr=False)


@dataclass
class ClusteringResult:
    method: str  # "hdbscan" | "kmeans" | "none"
    labels: np.ndarray  # topic id per question, -1 = noise / unclustered
    topics: list[Topic]
    coords_2d: np.ndarray  # (n, 2) in [0, 1]
    params: dict[str, float | int | str] = field(default_factory=dict)
    reason: str | None = None

    @property
    def noise_count(self) -> int:
        return int((self.labels < 0).sum())


def cluster_questions(embeddings: np.ndarray, texts: list[str]) -> ClusteringResult:
    n = len(texts)
    if n < MIN_QUESTIONS:
        return ClusteringResult(
            method="none",
            labels=np.full(n, -1),
            topics=[],
            coords_2d=np.zeros((n, 2)),
            reason=f"Need at least {MIN_QUESTIONS} questions to find topics (have {n}).",
        )

    embeddings = _normalise(np.asarray(embeddings, dtype=np.float32))
    n_neighbors = int(max(2, min(15, n - 1, round(np.sqrt(n) * 1.5))))
    reduced = _umap(embeddings, n_components=min(5, n - 2), n_neighbors=n_neighbors, min_dist=0.0)

    # ~5% of questions (at least 5): coarse enough that one question asked a few times
    # in slightly different words stays part of a topic instead of becoming its own.
    min_cluster_size = int(max(MIN_TOPIC_SIZE, min(60, round(n * MIN_TOPIC_SHARE))))
    labels = HDBSCAN(min_cluster_size=min_cluster_size, min_samples=max(2, min_cluster_size // 2), copy=True).fit_predict(reduced)
    found = int(labels.max()) + 1
    noise_share = float((labels < 0).mean())
    params: dict[str, float | int | str] = {
        "umap_n_neighbors": n_neighbors,
        "umap_n_components": int(reduced.shape[1]),
        "hdbscan_min_cluster_size": min_cluster_size,
    }

    if found >= 2 and noise_share <= MAX_NOISE_SHARE:
        method = "hdbscan"
    else:
        method = "kmeans"
        labels, k = _kmeans_best_k(reduced)
        params["kmeans_k"] = k
        params["fallback_reason"] = (
            f"HDBSCAN found {found} topic{'s' if found != 1 else ''}"
            f" with {noise_share:.0%} noise"
        )

    coords = _unit_box(_umap(embeddings, n_components=2, n_neighbors=n_neighbors, min_dist=0.1))
    topics = _describe_topics(labels, embeddings, coords, texts)
    labels = _relabel_by_size(labels, topics)
    return ClusteringResult(method=method, labels=labels, topics=topics, coords_2d=coords, params=params)


def assign_to_topics(embeddings: np.ndarray, topics: list[Topic]) -> np.ndarray:
    """Nearest topic for new vectors (e.g. the previous period), or -1 if too far from all."""
    if len(embeddings) == 0 or not topics:
        return np.full(len(embeddings), -1)
    centroids = np.stack([topic.centroid for topic in topics])
    similarity = _normalise(np.asarray(embeddings, dtype=np.float32)) @ centroids.T
    best = similarity.argmax(axis=1)
    floors = np.array([topic.similarity_floor for topic in topics])
    return np.where(similarity[np.arange(len(best)), best] >= floors[best], best, -1)


def keyword_label(topic: Topic) -> str:
    """Readable fallback name when no LLM label is available."""
    words = topic.keywords[:3]
    return " / ".join(word.capitalize() for word in words) if words else f"Topic {topic.id + 1}"


def warm_up() -> None:
    """Compile UMAP's numba kernels once, so the first dashboard load isn't slow."""
    rng = np.random.default_rng(0)
    sample = _normalise(rng.normal(size=(40, 16)).astype(np.float32))
    _umap(sample, n_components=2, n_neighbors=5, min_dist=0.1)


# ---------------------------------------------------------------- internals


def _umap(data: np.ndarray, *, n_components: int, n_neighbors: int, min_dist: float) -> np.ndarray:
    import umap  # imported lazily: numba start-up is slow and only analytics needs it

    with _UMAP_LOCK, warnings.catch_warnings():
        warnings.simplefilter("ignore")  # n_jobs/random_state and spectral-init notices
        reducer = umap.UMAP(
            n_components=n_components,
            n_neighbors=n_neighbors,
            min_dist=min_dist,
            metric="cosine",
            random_state=RANDOM_STATE,
            init="spectral" if len(data) > n_components + 1 else "random",
        )
        return np.asarray(reducer.fit_transform(data), dtype=np.float64)


def _kmeans_best_k(reduced: np.ndarray) -> tuple[np.ndarray, int]:
    n = len(reduced)
    best_labels, best_k, best_score = np.zeros(n, dtype=int), 1, -1.0
    for k in range(2, max(3, min(MAX_KMEANS_K, n // 4) + 1)):
        labels = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit_predict(reduced)
        if len(set(labels)) < 2:
            continue
        score = float(silhouette_score(reduced, labels))
        if score > best_score:
            best_labels, best_k, best_score = labels, k, score
    return best_labels, best_k


def _describe_topics(labels: np.ndarray, embeddings: np.ndarray, coords: np.ndarray, texts: list[str]) -> list[Topic]:
    topic_ids = sorted({int(label) for label in labels if label >= 0}, key=lambda t: -(labels == t).sum())
    keywords = _ctfidf_keywords(labels, topic_ids, texts)

    topics: list[Topic] = []
    for new_id, old_id in enumerate(topic_ids):
        members = np.flatnonzero(labels == old_id)
        centroid = _normalise(embeddings[members].mean(axis=0, keepdims=True))[0]
        similarity = embeddings[members] @ centroid
        order = members[np.argsort(-similarity)]
        topics.append(
            Topic(
                id=new_id,
                size=len(members),
                member_indices=members.tolist(),
                keywords=keywords.get(old_id, []),
                representative_indices=order[:5].tolist(),
                centroid_2d=(float(coords[members, 0].mean()), float(coords[members, 1].mean())),
                centroid=centroid,
                similarity_floor=float(np.percentile(similarity, 2)) - SIMILARITY_MARGIN,
                source_label=old_id,
            )
        )
        topics[-1].label = keyword_label(topics[-1])
    return topics


def _relabel_by_size(labels: np.ndarray, topics: list[Topic]) -> np.ndarray:
    relabelled = np.full(len(labels), -1)
    for topic in topics:
        relabelled[labels == topic.source_label] = topic.id
    return relabelled


def _ctfidf_keywords(labels: np.ndarray, topic_ids: list[int], texts: list[str], top_n: int = 6) -> dict[int, list[str]]:
    """Class-based TF-IDF: words frequent in one topic but rare across topics."""
    if not topic_ids:
        return {}
    documents = [" ".join(texts[i] for i in np.flatnonzero(labels == t)) for t in topic_ids]
    try:
        vectorizer = CountVectorizer(stop_words=STOP_WORDS, token_pattern=r"(?u)\b[^\W\d_]{3,}\b", ngram_range=(1, 2), min_df=1)
        counts = vectorizer.fit_transform(documents).toarray().astype(np.float64)
    except ValueError:  # empty vocabulary
        return {t: [] for t in topic_ids}
    words = vectorizer.get_feature_names_out()
    tf = counts / np.clip(counts.sum(axis=1, keepdims=True), 1, None)
    average_words = counts.sum() / len(topic_ids)
    idf = np.log(1 + average_words / np.clip(counts.sum(axis=0), 1, None))
    scores = tf * idf
    result: dict[int, list[str]] = {}
    for row, topic_id in enumerate(topic_ids):
        ranked = [words[i] for i in np.argsort(-scores[row]) if scores[row, i] > 0]
        picked: list[str] = []
        for word in ranked:
            # Skip a unigram already covered by a chosen bigram (and vice versa).
            if any(word in chosen.split() or chosen in word.split() for chosen in picked):
                continue
            picked.append(word)
            if len(picked) == top_n:
                break
        result[topic_id] = picked
    return result


def _normalise(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=-1, keepdims=True)
    return matrix / np.clip(norms, 1e-12, None)


def _unit_box(coords: np.ndarray) -> np.ndarray:
    low, high = coords.min(axis=0), coords.max(axis=0)
    return (coords - low) / np.where(high - low > 0, high - low, 1)
