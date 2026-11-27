"""Embeddings. Hash vectors are deterministic and not semantic. fastembed is optional."""

from __future__ import annotations

import hashlib
import math


class HashEmbedding:
    """Stable 384-d vector for tests and offline mode. Keyword search does the real matching."""

    dimensions = 384

    def embed(self, text: str) -> list[float]:
        seed = hashlib.sha256(text.encode("utf-8")).digest()
        values: list[float] = []
        while len(values) < self.dimensions:
            seed = hashlib.sha256(seed).digest()
            values.extend((byte / 127.5) - 1 for byte in seed)
        values = values[: self.dimensions]
        norm = math.sqrt(sum(value * value for value in values)) or 1.0
        return [value / norm for value in values]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(text) for text in texts]


class FastEmbedEmbedding:
    dimensions = 384

    def __init__(self) -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")

    def embed(self, text: str) -> list[float]:
        return [float(value) for value in next(iter(self._model.embed([text])))]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [[float(value) for value in vector] for vector in self._model.embed(texts)]


def build_embedder(backend: str):
    if backend == "fastembed":
        try:
            return FastEmbedEmbedding()
        except Exception:
            return HashEmbedding()
    return HashEmbedding()
