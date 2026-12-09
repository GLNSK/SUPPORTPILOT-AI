"""Embedding generation abstraction with deterministic local n-gram vectorization and cosine search."""

import hashlib
import math
import re
from typing import Sequence

import numpy as np

EMBEDDING_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize_for_embedding(text: str) -> list[str]:
    words = _TOKEN_RE.findall(text.lower())
    tokens: list[str] = []
    for w in words:
        tokens.append(w)
        if len(w) >= 4:
            for i in range(len(w) - 2):
                tokens.append(f"3g:{w[i:i+3]}")
    return tokens


def generate_embedding(text: str) -> list[float]:
    """Generate a normalized 384-dim embedding vector.

    Uses signed feature hashing over word and character 3-gram tokens so
    local development, CI, and offline tests run deterministically with zero
    external model downloads while preserving semantic term overlap.
    """
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    tokens = tokenize_for_embedding(text)
    if not tokens:
        return vec.tolist()

    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.5 if not tok.startswith("3g:") else 0.5
        vec[idx] += sign * weight

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return [round(float(x), 6) for x in vec.tolist()]


def generate_embeddings_batch(texts: Sequence[str]) -> list[list[float]]:
    return [generate_embedding(t) for t in texts]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    sim = float(np.dot(a, b) / denom)
    return max(0.0, min(1.0, sim)) if math.isfinite(sim) else 0.0
