# this_file: tests/test_probe.py
from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_framed_png, make_png

from mkdocs_image_sizes import probe
from mkdocs_image_sizes.probe import ImageInfo, ProbeError, probe_bytes, probe_file

WHITE = (255, 255, 255, 255)
BLACK = (0, 0, 0, 255)
CLEAR = (0, 0, 0, 0)


def test_probe_file_when_opaque_light_png_then_all_light(tmp_path: Path) -> None:
    info = probe_file(make_png(tmp_path / "l.png", (30, 10), WHITE))
    assert (info.width, info.height) == (30, 10)
    assert info.edges == dict.fromkeys(("top", "right", "bottom", "left"), "light")


def test_probe_file_when_opaque_dark_png_then_all_dark(tmp_path: Path) -> None:
    info = probe_file(make_png(tmp_path / "d.png", (30, 10), BLACK))
    assert info.edges is not None and set(info.edges.values()) == {"dark"}


def test_probe_file_when_transparent_png_then_all_transparent(tmp_path: Path) -> None:
    info = probe_file(make_png(tmp_path / "t.png", (30, 10), CLEAR))
    assert info.edges is not None and set(info.edges.values()) == {"transparent"}


def test_probe_file_when_sides_differ_then_per_side_kinds(tmp_path: Path) -> None:
    sides = {"top": WHITE, "right": BLACK, "bottom": CLEAR, "left": WHITE}
    info = probe_file(make_framed_png(tmp_path / "m.png", (40, 30), sides))
    assert info.edges == {
        "top": "light",
        "right": "dark",
        "bottom": "transparent",
        "left": "light",
    }


def test_probe_file_when_1px_wide_png_then_does_not_crash(tmp_path: Path) -> None:
    info = probe_file(make_png(tmp_path / "w.png", (1, 5), WHITE))
    assert (info.width, info.height) == (1, 5)


def test_probe_file_when_svg_has_width_height_then_uses_them(tmp_path: Path) -> None:
    svg = tmp_path / "a.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="120px" height="60"/>')
    assert probe_file(svg) == ImageInfo(120, 60, None)


def test_probe_file_when_svg_width_in_inches_then_converts_at_96dpi(tmp_path: Path) -> None:
    svg = tmp_path / "in.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="1in" height="0.5in"/>')
    assert probe_file(svg) == ImageInfo(96, 48, None)


def test_probe_file_when_svg_viewbox_only_with_floats_then_rounds(tmp_path: Path) -> None:
    svg = tmp_path / "v.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100.5 40.4"/>')
    assert probe_file(svg) == ImageInfo(100, 40, None)


def test_probe_file_when_svg_has_no_size_then_raises(tmp_path: Path) -> None:
    svg = tmp_path / "n.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    with pytest.raises(ProbeError):
        probe_file(svg)


def test_probe_file_when_not_an_image_then_raises(tmp_path: Path) -> None:
    bad = tmp_path / "x.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ProbeError):
        probe_file(bad)


def test_probe_bytes_when_png_data_then_matches_probe_file(tmp_path: Path) -> None:
    path = make_png(tmp_path / "b.png", (12, 8), WHITE)
    assert probe_bytes(path.read_bytes(), "b.png") == probe_file(path)


def test_probe_bytes_when_svg_name_unknown_then_sniffs_svg() -> None:
    data = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="5"/>'
    assert probe_bytes(data, "image") == ImageInfo(10, 5, None)


def test_probe_file_when_edges_disabled_then_no_sampling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: object) -> None:
        raise AssertionError("edges must not be sampled")

    monkeypatch.setattr(probe, "_edges", boom)
    info = probe_file(make_png(tmp_path / "l.png", (30, 10), WHITE), edges=False)
    assert (info.width, info.height, info.edges) == (30, 10, None)


def test_probe_bytes_when_svg_declares_entities_then_rejected() -> None:
    bomb = (
        b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'
        b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">&b;</svg>'
    )
    with pytest.raises(ProbeError):
        probe_bytes(bomb, "x.svg")
