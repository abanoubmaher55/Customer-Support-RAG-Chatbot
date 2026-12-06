"""Question embeddings for unsupervised topic clustering (MRL-truncated, L2-normalised)."""

import numpy as np
from google.genai import types

from app.core.config import settings
from app.core.gemini import get_gemini_client


def embed_for_clustering(texts: list[str]) -> np.ndarray:
    """Gemini embeddings tuned for clustering, truncated (MRL) and re-normalised."""
    client = get_gemini_client()
    response = client.models.embed_content(
        model=settings.gemini_embedding_model,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type="CLUSTERING",
            output_dimensionality=settings.question_embedding_dim,
        ),
    )
    matrix = np.asarray([item.values for item in response.embeddings], dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.clip(norms, 1e-12, None)
