# this_file: src/mkdocs_image_sizes/probe.py
"""Measure an image: natural size, plus the kind of each outermost edge line."""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as ET
from PIL import Image

from .log import log

SIDES = ("top", "right", "bottom", "left")
EDGE_SAMPLES = 256  # max pixels sampled per edge line
ALPHA_CUTOFF = 128  # alpha below this counts as transparent
LUMA_CUTOFF = 128  # luminance at or above this counts as light
CSS_DPI = 96
_UNIT_TO_PX = {
    "": 1.0,
    "px": 1.0,
    "pt": CSS_DPI / 72,
    "pc": CSS_DPI / 6,
    "in": float(CSS_DPI),
    "cm": CSS_DPI / 2.54,
    "mm": CSS_DPI / 25.4,
}
_LENGTH = re.compile(r"^\s*([0-9]*\.?[0-9]+(?:[eE][+-]?[0-9]+)?)\s*([a-zA-Z%]*)\s*$")


class ProbeError(ValueError):
    """The data is not an image we can measure."""


@dataclass(frozen=True)
class ImageInfo:
    """Natural pixel size and, for rasters, the edge kind per side (None for SVG)."""

    width: int
    height: int
    edges: dict[str, str] | None = None


def probe_file(path: Path, edges: bool = True) -> ImageInfo:
    """Measure the image at `path`; `edges=False` skips edge sampling."""
    with path.open("rb") as fh:
        return probe_bytes(fh.read(), path.name, edges)


def probe_bytes(data: bytes, name: str, edges: bool = True) -> ImageInfo:
    """Measure image `data`; `name` only hints at the format (".svg")."""
    if name.lower().endswith(".svg") or b"<svg" in data[:2048]:
        return _probe_svg(data)
    return _probe_raster(data, edges)


def _probe_raster(data: bytes, edges: bool) -> ImageInfo:
    try:
        with Image.open(io.BytesIO(data)) as im:
            width, height = im.size
            return ImageInfo(width, height, _edges(im) if edges else None)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ProbeError(f"cannot read raster image: {exc}") from exc


def _edges(im: Image.Image) -> dict[str, str] | None:
    try:
        im.draft("RGB", (EDGE_SAMPLES, EDGE_SAMPLES))  # JPEG: decode downscaled
        rgba = im.convert("RGBA")
    except (OSError, ValueError) as exc:
        log.warning("edge detection failed: %s", exc)
        return None
    w, h = rgba.size
    boxes = {
        "top": (0, 0, w, 1),
        "right": (w - 1, 0, w, h),
        "bottom": (0, h - 1, w, h),
        "left": (0, 0, 1, h),
    }
    return {side: _classify(rgba.crop(box).tobytes()) for side, box in boxes.items()}


def _classify(rgba: bytes) -> str:
    """Majority kind over a line of RGBA pixels, sampled to at most EDGE_SAMPLES."""
    count = len(rgba) // 4
    step = max(1, count // EDGE_SAMPLES)
    kinds = Counter(_pixel_kind(*rgba[i * 4 : i * 4 + 4]) for i in range(0, count, step))
    return kinds.most_common(1)[0][0]


def _pixel_kind(r: int, g: int, b: int, a: int) -> str:
    if a < ALPHA_CUTOFF:
        return "transparent"
    return "light" if 0.2126 * r + 0.7152 * g + 0.0722 * b >= LUMA_CUTOFF else "dark"


def _probe_svg(data: bytes) -> ImageInfo:
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, DefusedXmlException) as exc:
        raise ProbeError(f"invalid SVG: {exc}") from exc
    if not root.tag.endswith("svg"):
        raise ProbeError("not an <svg> document")
    size = _svg_length(root.get("width")), _svg_length(root.get("height"))
    dims = size if None not in size else _svg_viewbox(root.get("viewBox"))
    if dims is None or None in dims:
        raise ProbeError("SVG has neither usable width/height nor viewBox")
    return ImageInfo(max(1, round(dims[0])), max(1, round(dims[1])), None)  # type: ignore[arg-type]


def _svg_length(value: str | None) -> float | None:
    m = _LENGTH.match(value or "")
    factor = _UNIT_TO_PX.get(m.group(2).lower()) if m else None
    return float(m.group(1)) * factor if m and factor else None


def _svg_viewbox(value: str | None) -> tuple[float, float] | None:
    try:
        parts = [float(p) for p in re.split(r"[\s,]+", (value or "").strip())]
    except ValueError:
        return None
    return (parts[2], parts[3]) if len(parts) == 4 and parts[2] > 0 and parts[3] > 0 else None
