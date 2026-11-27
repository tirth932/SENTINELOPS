"""Hybrid ranking used by the in-memory path and mirrored by the SQL path."""

from __future__ import annotations

from app.retrieval.embeddings import HashEmbedding
from app.retrieval.rank import cosine


def hybrid_rank(docs: list[dict], query: str, embedder: HashEmbedding | None = None) -> list[dict]:
    embedder = embedder or HashEmbedding()
    query_vector = embedder.embed(query)
    query_tokens = {token for token in query.lower().split() if token}
    scored: list[tuple[float, dict]] = []
    for doc in docs:
        text = doc.get("text") or doc.get("content") or ""
        tokens = set(text.lower().split())
        overlap = len(query_tokens & tokens) / (len(query_tokens) or 1)
        similarity = cosine(query_vector, embedder.embed(text))
        scored.append((0.75 * overlap + 0.25 * similarity, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [doc for _, doc in scored]


def chunk_text(text: str, size: int = 800, overlap: int = 100) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + size)
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = max(end - overlap, start + 1)
    return chunks
