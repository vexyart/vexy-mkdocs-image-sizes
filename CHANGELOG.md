# Changelog

## Unreleased

- Initial release: Python-Markdown `ImageSizesExtension` and MkDocs/ProperDocs `image-sizes` plugin.
- Pillow probing with edge classification, SVG size from width/height or viewBox.
- Rule engine (conditions, class accumulation, mode/link/caption), figure and lightbox-link output.
- Single JSON cache keyed by path+mtime+size (local) or URL (remote), written once per build.
- Remote safety: overall `timeout` deadline per download, `max_bytes` cap (8 MB), failed downloads cached with timestamp and retried after `retry_after` (86400 s), only http(s) fetched (other schemes except `data:` warn and are skipped).
- Review fixes: `edges: false` skips edge sampling; rule bounds must be finite, >= 0 and min \<= max; non-pixel/zero author width or height no longer gets a computed partner; pages without a source path skip relative images; Pillow>=10 and loguru>=0.7 bounds; SVGs parsed with defusedxml; cache written via unique temp file + `os.replace`.
