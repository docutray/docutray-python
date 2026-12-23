"""Runs every Python example of the README against a simulated API.

The examples share their variables, as a reader would run them in order. Several
scenarios run them, so that each line runs at least once.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import CodeType, FrameType
from typing import Any

import httpx
import pytest
import respx
from pypdf import PdfWriter

from docutray import DocuTrayError
from docutray._constants import DEFAULT_BASE_URL

README = Path(__file__).parent.parent / "README.md"
# Lines that no scenario needs to run
NOT_RUN = {"asyncio.run(main())"}


def _examples() -> list[tuple[int, str]]:
    """The Python blocks and the README line where each one starts."""
    text = README.read_text(encoding="utf-8")
    return [
        (text.count("\n", 0, match.start(1)), match[1])
        for match in re.finditer(r"^```python\n(.*?)^```$", text, re.M | re.S)
    ]


EXAMPLES = _examples()


def _compile(offset: int, source: str) -> CodeType:
    # The blank lines make the line numbers those of the README
    return compile("\n" * offset + source, str(README), "exec")


ISSUE = {
    "field": "total",
    "code": "X",
    "message": "Too low",
    "severity": "error",
    "source": "dsl",
}
OUTCOME = {"valid": False, "errors": [ISSUE], "warnings": []}
IDENTIFIED = {
    "document_type": {"code": "acme_invoice", "name": "Invoice", "confidence": 0.9},
    "alternatives": [{"code": "acme_receipt", "name": "Receipt", "confidence": 0.1}],
}
DOCUMENT_TYPE = {
    "id": "cm0example0000000000000id",
    "name": "Invoice",
    "codeType": "acme_invoice",
    "jsonSchema": {"type": "object"},
    "dslRules": "field.total greaterThan(0)",
}
KNOWLEDGE_BASE = {"id": "kb_1", "name": "Docs", "documentCount": 3}
KB_DOCUMENT = {
    "id": "internal",
    "documentId": "getting-started",
    "content": {"title": "Getting Started"},
}
SEGMENT = {
    "document_type": {"code": "factura", "name": "Factura", "confidence_level": "high"},
    "pages": {"start": 1, "end": 1},
    "regions": None,
    "flags": {"multiple_documents_on_page": False},
}
SEGMENTS = [
    {**SEGMENT, "index": 0},
    {
        **SEGMENT,
        "index": 1,
        "document_type": {**SEGMENT["document_type"], "code": "otro"},  # type: ignore[dict-item]
    },
]


class Scenario:
    """What the API answers."""

    def __init__(
        self,
        *,
        fails: bool = False,
        validation: Any = None,
        convert: Callable[[], httpx.Response] | None = None,
    ) -> None:
        self.fails = fails
        self.validation = validation
        self.convert = convert

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method, path = request.method, request.url.path
        if path == "/api/convert":
            if self.convert:
                return self.convert()
            return self._ok({"data": {"total": 1}, "validation": self.validation})
        if path == "/api/identify":
            return self._ok(IDENTIFIED)
        if match := re.fullmatch(r"/api/(convert|split|steps)-async(/.*)?", path):
            return self._ok(self._job(match[1], finished=method == "GET"))
        if path.startswith("/api/document-types"):
            return self._document_types(request)
        if path.startswith("/api/knowledge-bases"):
            return self._knowledge_bases(method, path)
        raise AssertionError(f"The README calls an unknown endpoint: {method} {path}")

    @staticmethod
    def _ok(body: Any) -> httpx.Response:
        return httpx.Response(200, json=body)

    def _page(self, *items: Any) -> httpx.Response:
        pagination = {"total": len(items), "page": 1, "limit": 10}
        return self._ok({"data": items, "pagination": pagination})

    def _job(self, kind: str, *, finished: bool) -> dict[str, Any]:
        key = {"convert": "conversion_id", "split": "split_id"}.get(
            kind, "execution_id"
        )
        if not finished:
            return {key: "job_1", "status": "ENQUEUED"}
        if self.fails:
            status = "FAILED" if kind == "split" else "ERROR"
            # Only steps describe the error with an object
            error = {"message": "Unreadable"} if kind == "steps" else "Unreadable"
            return {key: "job_1", "status": status, "error": error}
        result = {"segments": SEGMENTS} if kind == "split" else {"data": {"total": 1}}
        return {key: "job_1", "status": "SUCCESS", **result}

    def _document_types(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/validate"):
            issues = [ISSUE] if self.fails else []
            summary = {"count": len(issues), "messages": ["Too low"] * len(issues)}
            return self._ok(
                {
                    "valid": not issues,
                    "issues": issues,
                    "errors": summary,
                    "warnings": {"count": 0, "messages": []},
                    "referenceDate": "2024-09-30",
                }
            )
        if request.url.path == "/api/document-types" and request.method == "GET":
            # The list leaves out the schema and the rules
            details = ("jsonSchema", "dslRules")
            return self._page(
                {k: v for k, v in DOCUMENT_TYPE.items() if k not in details}
            )
        if request.method == "GET":
            return self._ok({"data": DOCUMENT_TYPE})
        rules = json.loads(request.content).get("dslRules")
        if self.fails and rules:
            diagnostic = {"line": 1, "column": 2, "message": "Unexpected token"}
            return httpx.Response(400, json={"errors": [diagnostic]})
        return self._ok({"data": DOCUMENT_TYPE})

    def _knowledge_bases(self, method: str, path: str) -> httpx.Response:
        if path.endswith("/search"):
            found = [{"document": KB_DOCUMENT, "similarity": 0.9}]
            return self._ok({"data": found, "query": "q", "resultsCount": 1})
        if path.endswith("/sync"):
            return self._ok({"data": {"status": "completed"}})
        if method == "DELETE":
            return httpx.Response(204)
        item = KB_DOCUMENT if "/documents" in path else KNOWLEDGE_BASE
        is_list = method == "GET" and path.endswith(("/documents", "/knowledge-bases"))
        return self._page(item) if is_list else self._ok({"data": item})


def _raises(error: Exception) -> Callable[[], httpx.Response]:
    def convert() -> httpx.Response:
        raise error

    return convert


QUOTA = {"error": "Quota exceeded", "quota": 10, "used": 10, "resetDate": "2027-01-01"}
CONVERT_ERRORS: dict[str, Callable[[], httpx.Response]] = {
    "401": lambda: httpx.Response(401, json={"error": "x"}),
    "402": lambda: httpx.Response(402, json=QUOTA),
    "404": lambda: httpx.Response(404, json={"error": "x"}),
    "429": lambda: httpx.Response(429, json={}, headers={"Retry-After": "2"}),
    "500": lambda: httpx.Response(500, json={"error": "x"}),
    "timeout": _raises(httpx.ReadTimeout("slow")),
    "no connection": _raises(httpx.ConnectError("refused")),
    "other": _raises(DocuTrayError("x")),
}
SCENARIOS = {
    "success": Scenario(validation=OUTCOME),
    "failure": Scenario(fails=True, validation={"status": "error"}),
    "no validation": Scenario(),
    "new validation shape": Scenario(validation={"something": "new"}),
}


@pytest.fixture
def run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[..., set[int]]]:
    """Runs README examples and returns the lines that ran."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DOCUTRAY_API_KEY", "test")
    monkeypatch.setattr("time.sleep", lambda _seconds: None)
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    for name in re.findall(r'"([\w-]+\.pdf)"', README.read_text(encoding="utf-8")):
        writer.write(tmp_path / name)

    lines: set[int] = set()

    def trace(frame: FrameType, event: str, _arg: Any) -> Any:
        if frame.f_code.co_filename != str(README):
            return None
        if event == "line":
            lines.add(frame.f_lineno)
        return trace

    def run_examples(scenario: Scenario, examples: list[tuple[int, str]]) -> set[int]:
        # Values that the text around the examples asks the reader to have
        names: dict[str, Any] = {
            "__name__": "readme",
            "split_id": "job_1",
            "conversion_id": "job_1",
            "request_body": json.dumps(
                {"conversion_id": "job_1", "status": "SUCCESS", "validation": OUTCOME}
            ),
        }
        previous = sys.gettrace()
        with respx.mock(assert_all_called=False) as router:
            router.route(url__startswith=DEFAULT_BASE_URL).mock(side_effect=scenario)
            for offset, source in examples:
                code = _compile(offset, source)
                sys.settrace(trace)
                try:
                    exec(code, names)
                finally:
                    sys.settrace(previous)
        return lines

    yield run_examples


