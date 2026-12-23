# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

docutray-python is the official Python SDK for the DocuTray API, providing access to document processing capabilities including OCR, document identification, data extraction, split, and knowledge bases. The library follows patterns from stripe-python and openai-python.

### Optional Dependencies
- `pip install docutray[docs]` - Includes griffe for API reference generation
- `pip install docutray[split]` - Includes pypdf, pypdfium2, Pillow and cryptography for `docutray.split`, which crops the segments of a split

## Language Policy

All repository artifacts must be written in **English**, including:
- Pull request titles and descriptions
- Commit messages
- Code comments and docstrings
- GitHub issues
- Documentation files

This applies even when communicating with Claude Code in Spanish or any other language.

## Conventions

- Always run `git` commands directly (e.g., `git status`), never with `-C` path flag (e.g., `git -C /path status`). The working directory is always the project root.

## Development Commands

```bash
# Install dependencies
uv sync

# Run all tests
uv run pytest

# Run a single test
uv run pytest tests/test_file.py::test_name

# Run tests with coverage
uv run pytest --cov=src/docutray

# Type checking
uv run mypy src

# Linting
uv run ruff check src tests

# Format code
uv run ruff format src tests

# Generate API reference docs (requires griffe)
uv run python scripts/gen_api_ref.py
```

## Architecture

The SDK follows a 3-layer architecture:

```
┌─────────────────────────────────────┐
│         Client Layer                │  ← Public interface (Client, AsyncClient)
│   (_client.py, _base_client.py)     │
├─────────────────────────────────────┤
│         HTTP Layer                  │  ← Transport with retry logic
│   (_http.py, _constants.py)         │
├─────────────────────────────────────┤
│       Exceptions Layer              │  ← Error mapping (status code → exception)
│   (_exceptions.py)                  │
└─────────────────────────────────────┘
```

### Key Components

- **`_client.py`**: Public `Client` and `AsyncClient` classes
- **`_base_client.py`**: Abstract base classes with shared initialization logic
- **`_http.py`**: HTTP transport with automatic retry, exponential backoff, and jitter. See "Billable requests"
- **`_files.py`**: File uploads and detection of the file type from the first bytes
- **`_exceptions.py`**: Exception hierarchy mapping HTTP status codes to specific errors
- **`_constants.py`**: Configuration defaults including `RetryConfig` and `httpx.Timeout`
- **`_pagination.py`**: Generic `Page[T]` and `AsyncPage[T]` classes for paginated results
- **`_response.py`**: `RawResponse[T]` wrapper and `*WithRawResponse` classes for HTTP debugging
- **`_polling.py`**: Polling utilities with `on_status` callback support
- **`resources/`**: API resource classes (convert, identify, split, document_types, steps, knowledge_bases)
- **`types/`**: Pydantic models for API responses
- **`split.py`**: Crops the segments of a split (needs the `split` extra)

### Exception Hierarchy

```
DocuTrayError (base)
├── APIConnectionError (network errors)
│   └── APITimeoutError
└── APIError (HTTP errors with status_code, request_id, body, headers)
    ├── BadRequestError (400)
    │   └── DSLValidationError (invalid validation rules)
    ├── AuthenticationError (401)
    ├── QuotaExceededError (402) - monthly page quota used up
    ├── PermissionDeniedError (403)
    ├── NotFoundError (404)
    ├── ConflictError (409)
    ├── UnprocessableEntityError (422)
    ├── RateLimitError (429) - has retry_after property
    └── InternalServerError (5xx)
```

### Billable requests

A request that processes a document is billed, so sending it twice can charge twice. `_http.py` retries it only when it was never sent, or on 429 and 503, and never when the file can be read only once. Do not retry it on a timeout, a lost connection, or 500, 502 and 504. Use `_post_billable()` for any new endpoint that processes documents.

### Advanced Features

