## Context

`_http.build_headers()` sends `User-Agent: docutray-python/{__version__}`. Two files held the version, and only one was checked at release time (#38). The issue offers two options: keep both files and also check `_version.py` in the workflow, or derive `__version__` from the package metadata.

## Goals / Non-Goals

**Goals:** a wheel cannot be published with a `__version__` that differs from its tag; one place to bump.

**Non-Goals:** dynamic versions from git tags (`hatch-vcs`, `setuptools-scm`); the `uv_build` backend stays.

## Decisions

- **Derive `__version__` from `importlib.metadata.version("docutray")`.** It removes the duplication instead of policing it, so there is nothing to forget. `importlib.metadata` is in the standard library on every supported Python (3.10+). Every way the SDK is actually used (wheel, sdist, `uv sync` editable install) has metadata; `uv run` re-syncs the editable install, so its metadata follows `pyproject.toml` in development and tests.
  - Alternative rejected: compare `_version.py` with the tag in the workflow. It keeps two files to bump and only fails at publish time, after the tag is already pushed.
- **Fallback `0.0.0+unknown`** on `PackageNotFoundError` (package imported from a source tree that was never installed). Importing the SDK must not fail for lack of metadata; a PEP 440 local version makes the unknown origin obvious in a `User-Agent`.
- **Keep a workflow guard on the built artifact.** After `uv build`, the publish job installs the wheel with `uv run --isolated --no-project --with dist/*.whl` and compares `docutray.__version__` with the tag. It checks what users install, so it catches any future regression of the derivation (for example, a hard-coded value coming back).

## Risks / Trade-offs

- A stale editable install whose metadata predates a bump reports the old version until it is re-synced. `uv run` re-syncs automatically; this only affects manual `pip install -e` setups and never a published wheel.
- Importing `importlib.metadata` adds a few milliseconds to `import docutray`; it is read once at import time.
