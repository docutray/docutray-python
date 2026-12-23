"""steps.with_raw_response.run_async() sends the same request as steps.run_async()."""

from __future__ import annotations

import inspect
import json
import re
import warnings
from typing import Any

import httpx
import pytest
import respx

from docutray import AsyncClient, Client

SOURCES: list[dict[str, Any]] = [
    {"file": b"%PDF-1.7"},
    {"url": "https://example.com/a.pdf"},
    {"file_base64": "JVBERi0="},
]
METADATA = {"batch": "7"}

every_source = pytest.mark.parametrize("source", SOURCES, ids=lambda s: next(iter(s)))
sync_and_async = pytest.mark.parametrize("is_async", [False, True])


def _fields(request: httpx.Request) -> dict[str, Any]:
    if request.headers["content-type"] == "application/json":
        return dict(json.loads(request.content))
    fields = re.findall(
        rb'name="(\w+)"(?:; filename="[^"]*")?\r\n(?:[^\r\n]+\r\n)*\r\n(.*?)\r\n--',
        request.content,
        re.S,
    )
    return {name.decode(): value.decode() for name, value in fields}


@pytest.fixture
def send(mock_api: respx.MockRouter, base_url: str) -> Any:
    route = mock_api.post("/api/steps-async/step_1").respond(
        202, json={"id": "exec_1", "status": "ENQUEUED"}
    )

    async def call(is_async: bool, raw: bool, **params: Any) -> dict[str, Any]:
        client: Any = (AsyncClient if is_async else Client)(
            api_key="test", base_url=base_url
        )
        steps = client.steps.with_raw_response if raw else client.steps
        result = steps.run_async("step_1", **params)
        if inspect.isawaitable(result):
            await result
        closed = client.close()
        if inspect.isawaitable(closed):
            await closed
        return _fields(route.calls.last.request)

    return call


@every_source
@sync_and_async
async def test_metadata_is_sent_as_in_the_normal_method(
    send: Any, source: dict[str, Any], is_async: bool
) -> None:
    params = {**source, "document_metadata": METADATA}
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        sent = await send(is_async, True, **params)

    assert sent == await send(is_async, False, **params)
    metadata = sent["document_metadata"]
    assert (json.loads(metadata) if "file" in source else metadata) == METADATA


@every_source
@sync_and_async
async def test_input_data_is_a_deprecated_alias(
    send: Any, source: dict[str, Any], is_async: bool
) -> None:
    with pytest.warns(DeprecationWarning, match="document_metadata") as caught:
        sent = await send(is_async, True, **source, input_data=METADATA)

    # The warning points to the caller, not to the SDK
    assert caught[0].filename == __file__
    assert sent == await send(is_async, False, **source, document_metadata=METADATA)
    assert "input_data" not in sent


@sync_and_async
async def test_both_names_are_rejected(send: Any, is_async: bool) -> None:
    with pytest.raises(ValueError, match="only document_metadata"):
        await send(
            is_async, True, **SOURCES[1], document_metadata=METADATA, input_data={}
        )


@every_source
@sync_and_async
@pytest.mark.parametrize(
    ("raw", "name"),
    [(False, "document_metadata"), (True, "document_metadata"), (True, "input_data")],
)
@pytest.mark.filterwarnings("ignore:input_data")
async def test_nested_metadata_is_only_rejected_with_a_file(
    send: Any, source: dict[str, Any], is_async: bool, raw: bool, name: str
) -> None:
    nested = {"order": {"id": 1}}
    if "file" in source:
        with pytest.raises(ValueError, match="nested: order"):
            await send(is_async, raw, **source, **{name: nested})
    else:
        sent = await send(is_async, raw, **source, **{name: nested})
        assert sent["document_metadata"] == nested


@pytest.mark.parametrize("client_class", [Client, AsyncClient])
def test_raw_methods_take_the_same_parameters(client_class: Any) -> None:
    client = client_class(api_key="test")
    for name in (
        "convert",
        "identify",
        "split",
        "document_types",
        "steps",
        "knowledge_bases",
    ):
        normal = getattr(client, name)
        raw = normal.with_raw_response
        for method in dir(type(raw)):
            if method.startswith("_"):
                continue
            expected = inspect.signature(getattr(normal, method)).parameters
            actual = dict(inspect.signature(getattr(raw, method)).parameters)
            if (name, method) == ("steps", "run_async"):
                del actual["input_data"]
            assert [(p.name, p.kind, p.default) for p in actual.values()] == [
                (p.name, p.kind, p.default) for p in expected.values()
            ], f"{name}.{method}"
