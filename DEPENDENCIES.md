# Dependencies

| package        | why                                                                        |
| -------------- | -------------------------------------------------------------------------- |
| mkdocs >=1.6   | `BasePlugin` and config options (ProperDocs aliases `mkdocs.*` imports)    |
| Markdown >=3.5 | Extension and Treeprocessor API                                            |
| Pillow         | Header-only size reading and edge sampling of rasters                      |
| defusedxml     | Safe SVG parsing: rejects entity-expansion (billion laughs) in remote SVGs |
| loguru         | Logging (silent until the plugin enables it)                               |

Stdlib only for downloads (`urllib`) and SVG (`xml.etree`).
Dev: pytest, pytest-cov, ruff, mypy, types-Markdown.