- **Pagination**: `Page[T]` and `AsyncPage[T]` with `iter_pages()`, `auto_paging_iter()` for automatic page traversal
- **Raw Response**: `.with_raw_response` on all resources returns `RawResponse` with `status_code`, `headers`, `parse()`
- **Polling Callbacks**: `status.wait(on_status=callback)` for progress tracking during async operations
- **Knowledge Bases**: Semantic search with `client.knowledge_bases.search(kb_id, query="...")` returning similarity scores

### API Configuration

- **Base URL**: `https://app.docutray.com` (configured in `_constants.py`)
- **Multipart uploads**: File uploads use `prepare_file_upload()` which returns a `FileUpload` object with `files` and `content_type` fields
- **Field aliasing**: Pydantic models use `validation_alias=AliasChoices(...)` for API field mapping (e.g., API returns `id`, SDK exposes `identification_id`)

## Versioning and Publishing

### Version Management
- The version is set only in `pyproject.toml` (`version = "X.Y.Z"`).
- `src/docutray/_version.py` reads `__version__` from the installed package metadata (`importlib.metadata.version("docutray")`), so it follows `pyproject.toml` and is used in the `User-Agent` header. Do not hard-code a version there. Imported from a source tree that was never installed, it reports `0.0.0+unknown`.
- Follow [Semantic Versioning](https://semver.org/)

### Release Workflow
Publishing to PyPI is automated via `.github/workflows/publish.yml`:

```
git tag v0.1.0 → build → TestPyPI → PyPI
```

- **Trigger**: Push a `v*` tag (e.g., `v0.1.0`) or manual `workflow_dispatch`
- **Sequential flow**: TestPyPI must succeed before PyPI publishes
- **Version check**: Tag must match the `pyproject.toml` version, and the built wheel, installed in a clean environment, must report the same `docutray.__version__` (both skipped on manual trigger)
- **Authentication**: Trusted Publisher (OIDC) — no API tokens needed
- **TestPyPI**: Uses `skip-existing: true` for re-runs

### Release Steps
1. Update the version in `pyproject.toml` (and run `uv sync` so `uv.lock` records it)
2. Update `CHANGELOG.md`
3. Open a PR and merge it. The publish workflow does not run the tests, so wait for a green CI on `main`
4. Tag the merge commit: `git tag vX.Y.Z`
5. Push the tag: `git push origin vX.Y.Z`. **This publishes the package**: TestPyPI → PyPI. A published version cannot be replaced

### Trusted Publisher Setup (one-time)
Both PyPI and TestPyPI must be configured with:
- Owner: `docutray`, Repository: `docutray-python`
- Workflow: `publish.yml`
- Environments: `pypi` and `testpypi`

## Examples

The `examples/` directory contains runnable scripts demonstrating SDK usage:
- Each script runs one example that processes a single document (to avoid unnecessary charges)
- Alternative usage modes (URL, async) are provided as uncalled functions for reference
- Setup: `pip install docutray python-dotenv`, configure `.env` from `.env.example`

## Documentation

### Public Documentation
- **`README.md`**: Comprehensive SDK usage guide with examples for all features
- **`CHANGELOG.md`**: Version history following Keep a Changelog format
- **`docs/api/`**: Generated API reference (run `scripts/gen_api_ref.py` to generate it). It is not committed: `/docs` is ignored by Git. The docs site generates its pages from it

### API Reference
- Main site: https://docutray.com
- API docs: https://docs.docutray.com

### Internal Documentation
`/docs` is ignored by Git. A local copy may hold internal documents in Spanish; do not commit them, because this repository is public.

### Scripts
- **`scripts/gen_api_ref.py`**: Generates Markdown API docs from source docstrings using griffe

## OpenSpec Workflow

This project uses OpenSpec for structured change management:

- `/opsx:new` - Start a new change with artifact workflow
- `/opsx:continue` - Continue working on a change
- `/opsx:apply` - Implement tasks from a change
- `/opsx:verify` - Verify implementation before archiving

**Naming convention**: Use descriptive kebab-case names (e.g., `core-infrastructure`, `retry-logic`). Do NOT prefix with issue numbers.

Configuration: `openspec/config.yaml`
