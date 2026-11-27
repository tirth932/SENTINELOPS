"""In-memory memory repository used by tests and as the policy sink interface."""

from __future__ import annotations

from typing import Any


class InMemoryMemoryRepository:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    async def save_many(self, drafts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        saved: list[dict[str, Any]] = []
        existing = {item["content_hash"] for item in self.items}
        for draft in drafts:
            if draft["content_hash"] in existing:
                continue
            if draft["type"] == "procedural" and draft["status"] != "approved":
                continue
            self.items.append(draft)
            existing.add(draft["content_hash"])
            saved.append(draft)
        return saved
