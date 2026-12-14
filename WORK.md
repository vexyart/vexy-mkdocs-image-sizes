# Work log

## Test results (latest)

- `python -m pytest -q`: 70 passed
- `ruff check .` / `ruff format --check .`: clean
- `mypy src`: clean (strict)
- Real build under `properdocs==1.6.7` + `mkdocs==1.6.1` + `mkdocs-materialx==10.1.8`: plugin discovered via `mkdocs.plugins`, HTML rewritten, cache saved.
