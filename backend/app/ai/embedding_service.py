"""Embedding backends: dependency-free hashing (default), sentence-transformers, or OpenAI-compatible API."""
from functools import lru_cache

import httpx
import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, HashingVectorizer

from app.core.config import settings


_STOP = set(ENGLISH_STOP_WORDS) | {"dataset", "data", "column", "columns", "mean", "means", "meaning"}


@lru_cache
def _hasher():
    return HashingVectorizer(n_features=settings.EMBEDDING_DIM, alternate_sign=False, norm="l2", ngram_range=(1, 2),
                             lowercase=True, stop_words=list(_STOP), token_pattern=r"(?u)\b[a-zA-Z0-9_]{2,}\b")


@lru_cache
def _st_model():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(settings.EMBEDDING_MODEL)


def embed_texts(texts: list[str]) -> np.ndarray:
    backend = settings.EMBEDDING_BACKEND
    if backend == "sentence-transformers":
        v = np.asarray(_st_model().encode(texts, normalize_embeddings=True))
    elif backend == "openai":
        base = (settings.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
        r = httpx.post(f"{base}/embeddings", headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                       json={"model": settings.EMBEDDING_MODEL, "input": texts}, timeout=60)
        r.raise_for_status()
        v = np.asarray([d["embedding"] for d in r.json()["data"]])
        v = v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-12)
    else:
        v = _hasher().transform(texts).toarray()
    return v.astype("float32")
