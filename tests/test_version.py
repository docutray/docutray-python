"""Tests for the SDK version (issue #38)."""

from __future__ import annotations

import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pytest

import docutray
from docutray import _version
from docutray._http import build_headers

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def test_version_matches_installed_metadata() -> None:
    assert docutray.__version__ == version("docutray")


@pytest.mark.skipif(sys.version_info < (3, 11), reason="tomllib needs 3.11")
def test_version_matches_pyproject() -> None:
    import tomllib

    with PYPROJECT.open("rb") as f:
        project_version = tomllib.load(f)["project"]["version"]
    assert docutray.__version__ == project_version


def test_user_agent_uses_version() -> None:
    headers = build_headers("key")
    assert headers["User-Agent"] == f"docutray-python/{docutray.__version__}"


def test_fallback_when_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(_version, "version", missing)
    assert _version._read_version() == "0.0.0+unknown"
