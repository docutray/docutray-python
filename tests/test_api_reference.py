"""Checks the Markdown reference that scripts/gen_api_ref.py generates."""

from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

import pytest

import docutray

SCRIPT = Path(__file__).parent.parent / "scripts" / "gen_api_ref.py"


@pytest.fixture(scope="module")
def pages(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    spec = importlib.util.spec_from_file_location("gen_api_ref", SCRIPT)
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    output = tmp_path_factory.mktemp("api")
    script.main(output)
    return {
        path.relative_to(output).as_posix(): path.read_text(encoding="utf-8")
        for path in output.rglob("*.md")
    }


def _section(page: str, title: str) -> str:
    return page.split(f"### `{title}`\n", 1)[1].split("\n### ", 1)[0]


@pytest.mark.parametrize("name", ["Client", "AsyncClient"])
def test_client_constructor_parameters(pages: dict[str, str], name: str) -> None:
    section = _section(pages["client.md"], name)

    assert f"{name}(*, api_key: str | None = None, base_url:" in section
    for parameter in ("api_key", "base_url", "timeout", "max_retries"):
        assert re.search(rf"^- `{parameter}`: \w", section, re.M)
    assert "https://app.docutray.com" in section


def test_arguments_are_a_list(pages: dict[str, str]) -> None:
    run = pages["resources/convert.md"].split("#### `run`", 1)[1]
    arguments = run.split("**Arguments:**\n\n", 1)[1].split("\n\n", 1)[0].splitlines()

    assert [line.split("`")[1] for line in arguments] == [
        "document_type_code",
        "file",
        "url",
        "file_base64",
        "content_type",
        "document_metadata",
    ]


def test_examples_can_be_copied(pages: dict[str, str]) -> None:
    examples = [
        (name, example)
        for name, page in pages.items()
        for example in re.findall(
            r"\*\*Example:\*\*\n\n```python\n(.*?)\n```", page, re.S
        )
    ]
    assert len(examples) > 30
    assert "types/webhook.md" in dict(examples)
    for name, page in pages.items():
        assert ">>>" not in page, name
    for name, example in examples:
        compile(example, name, "exec", ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)


def test_pages_and_raw_responses(pages: dict[str, str]) -> None:
    page = pages["responses.md"]
    for name in ("Page", "AsyncPage", "RawResponse"):
        section = _section(page, name)
        assert "**Constructor:**" not in section
        members = [
            member for member in vars(getattr(docutray, name)) if member[0] != "_"
        ]
        assert len(members) > 5
        for member in members:
            assert re.search(rf"^(#### |- )`{member}`", section, re.M), member


def test_every_exception_is_documented(pages: dict[str, str]) -> None:
    page = pages["exceptions.md"]
    tree = page.split("```", 2)[1]
    exceptions = [
        name
        for name in docutray.__all__
        if isinstance(getattr(docutray, name), type)
        and issubclass(getattr(docutray, name), docutray.DocuTrayError)
    ]
    assert "DSLValidationError" in exceptions
    for name in exceptions:
        assert f"### `{name}`\n" in page
        assert re.search(rf"\b{name}\b", tree)
    assert "│   └── DSLValidationError (400)\n" in tree
    assert "├── QuotaExceededError (402)\n" in tree


def test_no_old_host_and_no_pydantic_settings(pages: dict[str, str]) -> None:
    for page in pages.values():
        assert "api.docutray.com" not in page
        assert "model_config" not in page
