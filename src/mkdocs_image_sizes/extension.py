# this_file: src/mkdocs_image_sizes/extension.py
"""Python-Markdown extension: a Treeprocessor that rewrites every <img> it can measure."""

from __future__ import annotations

import os
import re
import time
import urllib.request
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit
from xml.etree.ElementTree import Element

from loguru import logger
from markdown import Extension, Markdown
from markdown.treeprocessors import Treeprocessor

from .cache import Cache
from .log import log
from .probe import SIDES, ImageInfo, ProbeError, probe_bytes, probe_file
from .rules import Decision, match_rules, parse_rules

Parents = dict[Element, Element]
USER_AGENT = "vexy-mkdocs-image-sizes"
DEFAULT_MAX_BYTES = 8 * 1024 * 1024
CHUNK = 64 * 1024
TREEPROCESSOR_PRIORITY = 5  # after inline (20) and attr_list (8)


class FetchError(OSError):
    """A download was refused or abandoned (scheme, size cap, deadline)."""


def fetch_bytes(url: str, timeout: float, max_bytes: int = DEFAULT_MAX_BYTES) -> bytes:
    """Download `url` (module-level so tests can replace it).

    `timeout` is the deadline for the whole download, not per socket operation.
    """
    if urlsplit(url).scheme not in ("http", "https"):
        raise FetchError(f"refusing non-http(s) URL {url}")
    deadline = time.monotonic() + timeout
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    chunks: list[bytes] = []
    total = 0
    with urllib.request.urlopen(request, timeout=timeout) as response:
        while chunk := response.read1(min(CHUNK, max_bytes + 1 - total)):
            chunks.append(chunk)
            total += len(chunk)
            if total > max_bytes:
                raise FetchError(f"{url} is larger than max_bytes={max_bytes}")
            if time.monotonic() > deadline:
                raise FetchError(f"{url} not finished within {timeout}s")
    return b"".join(chunks)


class ImageSizesExtension(Extension):
    """Measures images and applies rules; also usable standalone with `markdown.markdown`."""

    def __init__(
        self, base_dir: Path | str | None = None, cache: Cache | None = None, **kwargs: Any
    ) -> None:
        # base_dir and cache are plain attributes: Python-Markdown coerces config values
        # whose default is None to bool, which would destroy them.
        self.base_dir: Path | None = Path(base_dir) if base_dir else None
        self.cache: Cache = cache if cache is not None else Cache(None)
        self.config = {
            "rules": [[], "List of rule mappings"],
            "scale": [1.0, "Natural px per CSS px (2 for @2x images)"],
            "edges": [True, "Add edge classes"],
            "edge_class_prefix": ["edge-", "Prefix of edge classes"],
            "lazy": [True, "Add loading=lazy and decoding=async"],
            "remote": [True, "Measure http(s) images"],
            "timeout": [10, "Overall download deadline in seconds"],
            "max_bytes": [DEFAULT_MAX_BYTES, "Largest remote image accepted"],
            "retry_after": [86400, "Seconds before a failed download is retried"],
            "link_attributes": [{}, "Attribute templates for link: true wrappers"],
        }
        super().__init__(**kwargs)
        self.rules = parse_rules(self.getConfig("rules"))
        if self.getConfig("scale") <= 0:
            raise ValueError("scale must be greater than 0")
        _check_templates(self.getConfig("link_attributes"))

    def extendMarkdown(self, md: Markdown) -> None:
        md.treeprocessors.register(
            ImageSizesTreeprocessor(md, self), "image_sizes", TREEPROCESSOR_PRIORITY
        )

    def measure(self, src: str) -> ImageInfo | None:
        """Probe `src` (local file or URL) via the cache; None means 'leave it alone'."""
        parts = urlsplit(src)
        try:
            if parts.scheme in ("http", "https"):
                return self._measure_url(src) if self.getConfig("remote") else None
            if parts.scheme and parts.scheme != "data":
                log.warning("skipping image %s: only http(s) URLs are fetched", src)
                return None
            if parts.scheme or src.startswith("/") or not src or self.base_dir is None:
                return None
            return self._measure_file(unquote(parts.path))
        except (OSError, ProbeError, HTTPException) as exc:
            log.warning("skipping image %s: %s", src, exc)
            return None

    def _measure_file(self, rel: str) -> ImageInfo | None:
        assert self.base_dir is not None
        # Normalise lexically first so `..` follows the site's logical layout, then
        # resolve symlinks so the cache key is canonical.
        path = Path(os.path.normpath(self.base_dir / rel)).resolve()
        info = self.cache.get_file(path)
        if info is None or self._lacks_edges(info, path.name):
            info = probe_file(path, self.getConfig("edges"))
            self.cache.put_file(path, info)
        return info

    def _lacks_edges(self, info: ImageInfo, name: str) -> bool:
        """A cached raster measured with edges off must be re-probed once edges are wanted."""
        return (
            bool(self.getConfig("edges"))
            and info.edges is None
            and not name.lower().endswith(".svg")
        )

    def _measure_url(self, url: str) -> ImageInfo | None:
        info = self.cache.get_url(url)
        if info is not None and not self._lacks_edges(info, urlsplit(url).path):
            return info
        if self.cache.url_failed_recently(url, self.getConfig("retry_after")):
            logger.debug("not retrying failed download {}", url)
            return None
        try:
            data = fetch_bytes(url, self.getConfig("timeout"), self.getConfig("max_bytes"))
            info = probe_bytes(data, urlsplit(url).path, self.getConfig("edges"))
        except (OSError, ProbeError, HTTPException) as exc:
            self.cache.put_url_error(url, str(exc))
            raise
        self.cache.put_url(url, info)
        return info


