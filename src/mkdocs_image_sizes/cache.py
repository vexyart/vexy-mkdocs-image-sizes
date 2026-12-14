# this_file: src/mkdocs_image_sizes/cache.py
"""One JSON file of probe results: loaded once, written once, and only if something changed."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from loguru import logger

from .log import log
from .probe import SIDES, ImageInfo

CACHE_VERSION = 1


class Cache:
    """Local files are keyed by resolved path and valid while mtime+size match; URLs are forever."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self._entries: dict[str, dict[str, Any]] = self._load()
        self._dirty = False

    def _load(self) -> dict[str, dict[str, Any]]:
        if self.path is None or not self.path.exists():
            logger.debug("no image-size cache at {}; starting empty", self.path)
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data["version"] != CACHE_VERSION or not isinstance(data["entries"], dict):
                raise ValueError("unexpected cache layout")
            return dict(data["entries"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            log.warning("ignoring unreadable image-size cache %s: %s", self.path, exc)
            return {}

    def get_file(self, path: Path) -> ImageInfo | None:
        entry = self._entries.get(str(path))
        stat = _stat(path)
        if entry is None or stat is None:
            return None
        if (entry.get("mtime_ns"), entry.get("size")) != stat:
            return None
        return _decode(entry)

    def put_file(self, path: Path, info: ImageInfo) -> None:
        stat = _stat(path)
        if stat is not None:
            self._put(str(path), info, {"mtime_ns": stat[0], "size": stat[1]})

    def get_url(self, url: str) -> ImageInfo | None:
        entry = self._entries.get(url)
        return _decode(entry) if entry else None

    def put_url(self, url: str, info: ImageInfo) -> None:
        self._put(url, info, {})

    def put_url_error(self, url: str, message: str) -> None:
        """Remember a failed download so it is not retried until `retry_after` passes."""
        self._entries[url] = {"error": message, "failed_at": time.time()}
        self._dirty = True

    def url_failed_recently(self, url: str, retry_after: float) -> bool:
        entry = self._entries.get(url)
        failed_at = entry.get("failed_at") if entry else None
        if not isinstance(failed_at, int | float) or "error" not in entry:  # type: ignore[operator]
            return False
        return time.time() - failed_at < retry_after

    def _put(self, key: str, info: ImageInfo, extra: dict[str, int]) -> None:
        self._entries[key] = {
            **extra,
            "width": info.width,
            "height": info.height,
            "edges": info.edges,
        }
        self._dirty = True

    def save(self) -> None:
        """Write the cache iff an entry was added or replaced since loading."""
        if not self._dirty or self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"version": CACHE_VERSION, "entries": self._entries}, indent=1)
        # Unique temp file in the same directory: concurrent builds never share one.
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=self.path.parent, suffix=".tmp", delete=False
        ) as fh:
            fh.write(payload)
        os.replace(fh.name, self.path)
        self._dirty = False


def _stat(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


EDGE_KINDS = frozenset({"transparent", "light", "dark"})


def _decode(entry: dict[str, Any]) -> ImageInfo | None:
    """Rebuild an ImageInfo; anything malformed is a cache miss, never an error."""
    width, height, edges = entry.get("width"), entry.get("height"), entry.get("edges")
    if not (_is_int(width) and _is_int(height)):
        return None
    assert isinstance(width, int) and isinstance(height, int)
    if edges is not None and not _valid_edges(edges):
        return None
    return ImageInfo(width, height, edges)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_edges(edges: Any) -> bool:
    return (
        isinstance(edges, dict)
        and set(edges) == set(SIDES)
        and all(kind in EDGE_KINDS for kind in edges.values())
    )