def _statement_lines(code: CodeType) -> set[int]:
    lines = {line for _, _, line in code.co_lines() if line}
    for constant in code.co_consts:
        if isinstance(constant, CodeType):
            lines |= _statement_lines(constant)
    return lines


def test_every_line_runs(run: Callable[..., set[int]]) -> None:
    for scenario in SCENARIOS.values():
        run(scenario, EXAMPLES)
    # The examples about errors, once per error
    about_errors = [example for example in EXAMPLES if "RateLimitError" in example[1]]
    assert len(about_errors) == 2
    for name, convert in CONVERT_ERRORS.items():
        for example in about_errors:
            try:
                ran = run(Scenario(convert=convert), [example])
            except DocuTrayError:
                # The second example only handles the rate limit
                assert example is about_errors[1] and name != "429"

    text = README.read_text(encoding="utf-8").splitlines()
    missing = {
        f"README.md:{line}: {text[line - 1].strip()}"
        for offset, source in EXAMPLES
        for line in _statement_lines(_compile(offset, source)) - ran
        if text[line - 1].strip() not in NOT_RUN
    }
    assert not missing


@pytest.mark.parametrize("name", SCENARIOS)
def test_examples_run(run: Callable[..., set[int]], name: str) -> None:
    run(SCENARIOS[name], EXAMPLES)


def test_examples_are_found_and_no_text_uses_the_old_host() -> None:
    assert len(EXAMPLES) > 15
    assert "api.docutray.com" not in README.read_text(encoding="utf-8")