class ImageSizesTreeprocessor(Treeprocessor):
    def __init__(self, md: Markdown, ext: ImageSizesExtension) -> None:
        super().__init__(md)
        self.ext = ext

    def run(self, root: Element) -> None:
        parents: Parents = {child: parent for parent in root.iter() for child in parent}
        for img in list(root.iter("img")):
            info = self.ext.measure(img.get("src", ""))
            if info is not None:
                self._rewrite(img, info, parents)

    def _rewrite(self, img: Element, info: ImageInfo, parents: Parents) -> None:
        cfg = self.ext.getConfig
        decision = match_rules(self.ext.rules, info, cfg("scale"))
        classes = list(decision.classes)
        self._set_attributes(img, info, classes + self._edge_classes(info))
        unit = img
        if decision.link and not _inside_link(img, parents):
            unit = self._wrap_link(img, info, parents)
        elif parents[img].tag == "a" and len(parents[img]) == 1 and not parents[img].text:
            unit = parents[img]
        if decision.mode == "figure":
            _to_figure(unit, img, decision, classes, parents)

    def _set_attributes(self, img: Element, info: ImageInfo, classes: list[str]) -> None:
        scale = self.ext.getConfig("scale")
        _set_size(img, round(info.width / scale), round(info.height / scale))
        if self.ext.getConfig("lazy"):
            img.attrib.setdefault("loading", "lazy")
            img.attrib.setdefault("decoding", "async")
        existing = img.get("class", "").split()
        merged = existing + [c for c in classes if c not in existing]
        if merged:
            img.set("class", " ".join(merged))

    def _edge_classes(self, info: ImageInfo) -> list[str]:
        if not self.ext.getConfig("edges") or info.edges is None:
            return []
        prefix = self.ext.getConfig("edge_class_prefix")
        classes = [f"{prefix}{side}-{info.edges[side]}" for side in SIDES]
        kinds = set(info.edges.values())
        return classes + ([f"{prefix}all-{kinds.pop()}"] if len(kinds) == 1 else [])

    def _wrap_link(self, img: Element, info: ImageInfo, parents: Parents) -> Element:
        src = img.get("src", "")
        fields = {"width": info.width, "height": info.height, "src": src}
        link = Element("a", {"href": src})
        for key, template in self.ext.getConfig("link_attributes").items():
            link.set(key, str(template).format(**fields))
        parent = parents[img]
        parent[list(parent).index(img)] = link
        link.tail, img.tail = img.tail, None
        link.append(img)
        parents[link], parents[img] = parent, link
        return link


def _check_templates(templates: dict[str, Any]) -> None:
    """Fail at config time on templates that cannot be formatted."""
    for key, template in templates.items():
        try:
            str(template).format(width=0, height=0, src="")
        except (KeyError, IndexError, ValueError) as exc:
            raise ValueError(
                f"link_attributes[{key!r}]: bad template {template!r} "
                f"(use only {{width}}, {{height}}, {{src}}; escape braces as {{{{ }}}}): {exc!r}"
            ) from exc


def _set_size(img: Element, width: int, height: int) -> None:
    """Fill width/height; if the author gave exactly one, derive the other by aspect ratio."""
    given_w, given_h = img.get("width"), img.get("height")
    if given_w and not given_h:  # author width alone: derive height only from plain pixels
        px = _plain_pixels(given_w)
        if px:
            img.set("height", str(max(1, round(px * height / width))))
        return
    if given_h and not given_w:
        px = _plain_pixels(given_h)
        if px:
            img.set("width", str(max(1, round(px * width / height))))
        return
    img.attrib.setdefault("width", str(width))
    img.attrib.setdefault("height", str(height))


def _plain_pixels(value: str) -> int:
    """The value as positive integer pixels ("120", "120px"), else 0."""
    m = re.fullmatch(r"\s*(\d+)(?:px)?\s*", value)
    return int(m.group(1)) if m else 0


def _inside_link(img: Element, parents: Parents) -> bool:
    node = parents.get(img)
    while node is not None:
        if node.tag == "a":
            return True
        node = parents.get(node)
    return False


def _to_figure(
    unit: Element, img: Element, decision: Decision, classes: list[str], parents: Parents
) -> None:
    """Replace a paragraph holding only `unit` with a <figure>; otherwise leave inline."""
    para = parents.get(unit)
    if para is None or para.tag != "p" or len(para) != 1:
        return
    if (para.text or "").strip() or (unit.tail or "").strip():
        return
    figure = Element("figure", {"class": " ".join(classes)} if classes else {})
    figure.append(unit)
    unit.tail = None
    caption = img.get("title") or (img.get("alt") if decision.caption == "alt" else None)
    if caption:
        figure.append(Element("figcaption"))
        figure[-1].text = caption
    grand = parents[para]
    grand[list(grand).index(para)] = figure
    figure.tail = para.tail
    parents[figure], parents[unit] = grand, figure


def makeExtension(**kwargs: Any) -> ImageSizesExtension:
    return ImageSizesExtension(**kwargs)
