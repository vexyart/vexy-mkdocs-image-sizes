# this_file: src/mkdocs_image_sizes/__init__.py
"""MkDocs/ProperDocs plugin and Python-Markdown extension that measure images at build time."""

from loguru import logger

try:
    from .__version__ import __version__
except ImportError:  # pragma: no cover - only when run from an unbuilt tree
    __version__ = "0.0.0"

# A library must stay quiet until the plugin opts in (see plugin.py).
logger.disable("mkdocs_image_sizes")

__all__ = ["__version__"]
