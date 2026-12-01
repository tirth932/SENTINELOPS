"""Factual stability under evidence transformations."""

from __future__ import annotations

from scenarios.catalog import by_id
from scenarios.materialize import leak_markers
from scenarios.offline import analyze_scenario
from scenarios.transforms import EXPECT_CHANGE, TRANSFORMS


def test_every_transform_is_present():
    assert len(TRANSFORMS) >= 15


def test_transforms_do_not_invent_the_answer():
    scenario = by_id("pool-exhaustion")
    markers = [item.lower() for item in leak_markers(scenario)]
    for name, transform in TRANSFORMS.items():
        rendered = "\n".join(transform(dict(scenario["files"])).values()).lower()
        assert not any(marker in rendered for marker in markers), name


def test_stable_transforms_keep_the_factual_result():
    scenario = by_id("redis-outage")
    base, _evidence = analyze_scenario(scenario)
    assert base is not None
    for name, transform in TRANSFORMS.items():
        if name in EXPECT_CHANGE:
            continue
        changed = dict(scenario)
        changed["files"] = transform(dict(scenario["files"]))
        analysis, _evidence = analyze_scenario(changed)
        assert analysis is not None, name
        assert analysis["leading_category"] == base["leading_category"], name
        assert analysis["decision"] == base["decision"], name


def test_removing_or_contradicting_evidence_changes_the_result():
    scenario = by_id("pool-exhaustion")
    base, _evidence = analyze_scenario(scenario)
    assert base is not None
    for name in EXPECT_CHANGE:
        changed = dict(scenario)
        changed["files"] = TRANSFORMS[name](dict(scenario["files"]))
        analysis, _evidence = analyze_scenario(changed)
        leading = None if analysis is None else analysis["leading_category"]
        decision = "insufficient" if analysis is None else analysis["decision"]
        assert leading != base["leading_category"] or decision != base["decision"], name
