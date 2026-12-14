# this_file: src/mkdocs_image_sizes/rules.py
"""Size rules: parse the `rules` config once, then match images against it."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .probe import ImageInfo

CONDITIONS = ("min_width", "max_width", "min_height", "max_height", "min_aspect", "max_aspect")
MODES = ("img", "figure")
CAPTIONS = ("title", "alt")
_ALLOWED = {"name", "classes", "mode", "link", "caption", *CONDITIONS}


@dataclass(frozen=True)
class Rule:
    conditions: tuple[tuple[str, float], ...] = ()
    classes: tuple[str, ...] = ()
    mode: str | None = None
    link: bool | None = None
    caption: str | None = None

    def matches(self, width: float, height: float) -> bool:
        """All conditions hold; sizes are CSS px, aspect = width / height."""
        values = {"width": width, "height": height, "aspect": width / height if height else 0.0}
        for key, bound in self.conditions:
            kind, _, axis = key.partition("_")
            if (values[axis] < bound) if kind == "min" else (values[axis] > bound):
                return False
        return True


@dataclass(frozen=True)
class Decision:
    classes: tuple[str, ...] = ()
    mode: str = "img"
    link: bool = False
    caption: str = "title"


def parse_rules(raw: Sequence[Mapping[str, Any]]) -> tuple[Rule, ...]:
    """Parse and validate rule dicts; raise ValueError naming the offending rule."""
    return tuple(_parse_rule(i, item) for i, item in enumerate(raw, 1))


def _parse_rule(index: int, item: Any) -> Rule:
    where = f"rule #{index}"
    if not isinstance(item, Mapping):
        raise ValueError(f"{where}: expected a mapping, got {type(item).__name__}")
    unknown = set(item) - _ALLOWED
    if unknown:
        raise ValueError(f"{where}: unknown keys {sorted(unknown)}; allowed: {sorted(_ALLOWED)}")
    conditions = tuple((k, _number(where, k, item[k])) for k in CONDITIONS if k in item)
    _check_ranges(where, dict(conditions))
    return Rule(
        conditions=conditions,
        classes=_classes(where, item.get("classes", ())),
        mode=_choice(where, "mode", item.get("mode"), MODES),
        link=_boolean(where, item.get("link")),
        caption=_choice(where, "caption", item.get("caption"), CAPTIONS),
    )


def _number(where: str, key: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{where}: {key} must be a number, got {value!r}")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"{where}: {key} must be a finite number >= 0, got {value!r}")
    return float(value)


def _check_ranges(where: str, bounds: dict[str, float]) -> None:
    for axis in ("width", "height", "aspect"):
        low, high = bounds.get(f"min_{axis}"), bounds.get(f"max_{axis}")
        if low is not None and high is not None and low > high:
            raise ValueError(f"{where}: min_{axis} ({low}) is greater than max_{axis} ({high})")


def _classes(where: str, value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        return tuple(value.split())
    if isinstance(value, list | tuple) and all(isinstance(c, str) for c in value):
        return tuple(value)
    raise ValueError(f"{where}: classes must be a string or list of strings, got {value!r}")


def _choice(where: str, key: str, value: Any, allowed: tuple[str, ...]) -> str | None:
    if value is None:
        return None
    if value not in allowed:
        raise ValueError(f"{where}: {key} must be one of {allowed}, got {value!r}")
    return str(value)


def _boolean(where: str, value: Any) -> bool | None:
    if value is not None and not isinstance(value, bool):
        raise ValueError(f"{where}: link must be true or false, got {value!r}")
    return value


def match_rules(rules: Sequence[Rule], info: ImageInfo, scale: float) -> Decision:
    """Accumulate classes of all matching rules; mode/link/caption: last setter wins."""
    width, height = info.width / scale, info.height / scale
    decision = Decision()
    for rule in rules:
        if not rule.matches(width, height):
            continue
        decision = Decision(
            classes=decision.classes + rule.classes,
            mode=rule.mode or decision.mode,
            link=decision.link if rule.link is None else rule.link,
            caption=rule.caption or decision.caption,
        )
    return decision
