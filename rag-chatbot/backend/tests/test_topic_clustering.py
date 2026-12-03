import numpy as np

from app.services.topic_clustering import (
    MIN_QUESTIONS,
    assign_to_topics,
    cluster_questions,
    keyword_label,
)

THEMES = {
    "shipping": ["Where is my shipment, delivery is late", "My package delivery is delayed again", "Shipping delay on my order"],
    "refund": ["How do I get a refund for my order", "Refund still not received", "When will my refund arrive"],
    "password": ["I forgot my password and cannot login", "Password reset email never came", "Cannot login, reset password"],
}


def _blobs(per_theme: int = 20, dim: int = 32, seed: int = 0):
    """Three well-separated groups of unit vectors, with matching question texts."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(len(THEMES), dim)) * 5
    vectors, texts, truth = [], [], []
    for index, (theme, phrases) in enumerate(THEMES.items()):
        for i in range(per_theme):
            vectors.append(centres[index] + rng.normal(scale=0.3, size=dim))
            texts.append(phrases[i % len(phrases)])
            truth.append(theme)
    return np.asarray(vectors, dtype=np.float32), texts, truth


def test_finds_the_three_themes():
    embeddings, texts, truth = _blobs()
    result = cluster_questions(embeddings, texts)

    assert result.method in {"hdbscan", "kmeans"}
    assert len(result.topics) == 3
    # Every topic is pure: all of its members share one ground-truth theme.
    for topic in result.topics:
        assert len({truth[i] for i in topic.member_indices}) == 1
    assert result.coords_2d.shape == (len(texts), 2)
    assert result.coords_2d.min() >= 0 and result.coords_2d.max() <= 1
    # Topics are numbered by size and labels match the topic list.
    assert [t.id for t in result.topics] == list(range(3))
    assert set(result.labels.tolist()) - {-1} == {0, 1, 2}


def test_keywords_describe_the_topic():
    embeddings, texts, truth = _blobs()
    result = cluster_questions(embeddings, texts)
    by_theme = {truth[t.member_indices[0]]: t for t in result.topics}

    assert any("refund" in word for word in by_theme["refund"].keywords)
    assert any("password" in word for word in by_theme["password"].keywords)
    assert keyword_label(by_theme["refund"])  # never empty


def test_too_few_questions_returns_no_topics():
    embeddings, texts, _ = _blobs(per_theme=3)
    assert len(texts) < MIN_QUESTIONS
    result = cluster_questions(embeddings, texts)

    assert result.method == "none"
    assert result.topics == []
    assert result.reason and str(MIN_QUESTIONS) in result.reason


def test_kmeans_fallback_when_hdbscan_sees_one_blob():
    rng = np.random.default_rng(1)
    embeddings = rng.normal(size=(40, 16)).astype(np.float32)  # no structure at all
    texts = [f"question number {i}" for i in range(40)]
    result = cluster_questions(embeddings, texts)

    if result.method == "kmeans":
        assert result.noise_count == 0
        assert "kmeans_k" in result.params
    assert len(result.topics) >= 1


def test_assign_to_topics_maps_new_questions_and_rejects_outliers():
    embeddings, texts, truth = _blobs()
    result = cluster_questions(embeddings, texts)
    fresh, _, fresh_truth = _blobs(per_theme=4, seed=0)
    outlier = np.random.default_rng(9).normal(size=(1, fresh.shape[1])).astype(np.float32) * 5

    assigned = assign_to_topics(np.vstack([fresh, outlier]), result.topics)
    theme_of_topic = {t.id: truth[t.member_indices[0]] for t in result.topics}

    assert [theme_of_topic.get(int(a)) for a in assigned[:-1]] == fresh_truth
    assert assigned[-1] == -1
