# vexy-mkdocs-image-sizes

Measures every image at build time and rewrites the `<img>`: real `width`/`height`
(no layout shift), lazy loading, size-based CSS classes, edge-colour classes
(`edge-top-light`, ...), optional `<figure>`/`<figcaption>` and an optional lightbox link.
Works as a MkDocs / ProperDocs plugin or a plain Python-Markdown extension.

## Install

```bash
uv pip install vexy-mkdocs-image-sizes
# or: uvx --with vexy-mkdocs-image-sizes properdocs build
```

## Use

```yaml
plugins:
  - image-sizes:
      scale: 2
      rules:
        - {name: wide,  min_width: 700, classes: img-wide, mode: figure, link: true}
        - {name: tall,  max_aspect: 0.95, min_height: 150, classes: img-tall, mode: figure}
        - {name: small, max_width: 699, min_width: 120, min_aspect: 0.95, classes: img-small, mode: figure}
        - {name: tiny,  max_width: 119, max_height: 149, classes: img-tiny, mode: img}
      link_attributes:
        class: lightbox
        data-pswp-width: "{width}"
        data-pswp-height: "{height}"
```

Standalone:

```python
import markdown
from mkdocs_image_sizes.extension import ImageSizesExtension

html = markdown.markdown(text, extensions=[ImageSizesExtension(base_dir="docs", scale=2)])
```

## Options

| option              | default                   | meaning                                                                                                         |
| ------------------- | ------------------------- | --------------------------------------------------------------------------------------------------------------- |
| `rules`             | `[]`                      | List of rules, see below                                                                                        |
| `scale`             | `1.0`                     | Natural px per CSS px (`2` for @2x screenshots). `width`/`height` = natural / scale                             |
| `cache_file`        | `.cache/image-sizes.json` | Probe cache, relative to the config file                                                                        |
| `edges`             | `true`                    | Add edge classes (rasters only)                                                                                 |
| `edge_class_prefix` | `edge-`                   | `{prefix}{top\|right\|bottom\|left}-{transparent\|light\|dark}`, plus `{prefix}all-{kind}` when all four agree  |
| `lazy`              | `true`                    | Add `loading="lazy"` and `decoding="async"`                                                                     |
| `remote`            | `true`                    | Measure `http(s)` images (only http/https; downloaded once, then cached forever); `false` skips them            |
| `timeout`           | `10`                      | Overall deadline for one download, seconds (not per socket read)                                                |
| `max_bytes`         | `8388608`                 | Largest remote image accepted (8 MB); bigger downloads fail with a warning                                      |
| `retry_after`       | `86400`                   | Seconds before a failed download is retried; failures are cached with a timestamp, successes never refetched    |
| `link_attributes`   | `{}`                      | Attributes of the `<a>` for `link: true`; values are templates over `{width}`, `{height}` (natural px), `{src}` |
| `verbose`           | `false`                   | Debug logging                                                                                                   |

## Rules

Each rule is a mapping. Conditions (all given must hold; sizes in CSS px after `scale`,
bounds inclusive, aspect = width / height): `min_width`, `max_width`, `min_height`,
`max_height`, `min_aspect`, `max_aspect`.

Effects: `classes` (string or list), `mode` (`img` or `figure`), `link` (bool),
`caption` (`title`, or `alt` to fall back to the alt text). `name` is a free label.
Unknown keys or wrong types fail the build.

All matching rules contribute their classes, in order, to the `<img>` and the `<figure>`;
`mode`, `link` and `caption` come from the last matching rule that sets them.
Edge classes go on the `<img>` only.

## Behaviour notes

- A `figure` replaces a paragraph that holds only the image (or only a link around it);
  an image inside running text stays inline.
- An image already inside an author-written link is not wrapped again.
- Existing `width`, `height`, `loading`, `decoding` attributes (e.g. from `attr_list`) are kept.
- Unreadable or missing images and failed downloads leave the `<img>` untouched and log a warning.
- Local images are cached by resolved path, invalidated by mtime and size. The cache file is
  written once, at the end of a build, and only if something changed.
- SVGs: size from `width`/`height` (px, pt, in, cm, mm, pc, unitless) or `viewBox`; no edge classes.
- Edge class names (`{prefix}{top,right,bottom,left}-{transparent,light,dark}` and
  `{prefix}all-{kind}`) are a public contract: themes style them (fltheme27 does), so a
  rename is a breaking change for those themes. `tests/test_extension.py` pins them.

## Development

```bash
uv venv && uv pip install -e ".[dev]" mkdocs
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy src
```

Apache-2.0 licensed.
