# this_file: src/mkdocs_image_sizes/plugin.py
"""MkDocs / ProperDocs plugin wiring (ProperDocs aliases `mkdocs.*` imports)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from loguru import logger
from mkdocs.config import config_options as c
from mkdocs.config.base import Config
from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import PluginError
from mkdocs.plugins import BasePlugin
from mkdocs.structure.pages import Page

from .cache import Cache
from .extension import ImageSizesExtension


class ImageSizesConfig(Config):  # type: ignore[no-untyped-call]
    rules = c.Type(list, default=[])
    scale = c.Type((int, float), default=1.0)
    cache_file = c.Type(str, default=".cache/image-sizes.json")
    edges = c.Type(bool, default=True)
    edge_class_prefix = c.Type(str, default="edge-")
    lazy = c.Type(bool, default=True)
    remote = c.Type(bool, default=True)
    timeout = c.Type((int, float), default=10)
    max_bytes = c.Type(int, default=8 * 1024 * 1024)
    retry_after = c.Type((int, float), default=86400)
    link_attributes = c.Type(dict, default={})
    verbose = c.Type(bool, default=False)


class ImageSizesPlugin(BasePlugin[ImageSizesConfig]):  # type: ignore[no-untyped-call]
    _extension: ImageSizesExtension | None = None
    _cache: Cache | None = None
    _sink_id: int | None = None

    def on_config(self, config: MkDocsConfig) -> MkDocsConfig:
        self._setup_logging()
        opts = self.config
        config_dir = Path(config.config_file_path).parent
        self._cache = Cache(config_dir / opts.cache_file)
        try:
            self._extension = ImageSizesExtension(
                cache=self._cache,
                rules=opts.rules,
                scale=float(opts.scale),
                edges=opts.edges,
                edge_class_prefix=opts.edge_class_prefix,
                lazy=opts.lazy,
                remote=opts.remote,
                timeout=opts.timeout,
                max_bytes=opts.max_bytes,
                retry_after=opts.retry_after,
                link_attributes=opts.link_attributes,
            )
        except ValueError as exc:
            raise PluginError(f"image-sizes: {exc}") from exc
        config.markdown_extensions.append(self._extension)  # type: ignore[arg-type]
        return config

    def on_page_markdown(self, markdown: str, page: Page, **_: Any) -> str:
        if self._extension is not None:
            src = page.file.abs_src_path
            self._extension.base_dir = Path(src).parent if src else None
        return markdown

    def on_post_build(self, config: MkDocsConfig, **_: Any) -> None:  # noqa: ARG002
        if self._cache is not None:
            self._cache.save()
        if self._sink_id is not None:
            logger.remove(self._sink_id)
            self._sink_id = None

    def _setup_logging(self) -> None:
        """Debug output only (warnings go through stdlib logging); remove just our own sink."""
        if self._sink_id is not None:
            logger.remove(self._sink_id)
            self._sink_id = None
        logger.enable("mkdocs_image_sizes")
        if self.config.verbose:
            self._sink_id = logger.add(
                sys.stderr, level="DEBUG", filter="mkdocs_image_sizes", format="{level}: {message}"
            )
