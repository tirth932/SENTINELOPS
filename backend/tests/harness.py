"""Test wrapper. Drops timing fields the workflow tests do not need."""

from app.evaluation.execute import paused
from app.evaluation.execute import run_scenario as _run_scenario


async def run_scenario(*args, **kwargs):
    snapshot, registry, store, memory, _interrupted, _elapsed = await _run_scenario(*args, **kwargs)
    return snapshot, registry, store, memory


__all__ = ["paused", "run_scenario"]
