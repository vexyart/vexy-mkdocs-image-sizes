# this_file: tests/test_plugin.py
"""Real minimal builds. Uses `mkdocs build` (properdocs is checked separately via uvx)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import make_png
from loguru import logger
from mkdocs.config.defaults import MkDocsConfig
from mkdocs.exceptions import PluginError

from mkdocs_image_sizes.plugin import ImageSizesPlugin

WHITE = (255, 255, 255, 255)

CONFIG = """\
site_name: t
plugins:
  - image-sizes:
      scale: 2
      rules:
        - {{classes: img-wide, min_width: 100, mode: figure, link: true}}
      link_attributes: {{class: lightbox, data-pswp-width: "{{width}}"}}
"""


def build(root: Path) -> str:
    docs = root / "docs"
    docs.mkdir()
    make_png(docs / "a.png", (400, 200), WHITE)
    (docs / "index.md").write_text('# Hi\n\n![alt](a.png "Cap")\n\nplain ![i](a.png) inline\n')
    (root / "mkdocs.yml").write_text(CONFIG.format())
    proc = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "-q", "-f", str(root / "mkdocs.yml")],
        capture_output=True,
        text=True,
        cwd=root,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return (root / "site" / "index.html").read_text()


def test_plugin_when_built_then_html_rewritten_and_cache_saved(tmp_path: Path) -> None:
    html = build(tmp_path)
    assert '<figure class="img-wide">' in html
    assert 'width="200"' in html and 'height="100"' in html
    assert 'class="lightbox"' in html and 'data-pswp-width="400"' in html
    assert "<figcaption>Cap</figcaption>" in html
    cache = json.loads((tmp_path / ".cache" / "image-sizes.json").read_text())
    assert len(cache["entries"]) == 1


def test_plugin_when_built_twice_then_second_build_uses_cache(tmp_path: Path) -> None:
    build(tmp_path)
    cache_file = tmp_path / ".cache" / "image-sizes.json"
    first = cache_file.stat().st_mtime_ns
    shutil.rmtree(tmp_path / "site")
    proc = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "-q", "-f", str(tmp_path / "mkdocs.yml")],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert cache_file.stat().st_mtime_ns == first, "cache must not be rewritten when unchanged"


def test_plugin_when_configured_then_other_loguru_sinks_survive(tmp_path: Path) -> None:

    seen: list[str] = []
    sink_id = logger.add(seen.append, level="DEBUG")
    try:
        plugin = ImageSizesPlugin()
        plugin.load_config({"verbose": True})
        cfg = MkDocsConfig(config_file_path=str(tmp_path / "mkdocs.yml"))
        plugin.on_config(cfg)
        logger.info("still here")
        assert any("still here" in m for m in seen)
    finally:
        logger.remove(sink_id)
        plugin.on_post_build(cfg)


def test_plugin_when_link_template_invalid_then_plugin_error(tmp_path: Path) -> None:

    plugin = ImageSizesPlugin()
    plugin.load_config({"link_attributes": {"x": "{nope}"}})
    cfg = MkDocsConfig(config_file_path=str(tmp_path / "mkdocs.yml"))
    with pytest.raises(PluginError):
        plugin.on_config(cfg)


def test_plugin_when_page_has_no_abs_src_path_then_relative_images_skipped(
    tmp_path: Path,
) -> None:
    plugin = ImageSizesPlugin()
    plugin.load_config({})
    cfg = MkDocsConfig(config_file_path=str(tmp_path / "mkdocs.yml"))
    plugin.on_config(cfg)
    assert plugin._extension is not None
    plugin._extension.base_dir = tmp_path
    page = SimpleNamespace(file=SimpleNamespace(abs_src_path=None))
    plugin.on_page_markdown("x", page, config=cfg, files=None)  # type: ignore[arg-type]
    assert plugin._extension.base_dir is None
