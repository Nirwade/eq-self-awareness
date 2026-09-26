# eq-self-awareness

Working name for a long-term personal AI assistant project. The first component,
`ai_data_worker`, is a document-processing pipeline that turns permitted documents
into traceable, reviewable datasets.

## Development setup

Verified on 2026-09-25 on an Apple Silicon Mac with uv 0.12.19, Python 3.12.14,
Git 2.50.1, pytest 9.1.1 and ruff 0.16.9.

### Prerequisites

- uv (installed here with Homebrew: `brew install uv`)
- Git

Python is installed and managed by uv, not by the system or Conda.

### Setup

If your shell auto-activates Conda `(base)` or another virtual environment,
deactivate it first (`deactivate`, then `conda deactivate`). Project commands run
through `uv run`, so no manual activation is needed.

```bash
uv python install 3.12
uv sync --locked
```

`uv sync --locked` builds the project environment in `.venv` exactly from `uv.lock`,
and fails instead of changing the lock file if it is out of date.

### Verify

```bash
uv run pytest -v     # all tests pass
uv run ruff check    # All checks passed!
uv lock --check      # no error
```

### Never committed

`/data/` (private source documents and derived text) and `.env` files (secrets)
are excluded by `.gitignore`.
