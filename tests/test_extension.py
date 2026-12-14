# this_file: tests/test_extension.py
from __future__ import annotations

import http.server
import re
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import markdown
import pytest
from conftest import make_framed_png, make_png

from mkdocs_image_sizes import cache as cache_module
from mkdocs_image_sizes import extension, probe
from mkdocs_image_sizes.cache import Cache
from mkdocs_image_sizes.extension import ImageSizesExtension

WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)


def render(text: str, base: Path, **kwargs) -> str:
    ext = ImageSizesExtension(base_dir=base, **kwargs)
    return markdown.markdown(text, extensions=[ext])


def attrs(html: str, tag: str = "img") -> dict[str, str]:
    m = re.search(rf"<{tag}\b([^>]*)>", html)
    assert m, html
    return dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))


def test_extension_when_img_mode_then_sets_size_lazy_and_classes(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (400, 200), WHITE)
    rules = [{"classes": "big", "min_width": 100}]
    out = render("text ![alt](a.png) more", tmp_path, rules=rules, scale=2)
    a = attrs(out)
    assert (a["width"], a["height"]) == ("200", "100")
    assert (a["loading"], a["decoding"]) == ("lazy", "async")
    assert "big" in a["class"].split()
    assert "<figure" not in out


def test_extension_when_edges_enabled_then_adds_edge_classes(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    cls = attrs(render("![](a.png)", tmp_path))["class"].split()
    assert {"edge-top-light", "edge-left-light", "edge-all-light"} <= set(cls)


def test_extension_when_sides_disagree_then_no_all_class(tmp_path: Path) -> None:
    sides = {"top": WHITE, "right": WHITE, "bottom": CLEAR, "left": WHITE}
    make_framed_png(tmp_path / "a.png", (40, 20), sides)
    cls = attrs(render("![](a.png)", tmp_path, edge_class_prefix="e-"))["class"].split()
    assert "e-bottom-transparent" in cls
    assert not any(c.startswith("e-all-") for c in cls)


def test_extension_when_edges_disabled_then_no_edge_classes(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    assert "class" not in attrs(render("![](a.png)", tmp_path, edges=False))


def test_extension_when_lazy_disabled_then_no_loading_attrs(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    a = attrs(render("![](a.png)", tmp_path, lazy=False))
    assert "loading" not in a and "decoding" not in a


def test_extension_when_figure_mode_lone_image_then_replaces_paragraph(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    rules = [{"classes": "f", "mode": "figure"}]
    out = render('![alt](a.png "The caption")', tmp_path, rules=rules)
    assert "<p><figure" not in out and "<p>" not in out
    assert "f" in attrs(out, "figure")["class"].split()
    assert "<figcaption>The caption</figcaption>" in out


def test_extension_when_caption_alt_then_uses_alt(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    rules = [{"mode": "figure", "caption": "alt"}]
    assert "<figcaption>Alt text</figcaption>" in render(
        "![Alt text](a.png)", tmp_path, rules=rules
    )


def test_extension_when_no_caption_then_no_figcaption(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    out = render("![](a.png)", tmp_path, rules=[{"mode": "figure"}])
    assert "<figure" in out and "figcaption" not in out


def test_extension_when_figure_mode_but_inline_then_stays_inline(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    out = render("Hello ![x](a.png) world", tmp_path, rules=[{"mode": "figure"}])
    assert "<figure" not in out
    assert out.startswith("<p>Hello <img")


def test_extension_when_link_true_then_wraps_with_templated_attrs(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (400, 200), WHITE)
    out = render(
        "![](a.png)",
        tmp_path,
        scale=2,
        rules=[{"link": True}],
        link_attributes={"class": "lightbox", "data-pswp-width": "{width}", "data-src": "{src}"},
    )
    a = attrs(out, "a")
    assert a["href"] == "a.png" and a["class"] == "lightbox"
    assert (a["data-pswp-width"], a["data-src"]) == ("400", "a.png")
    assert re.search(r"<a [^>]*><img ", out)


def test_extension_when_image_already_linked_then_not_double_wrapped(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (400, 200), WHITE)
    out = render("[![](a.png)](http://x.test/)", tmp_path, rules=[{"link": True}])
    assert out.count("<a ") == 1 and 'href="http://x.test/"' in out


def test_extension_when_linked_image_figure_then_figure_wraps_existing_link(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    out = render("[![](a.png)](http://x.test/)", tmp_path, rules=[{"mode": "figure"}])
    assert re.search(r"<figure[^>]*><a [^>]*><img ", out) and out.count("<a ") == 1


def test_extension_when_file_missing_then_img_untouched(tmp_path: Path) -> None:
    out = render("![x](nope.png)", tmp_path, rules=[{"mode": "figure", "link": True}])
    assert out == '<p><img alt="x" src="nope.png" /></p>'


def test_extension_when_unreadable_image_then_untouched(tmp_path: Path) -> None:
    (tmp_path / "bad.png").write_bytes(b"junk")
    assert "width" not in render("![x](bad.png)", tmp_path)


def test_extension_when_symlinked_dir_then_resolves(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    make_png(real / "a.png", (40, 20), WHITE)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "link").symlink_to(real, target_is_directory=True)
    assert attrs(render("![](link/a.png)", docs))["width"] == "40"


def test_extension_when_url_encoded_path_then_decodes(tmp_path: Path) -> None:
    make_png(tmp_path / "my pic.png", (40, 20), WHITE)
    assert attrs(render("![](my%20pic.png)", tmp_path))["width"] == "40"


def test_extension_when_img_has_width_then_kept_and_height_derived(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    ext = ImageSizesExtension(base_dir=tmp_path)
    md = markdown.Markdown(extensions=["attr_list", ext])
    a = attrs(md.convert("![](a.png){: width=10 }"))
    assert a["width"] == "10" and a["height"] == "5"


def test_extension_when_remote_then_fetches_once_and_caches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = make_png(tmp_path / "src.png", (60, 30), WHITE).read_bytes()
    calls: list[str] = []

    def fake(url: str, timeout: float, max_bytes: int) -> bytes:
        calls.append(url)
        return data

    monkeypatch.setattr(extension, "fetch_bytes", fake)
    cache = Cache(None)
    text = "![](https://x.test/a.png)\n\n![](https://x.test/a.png)"
    out = render(text, tmp_path, cache=cache)
    assert calls == ["https://x.test/a.png"]
    assert out.count('width="60"') == 2


def test_extension_when_remote_disabled_then_skips_without_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(url: str, timeout: float, max_bytes: int) -> bytes:
        raise AssertionError("must not fetch")

    monkeypatch.setattr(extension, "fetch_bytes", boom)
    out = render("![](https://x.test/a.png)", tmp_path, remote=False)
    assert "width" not in out


def test_extension_when_download_fails_then_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(url: str, timeout: float, max_bytes: int) -> bytes:
        raise OSError("down")

    monkeypatch.setattr(extension, "fetch_bytes", fail)
    assert "width" not in render("![](https://x.test/a.png)", tmp_path)


def test_extension_when_data_uri_then_skipped(tmp_path: Path) -> None:
    assert "width" not in render("![](data:image/png;base64,AAAA)", tmp_path)


def test_extension_when_bad_rule_config_then_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="rule"):
        ImageSizesExtension(base_dir=tmp_path, rules=[{"bogus": 1}])


def test_extension_when_scale_not_positive_then_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="scale"):
        ImageSizesExtension(base_dir=tmp_path, scale=0)


@pytest.mark.parametrize(
    "template", [{"data-x": "{w}"}, {"data-x": "{"}, {"data-x": "{}"}, {"data-x": "{0}"}]
)
def test_extension_when_link_template_invalid_then_raises_value_error(
    tmp_path: Path, template: dict[str, str]
) -> None:
    with pytest.raises(ValueError, match="link_attributes"):
        ImageSizesExtension(base_dir=tmp_path, link_attributes=template)


def test_extension_when_link_template_valid_then_accepted(tmp_path: Path) -> None:
    ImageSizesExtension(base_dir=tmp_path, link_attributes={"a": "{width}x{height} {src}"})


def _with_attr_list(tmp_path: Path, text: str) -> dict[str, str]:
    make_png(tmp_path / "a.png", (400, 200), WHITE)
    md = markdown.Markdown(extensions=["attr_list", ImageSizesExtension(base_dir=tmp_path)])
    return attrs(md.convert(text))


def test_extension_when_only_width_given_then_height_follows_ratio(tmp_path: Path) -> None:
    a = _with_attr_list(tmp_path, "![a](a.png){ width=100 }")
    assert (a["width"], a["height"]) == ("100", "50")


def test_extension_when_only_height_given_then_width_follows_ratio(tmp_path: Path) -> None:
    a = _with_attr_list(tmp_path, "![a](a.png){ height=50 }")
    assert (a["width"], a["height"]) == ("100", "50")


def test_extension_when_both_given_then_both_kept(tmp_path: Path) -> None:
    a = _with_attr_list(tmp_path, "![a](a.png){ width=100 height=90 }")
    assert (a["width"], a["height"]) == ("100", "90")


def test_extension_when_non_numeric_width_then_no_height_emitted(tmp_path: Path) -> None:
    a = _with_attr_list(tmp_path, "![a](a.png){ width=50% }")
    assert a["width"] == "50%" and "height" not in a


def test_extension_when_image_unreadable_then_warns_via_stdlib_logging(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "bad.png").write_bytes(b"junk")
    with caplog.at_level("WARNING", logger="mkdocs.plugins.image-sizes"):
        render("![x](bad.png)", tmp_path)
    assert any("bad.png" in r.getMessage() for r in caplog.records)


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        if self.path == "/drip":
            for _ in range(50):
                try:
                    self.wfile.write(b"x" * 10)
                    self.wfile.flush()
                except OSError:
                    return
                time.sleep(0.1)
        else:
            self.wfile.write(b"y" * 5000)

    def log_message(self, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def test_fetch_bytes_when_body_within_cap_then_returned(server: str) -> None:
    assert len(extension.fetch_bytes(server + "/ok", 5, 6000)) == 5000


def test_fetch_bytes_when_body_exceeds_cap_then_fails(server: str) -> None:
    with pytest.raises(extension.FetchError, match="max_bytes"):
        extension.fetch_bytes(server + "/ok", 5, 4999)


def test_fetch_bytes_when_server_drips_then_total_deadline_fires(server: str) -> None:
    start = time.monotonic()
    with pytest.raises(extension.FetchError, match="not finished"):
        extension.fetch_bytes(server + "/drip", 0.5, 1000)
    assert time.monotonic() - start < 3


def test_fetch_bytes_when_not_http_then_refused(tmp_path: Path) -> None:
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    with pytest.raises(extension.FetchError, match="non-http"):
        extension.fetch_bytes(f.as_uri(), 5, 100)


def test_extension_when_scheme_not_http_then_warns_and_skips(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    out = render("![](ftp://x.test/a.png)", tmp_path)
    assert "width" not in out
    assert "only http(s)" in caplog.text


def test_extension_when_download_failed_then_not_retried_until_ttl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def fail(url: str, timeout: float, max_bytes: int) -> bytes:
        calls.append(url)
        raise OSError("down")

    monkeypatch.setattr(extension, "fetch_bytes", fail)
    now = [1000.0]
    monkeypatch.setattr(cache_module.time, "time", lambda: now[0])
    cache = Cache(tmp_path / "c.json")
    text = "![](https://x.test/a.png)"
    render(text, tmp_path, cache=cache, retry_after=100)
    now[0] += 50
    render(text, tmp_path, cache=cache, retry_after=100)
    assert len(calls) == 1
    cache.save()
    reloaded = Cache(tmp_path / "c.json")  # failure survives in the cache file
    now[0] += 100
    render(text, tmp_path, cache=reloaded, retry_after=100)
    assert len(calls) == 2


def test_extension_when_download_succeeded_then_never_refetched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = make_png(tmp_path / "s.png", (6, 3), WHITE).read_bytes()
    calls: list[str] = []

    def ok(url: str, timeout: float, max_bytes: int) -> bytes:
        calls.append(url)
        return data

    monkeypatch.setattr(extension, "fetch_bytes", ok)
    monkeypatch.setattr(cache_module.time, "time", lambda: 10**12)
    cache = Cache(None)
    for _ in range(2):
        render("![](https://x.test/a.png)", tmp_path, cache=cache, retry_after=1)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "attr", ["width=50%", "width=0", "width=abc", "height=50%", "height=0", "height=auto"]
)
def test_extension_when_lone_author_size_not_plain_pixels_then_no_computed_partner(
    tmp_path: Path, attr: str
) -> None:
    make_png(tmp_path / "a.png", (400, 200), WHITE)
    ext = ImageSizesExtension(base_dir=tmp_path)
    md = markdown.Markdown(extensions=["attr_list", ext])
    a = attrs(md.convert("![](a.png){: " + attr + " }"))
    key = attr.split("=", maxsplit=1)[0]
    other = "height" if key == "width" else "width"
    assert other not in a, a


def test_extension_when_edges_false_then_probe_skips_edges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_png(tmp_path / "a.png", (400, 200), WHITE)

    def boom(*_a: object) -> None:
        raise AssertionError("edges must not be sampled")

    monkeypatch.setattr(probe, "_edges", boom)
    out = render("![](a.png)", tmp_path, edges=False)
    assert 'width="400"' in out and "edge-" not in out


def test_extension_when_edges_enabled_after_edgeless_cache_then_reprobed(tmp_path: Path) -> None:
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    cache = Cache(None)
    render("![](a.png)", tmp_path, cache=cache, edges=False)
    assert "edge-all-light" in render("![](a.png)", tmp_path, cache=cache)


def test_extension_when_no_base_dir_then_relative_image_untouched() -> None:
    ext = ImageSizesExtension(base_dir=None)
    assert "width" not in markdown.markdown("![](a.png)", extensions=[ext])


def test_extension_when_uniform_edges_then_emits_pinned_class_names(tmp_path: Path) -> None:
    """Themes style these exact names (fltheme27); a rename is a breaking change."""
    make_png(tmp_path / "a.png", (40, 20), WHITE)
    cls = attrs(render("![](a.png)", tmp_path))["class"].split()
    edges = [c for c in cls if c.startswith("edge-")]
    assert edges == [
        "edge-top-light",
        "edge-right-light",
        "edge-bottom-light",
        "edge-left-light",
        "edge-all-light",
    ], edges
