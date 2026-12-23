"""Gemini embeddings and similarity reranking, with a local word-hash fallback when no key is set."""

from functools import lru_cache
import hashlib
import re

import httpx
import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

EMBEDDING_DIM = 768
GEMINI_EMBED_MODEL = "gemini-embedding-001"
GEMINI_EMBED_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_EMBED_MODEL}:batchEmbedContents"
)
BATCH_SIZE = 100


def _hashed_ngram_embedding(text: str, dim: int = EMBEDDING_DIM) -> np.ndarray:
    """Deterministic lexical projection (no meaning, only shared words)."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9₹$]+", text.lower())
    if not tokens:
        return vec
    bigrams = [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
    for weight, features in ((1.0, tokens), (1.3, bigrams)):
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += weight * sign
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


class EmbeddingService:
    """Uses the Gemini API when GOOGLE_API_KEY is set; otherwise local word hashing."""

    def __init__(self):
        self.api_key = get_settings().google_api_key
        if not self.api_key:
            logger.warning("GOOGLE_API_KEY not set; using word-hash embeddings (not semantic).")

    def _gemini_embed(self, texts: list[str], task_type: str) -> np.ndarray:
        vectors: list[list[float]] = []
        with httpx.Client(timeout=30) as client:
            for start in range(0, len(texts), BATCH_SIZE):
                body = {
                    "requests": [
                        {
                            "model": f"models/{GEMINI_EMBED_MODEL}",
                            "content": {"parts": [{"text": t}]},
                            "taskType": task_type,
                            "outputDimensionality": EMBEDDING_DIM,
                        }
                        for t in texts[start : start + BATCH_SIZE]
                    ]
                }
                # Errors are raised on purpose: hashed vectors must never mix with Gemini vectors.
                response = client.post(
                    GEMINI_EMBED_URL, headers={"x-goog-api-key": self.api_key}, json=body
                )
                response.raise_for_status()
                vectors.extend(item["values"] for item in response.json()["embeddings"])

        arr = np.asarray(vectors, dtype=np.float32)
        # Shortened Gemini vectors are not unit length, and the FAISS index uses inner product.
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        return arr / np.where(norms == 0, 1, norms)

    def embed_texts(self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> np.ndarray:
        if not texts:
            return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)
        if self.api_key:
            return self._gemini_embed(texts, task_type)
        return np.vstack([_hashed_ngram_embedding(t) for t in texts]).astype(np.float32)

    def rerank(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        if self.api_key:
            q_vec = self._gemini_embed([query], "RETRIEVAL_QUERY")[0]
            p_vecs = self._gemini_embed(passages, "RETRIEVAL_DOCUMENT")
            return [float(max(0.0, min(1.0, score))) for score in p_vecs @ q_vec]

        q_tokens = set(re.findall(r"[a-z0-9₹$]+", query.lower()))
        q_lower = query.lower()
        scores: list[float] = []
        for p in passages:
            p_lower = p.lower()
            p_tokens = set(re.findall(r"[a-z0-9₹$]+", p_lower))
            overlap = len(q_tokens & p_tokens) / max(1, len(q_tokens))
            phrase_bonus = 0.2 if any(w in p_lower for w in q_lower.split() if len(w) > 4) else 0.0
            scores.append(round(min(0.99, overlap * 0.8 + phrase_bonus), 4))
        return scores


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
