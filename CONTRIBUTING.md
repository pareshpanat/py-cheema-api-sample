# Contributing

## Development setup

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
```

## Before opening a PR

```powershell
ruff check .
pytest -q
```

## Pull request expectations

- Keep changes focused and scoped.
- Add or update tests for behavior changes.
- Update `README.md` when user-facing behavior changes.
- Prefer small, reviewable commits.
