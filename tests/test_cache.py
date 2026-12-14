# this_file: tests/test_cache.py
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from mkdocs_image_sizes.cache import Cache
from mkdocs_image_sizes.probe import ImageInfo

INFO = ImageInfo(30, 10, {"top": "light", "right": "dark", "bottom": "light", "left": "dark"})


def test_cache_when_file_unchanged_then_hit_after_reload(tmp_path: Path) -> None:
    img = tmp_path / "i.png"
    img.write_bytes(b"abc")
    cache = Cache(tmp_path / "c.json")
    cache.put_file(img, INFO)
    cache.save()
    assert Cache(tmp_path / "c.json").get_file(img) == INFO


def test_cache_when_mtime_changes_then_miss(tmp_path: Path) -> None:
    img = tmp_path / "i.png"
    img.write_bytes(b"abc")
    cache = Cache(tmp_path / "c.json")
    cache.put_file(img, INFO)
    os.utime(img, ns=(1, 1))
    assert cache.get_file(img) is None


def test_cache_when_size_changes_then_miss(tmp_path: Path) -> None:
    img = tmp_path / "i.png"
    img.write_bytes(b"abc")
    cache = Cache(tmp_path / "c.json")
    cache.put_file(img, INFO)
    stat = img.stat()
    img.write_bytes(b"abcd")
    os.utime(img, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert cache.get_file(img) is None


def test_cache_when_url_stored_then_hit_without_stat(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "c.json")
    cache.put_url("https://x.test/a.png", INFO)
    cache.save()
    assert Cache(tmp_path / "c.json").get_url("https://x.test/a.png") == INFO


def test_cache_when_corrupt_file_then_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text("{not json")
    cache = Cache(path)
    assert cache.get_url("https://x.test/a.png") is None


def test_cache_when_nothing_changed_then_save_does_not_write(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "c.json"
    Cache(path).save()
    assert not path.exists()


def test_cache_when_no_path_then_works_in_memory() -> None:
    cache = Cache(None)
    cache.put_url("u", INFO)
    cache.save()
    assert cache.get_url("u") == INFO


@pytest.mark.parametrize(
    "edges",
    [
        {"top": "light"},
        {"top": "x", "right": "light", "bottom": "light", "left": "light"},
        "light",
        {"top": "light", "right": "light", "bottom": "light", "left": "light", "extra": "dark"},
    ],
)
def test_cache_when_entry_edges_malformed_then_miss(tmp_path: Path, edges: object) -> None:
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    st = f.stat()
    entry = {
        "mtime_ns": st.st_mtime_ns,
        "size": st.st_size,
        "width": 1,
        "height": 1,
        "edges": edges,
    }
    cache_file = tmp_path / "c.json"
    cache_file.write_text(json.dumps({"version": 1, "entries": {str(f): entry}}))
    assert Cache(cache_file).get_file(f) is None


def test_cache_when_entry_dimensions_not_int_then_miss(tmp_path: Path) -> None:
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    st = f.stat()
    entry = {
        "mtime_ns": st.st_mtime_ns,
        "size": st.st_size,
        "width": "1",
        "height": 1,
        "edges": None,
    }
    cache_file = tmp_path / "c.json"
    cache_file.write_text(json.dumps({"version": 1, "entries": {str(f): entry}}))
    assert Cache(cache_file).get_file(f) is None


def test_cache_when_corrupt_then_warns_via_stdlib_logging(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    cache_file = tmp_path / "c.json"
    cache_file.write_text("{nope")
    with caplog.at_level("WARNING", logger="mkdocs.plugins.image-sizes"):
        Cache(cache_file)
    assert any("unreadable" in r.getMessage() for r in caplog.records)


def test_cache_save_when_called_then_uses_unique_temp_and_leaves_none_behind(
    tmp_path: Path,
) -> None:
    cache = Cache(tmp_path / "sub" / "c.json")
    cache.put_url("https://x.test/a.png", INFO)
    cache.save()
    assert sorted(p.name for p in (tmp_path / "sub").iterdir()) == ["c.json"]
    assert not (tmp_path / "sub" / "c.tmp").exists()


def test_cache_save_when_stale_fixed_tmp_exists_then_untouched(tmp_path: Path) -> None:
    (tmp_path / "c.tmp").write_text("other build")
    cache = Cache(tmp_path / "c.json")
    cache.put_url("https://x.test/a.png", INFO)
    cache.save()
    assert (tmp_path / "c.tmp").read_text() == "other build"
