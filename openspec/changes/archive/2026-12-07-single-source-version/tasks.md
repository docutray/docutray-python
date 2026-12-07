## 1. Single source

- [x] 1.1 `src/docutray/_version.py`: read `__version__` from `importlib.metadata.version("docutray")`, falling back to `0.0.0+unknown` on `PackageNotFoundError`.
- [x] 1.2 `tests/test_version.py`: `__version__` equals the installed metadata and `pyproject.toml`, the `User-Agent` uses it, and the fallback applies when the package is missing.

## 2. Release guard and docs

- [x] 2.1 `.github/workflows/publish.yml`: after `uv build`, install the wheel in an isolated environment and fail when `docutray.__version__` differs from the tag.
- [x] 2.2 `pypi-publish` main spec: add the missing `Purpose`/`Requirements` headers.
- [x] 2.3 `CLAUDE.md` release steps and `CHANGELOG.md`.
