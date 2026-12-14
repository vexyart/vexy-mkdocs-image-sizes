# this_file: tests/test_rules.py
from __future__ import annotations

import pytest

from mkdocs_image_sizes.probe import ImageInfo
from mkdocs_image_sizes.rules import match_rules, parse_rules


def decide(rules: list[dict], w: int, h: int, scale: float = 1.0):
    return match_rules(parse_rules(rules), ImageInfo(w, h, None), scale)


@pytest.mark.parametrize(
    ("cond", "w", "h", "hit"),
    [
        ({"min_width": 100}, 100, 50, True),
        ({"min_width": 100}, 99, 50, False),
        ({"max_width": 100}, 100, 50, True),
        ({"max_width": 100}, 101, 50, False),
        ({"min_height": 50}, 10, 50, True),
        ({"min_height": 50}, 10, 49, False),
        ({"max_height": 50}, 10, 50, True),
        ({"max_height": 50}, 10, 51, False),
        ({"min_aspect": 2}, 100, 50, True),
        ({"min_aspect": 2}, 99, 50, False),
        ({"max_aspect": 0.5}, 50, 100, True),
        ({"max_aspect": 0.5}, 51, 100, False),
    ],
)
def test_match_rules_when_condition_then_inclusive_bound(cond, w, h, hit) -> None:
    assert bool(decide([{**cond, "classes": "x"}], w, h).classes) is hit


def test_match_rules_when_scale_two_then_compares_css_px() -> None:
    rules = [{"min_width": 700, "classes": "wide"}]
    assert decide(rules, 1400, 800, scale=2).classes == ("wide",)
    assert decide(rules, 1398, 800, scale=2).classes == ()


def test_match_rules_when_all_conditions_required_then_partial_match_fails() -> None:
    rules = [{"min_width": 100, "max_height": 10, "classes": "x"}]
    assert decide(rules, 200, 50).classes == ()


def test_match_rules_when_several_match_then_classes_accumulate_in_order() -> None:
    rules = [{"classes": "a b"}, {"min_width": 1, "classes": ["c"]}]
    assert decide(rules, 10, 10).classes == ("a", "b", "c")


def test_match_rules_when_several_set_mode_then_last_wins() -> None:
    rules = [
        {"classes": "a", "mode": "figure", "link": True, "caption": "alt"},
        {"classes": "b", "mode": "img"},
    ]
    d = decide(rules, 10, 10)
    assert (d.mode, d.link, d.caption) == ("img", True, "alt")


def test_match_rules_when_no_rule_matches_then_defaults() -> None:
    d = decide([], 10, 10)
    assert (d.classes, d.mode, d.link, d.caption) == ((), "img", False, "title")


@pytest.mark.parametrize(
    "bad",
    [
        {"min_widht": 1},
        {"min_width": "100"},
        {"min_width": True},
        {"mode": "carousel"},
        {"link": "yes"},
        {"caption": "x"},
        {"classes": 5},
        {"classes": [1]},
    ],
)
def test_parse_rules_when_bad_config_then_raises(bad) -> None:
    with pytest.raises(ValueError, match="rule"):
        parse_rules([bad])


def test_parse_rules_when_rule_not_mapping_then_raises() -> None:
    with pytest.raises(ValueError, match="rule"):
        parse_rules(["nope"])  # type: ignore[list-item]


@pytest.mark.parametrize(
    "cond",
    [
        {"min_width": float("nan")},
        {"max_width": float("inf")},
        {"min_height": -1},
        {"min_width": 200, "max_width": 100},
        {"min_aspect": 2, "max_aspect": 1},
    ],
)
def test_parse_rules_when_bound_invalid_then_raises(cond: dict) -> None:
    with pytest.raises(ValueError, match="rule #1"):
        parse_rules([cond])
