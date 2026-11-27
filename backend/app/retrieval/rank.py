"""Rank fusion and lexical overlap."""

from __future__ import annotations


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for index, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + index + 1)
    return sorted(scores, key=lambda item: scores[item], reverse=True)


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=False))
