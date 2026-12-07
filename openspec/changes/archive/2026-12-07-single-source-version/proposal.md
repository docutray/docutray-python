## Why

The version was set in two files, `pyproject.toml` and `src/docutray/_version.py`, and the publish workflow only compared the tag with `pyproject.toml` (#38). A release that bumped one file and forgot the other would publish a wheel whose `docutray.__version__`, and therefore its `User-Agent: docutray-python/<version>`, reports the previous version, breaking server-side SDK version tracking.

## What Changes

- `docutray.__version__` is read from the installed distribution metadata (`importlib.metadata.version("docutray")`), so `pyproject.toml` is the only place a release sets the version. When the package is imported without being installed (a source checkout on `sys.path`), it reports `0.0.0+unknown` instead of failing.
- The publish workflow installs the built wheel in a clean environment and fails when its `docutray.__version__` differs from the tag, in addition to the existing `pyproject.toml` check.
- Unit tests pin `__version__` to the installed metadata, to `pyproject.toml`, and to the `User-Agent`, and cover the fallback.
- `CLAUDE.md` release steps bump only `pyproject.toml`.
- The `pypi-publish` main spec gains the `Purpose`/`Requirements` headers it was missing, so it validates and can take this delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pypi-publish`: the version consistency requirement also covers the built wheel's `docutray.__version__`, and the version has a single source.

## Impact

- **Code**: `src/docutray/_version.py` (HTTP layer reads it for the `User-Agent`; no change there).
- **CI**: `.github/workflows/publish.yml` (new "Verify installed wheel version" step, tag pushes only).
- **Tests**: `tests/test_version.py`.
- **Docs**: `CLAUDE.md`, `CHANGELOG.md` (`Unreleased`).
- **Compatibility**: `docutray.__version__` keeps its type and value for installed packages.
