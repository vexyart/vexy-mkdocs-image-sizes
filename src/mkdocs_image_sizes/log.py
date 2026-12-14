# this_file: src/mkdocs_image_sizes/log.py
"""Warning logger that MkDocs/ProperDocs counts for `--strict` (they alias `mkdocs.*`)."""

from mkdocs.plugins import get_plugin_logger

log = get_plugin_logger("image-sizes")
