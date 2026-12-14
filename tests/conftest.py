# this_file: tests/conftest.py
"""Shared fixtures: tiny images generated with Pillow, no network."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

RED = (200, 30, 30, 255)


def make_png(path: Path, size: tuple[int, int], color: tuple[int, int, int, int]) -> Path:
    """Write a solid RGBA PNG of `size` filled with `color`."""
    Image.new("RGBA", size, color).save(path)
    return path


def make_framed_png(path: Path, size: tuple[int, int], sides: dict[str, tuple[int, ...]]) -> Path:
    """Write a PNG with a 1px border whose per-side colour comes from `sides`."""
    img = Image.new("RGBA", size, (128, 128, 128, 255))
    w, h = size
    for x in range(w):
        img.putpixel((x, 0), sides["top"])
        img.putpixel((x, h - 1), sides["bottom"])
    for y in range(h):
        img.putpixel((0, y), sides["left"])
        img.putpixel((w - 1, y), sides["right"])
    img.save(path)
    return path


@pytest.fixture
def png(tmp_path: Path) -> Path:
    return make_png(tmp_path / "a.png", (40, 20), (255, 255, 255, 255))
