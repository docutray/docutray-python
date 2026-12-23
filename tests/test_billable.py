"""Requests that start billable work are not sent twice when they may have started it."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import socket
import struct
import threading
from collections.abc import Callable, Iterator
from http.client import IncompleteRead
from io import BytesIO
from typing import Any
from urllib.request import urlopen

import httpx
import pytest
import respx

from docutray import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncClient,
    Client,
    QuotaExceededError,
    RateLimitError,
)

BASE_URL = "https://api.test.docutray.com"
PDF = b"%PDF-1.7 test"
OPTIONS = ["invoice"]

# name, path, answers with the result, call
METHODS: list[tuple[str, str, bool, Callable[[Any, dict[str, Any]], Any]]] = [
    (
        "convert.run",
        "/api/convert",
        True,
        lambda c, f: c.convert.run(document_type_code="invoice", **f),
    ),
    (
        "convert.run_async",
        "/api/convert-async",
        False,
        lambda c, f: c.convert.run_async(document_type_code="invoice", **f),
    ),
    (
        "identify.run",
        "/api/identify",
        True,
        lambda c, f: c.identify.run(document_type_code_options=OPTIONS, **f),
    ),
    (
        "identify.run_async",
        "/api/identify-async",
        False,
        lambda c, f: c.identify.run_async(document_type_code_options=OPTIONS, **f),
    ),
    (
        "split.create",
        "/api/split-async",
        False,
        lambda c, f: c.split.create(document_type_code_options=OPTIONS, **f),
    ),
    (
        "steps.run_async",
        "/api/steps-async/step_1",
        False,
        lambda c, f: c.steps.run_async(step_id="step_1", **f),
    ),
]


class _Raw:
    """The same resources, through with_raw_response."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name).with_raw_response


class Case:
    def __init__(self, method: Any, raw: bool, is_async: bool) -> None:
        self.name, self.path, self.waits_for_result, self._call = method
        self.raw = raw
        self.is_async = is_async

    async def call(
        self,
        base_url: str = BASE_URL,
        file: dict[str, Any] | None = None,
        **options: Any,
    ) -> Any:
        client_class = AsyncClient if self.is_async else Client
        client: Any = client_class(
            api_key="test", base_url=base_url, **{"max_retries": 3, **options}
        )
        try:
            result = self._call(
                _Raw(client) if self.raw else client, file or {"file": PDF}
            )
            return await result if inspect.isawaitable(result) else result
        finally:
            closed = client.close()
            if inspect.isawaitable(closed):
                await closed


CASES = [
    pytest.param(
        Case(method, raw, is_async),
        id=f"{'async' if is_async else 'sync'}-{method[0]}{'-raw' if raw else ''}",
    )
    for method in METHODS
    for raw in (False, True)
    for is_async in (False, True)
]
every_method = pytest.mark.parametrize("case", CASES)


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("docutray._http.calculate_delay", lambda *_args: 0.0)


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        yield router


@every_method
class TestSimulated:
    @pytest.mark.parametrize("status", [400, 402, 500, 502, 504, 520])
    async def test_other_statuses_are_sent_once(
        self, case: Case, api: respx.MockRouter, status: int
    ) -> None:
        route = api.post(case.path).respond(status, json={"error": "x"})
        with pytest.raises(APIError) as caught:
            await case.call()
        assert caught.value.status_code == status
        assert caught.value.body == {"error": "x"}
        assert route.call_count == 1
        # A 502 or 504 does not say whether the work goes on; the others do
        assert ("can be billed again" in caught.value.message) == (status in (502, 504))

    @pytest.mark.parametrize("status", [429, 503])
    async def test_rejected_before_starting_is_retried(
        self, case: Case, api: respx.MockRouter, status: int
    ) -> None:
        route = api.post(case.path).respond(status, json={"error": "x"})
        with pytest.raises(APIError):
            await case.call()
        assert route.call_count == 4

    @pytest.mark.parametrize(
        "error", [httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout]
    )
    async def test_never_sent_is_retried(
        self, case: Case, api: respx.MockRouter, error: type[httpx.TransportError]
    ) -> None:
        route = api.post(case.path).mock(side_effect=error("no connection"))
        with pytest.raises(APIConnectionError) as caught:
            await case.call()
        assert route.call_count == 4
        assert "billed" not in caught.value.message
        assert isinstance(caught.value, APITimeoutError) == issubclass(
            error, httpx.TimeoutException
        )

    @pytest.mark.parametrize(
        "error",
        [
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.ReadError,
            httpx.WriteError,
            httpx.CloseError,
            httpx.RemoteProtocolError,
            httpx.DecodingError,
        ],
    )
    async def test_maybe_sent_is_not_retried(
        self, case: Case, api: respx.MockRouter, error: type[httpx.RequestError]
    ) -> None:
        route = api.post(case.path).mock(side_effect=error(""))
        with pytest.raises(APIConnectionError) as caught:
            await case.call()
        assert route.call_count == 1
        assert caught.value.message.startswith(f"{error.__name__}. The server may")
        assert "can be billed again" in caught.value.message
        assert caught.value.should_retry is False
        assert isinstance(caught.value, APITimeoutError) == issubclass(
            error, httpx.TimeoutException
        )

    async def test_timeout_after_a_retry_stops(
        self, case: Case, api: respx.MockRouter
    ) -> None:
        route = api.post(case.path).mock(
            side_effect=[httpx.Response(503), httpx.ReadTimeout("slow")]
        )
        with pytest.raises(APITimeoutError):
            await case.call()
        assert route.call_count == 2

    @pytest.mark.parametrize("error", [httpx.UnsupportedProtocol, httpx.ProxyError])
    async def test_not_sendable_fails_without_billing_note(
        self, case: Case, api: respx.MockRouter, error: type[httpx.TransportError]
    ) -> None:
        route = api.post(case.path).mock(side_effect=error("not sent"))
        with pytest.raises(APIConnectionError) as caught:
            await case.call()
        assert route.call_count == 1
        assert caught.value.message == "not sent"

    @pytest.mark.parametrize(
        "file", [{"url": "https://example.com/a.pdf"}, {"file_base64": "JVBERi0="}]
    )
    async def test_url_and_base64_are_sent_once(
        self, case: Case, api: respx.MockRouter, file: dict[str, str]
    ) -> None:
        route = api.post(case.path).respond(500)
        with pytest.raises(APIError):
            await case.call(file=file)
        assert route.call_count == 1

    @pytest.mark.parametrize("file", [{"file": PDF}, {"url": "https://example.com/a"}])
    async def test_default_timeout(
        self, case: Case, api: respx.MockRouter, file: dict[str, Any]
    ) -> None:
        route = api.post(case.path).respond(500)
        with pytest.raises(APIError):
            await case.call(file=file)
        assert route.calls[0].request.extensions["timeout"] == {
            "connect": 5.0,
            "read": 600.0 if case.waits_for_result else 60.0,
            "write": 60.0,
            "pool": 10.0,
        }

    @pytest.mark.parametrize("timeout", [7.0, httpx.Timeout(7.0)])
    async def test_explicit_timeout_wins(
        self, case: Case, api: respx.MockRouter, timeout: Any
    ) -> None:
        route = api.post(case.path).respond(500)
        with pytest.raises(APIError):
            await case.call(timeout=timeout)
        assert route.calls[0].request.extensions["timeout"]["read"] == 7.0

    async def test_quota_exceeded(self, case: Case, api: respx.MockRouter) -> None:
        body = {
            "error": "Monthly quota exceeded",
            "quota": 100,
            "used": 100,
            "resetDate": "2027-01-01T00:00:00.000Z",
        }
        route = api.post(case.path).respond(402, json=body)
        with pytest.raises(QuotaExceededError) as caught:
            await case.call()
        assert route.call_count == 1
        assert caught.value.error == caught.value.message == "Monthly quota exceeded"
        assert (caught.value.quota, caught.value.used) == (100, 100)
        assert caught.value.reset_date == "2027-01-01T00:00:00.000Z"


@pytest.mark.parametrize("body", [None, [], {}, {"quota": "a lot", "error": 1}])
def test_quota_exceeded_without_details(body: Any) -> None:
    error = QuotaExceededError("x", status_code=402, body=body)
    assert error.error is error.quota is error.used is error.reset_date is None


@pytest.mark.parametrize("is_async", [False, True])
async def test_status_checks_keep_their_retries_and_timeout(
    api: respx.MockRouter, is_async: bool
) -> None:
    api.post("/api/convert-async").respond(
        200, json={"conversion_id": "c1", "status": "ENQUEUED"}
    )
    done = httpx.Response(200, json={"conversion_id": "c1", "status": "SUCCESS"})
    route = api.get("/api/convert-async/status/c1").mock(
        side_effect=[httpx.Response(500), httpx.ReadTimeout("slow"), done]
    )
    if is_async:
        async with AsyncClient(api_key="test", base_url=BASE_URL) as async_client:
            started = await async_client.convert.run_async(
                file=PDF, document_type_code="invoice"
            )
            final = await started.wait_async(poll_interval=0)
    else:
        with Client(api_key="test", base_url=BASE_URL) as client:
            final = client.convert.run_async(
                file=PDF, document_type_code="invoice"
            ).wait(poll_interval=0)
    assert final.is_success()
    assert route.call_count == 3
    assert route.calls[0].request.extensions["timeout"]["read"] == 60.0


class Server:
    """A local HTTP server that counts requests and misbehaves on purpose."""

    def __init__(self, behavior: Callable[[socket.socket], None], read: bool) -> None:
        self.requests = 0
        self._behavior = behavior
        self._read = read
        self._socket = socket.create_server(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
        self.released = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while True:
            try:
                connection, _ = self._socket.accept()
            except OSError:
                return
            with connection:
                try:
                    self._read_request(connection)
                    self.requests += 1
                    self._behavior(connection)
                except OSError:
                    pass

    def _read_request(self, connection: socket.socket) -> None:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = connection.recv(65536)
            if not chunk:
                raise ConnectionError
            data += chunk
        if not self._read:
            return
        head, _, body = data.partition(b"\r\n\r\n")
        length = next(
            int(line.split(b":")[1])
            for line in head.split(b"\r\n")
            if line.lower().startswith(b"content-length:")
        )
        while len(body) < length:
            body += connection.recv(65536)

    def close(self) -> None:
        self.released.set()
        # Wake up accept()
        self._socket.shutdown(socket.SHUT_RDWR)
        self._socket.close()
        self._thread.join(5)


def _close(connection: socket.socket) -> None:
    pass


def _reset(connection: socket.socket) -> None:
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))


def _garbage(connection: socket.socket) -> None:
    connection.sendall(b"this is not HTTP\r\n\r\n")


def _cut(status: str) -> Callable[[socket.socket], None]:
    def behavior(connection: socket.socket) -> None:
        connection.sendall(
            f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\n"
            'Content-Length: 1000\r\n\r\n{"data":'.encode()
        )

    return behavior


@pytest.fixture
def serve() -> Iterator[Callable[..., Server]]:
    servers: list[Server] = []

    def start(behavior: Callable[[socket.socket], None], read: bool = True) -> Server:
        servers.append(Server(behavior, read))
        return servers[-1]

    yield start
    for server in servers:
        server.close()


@every_method
class TestRealConnections:
    @pytest.mark.parametrize(
        "behavior",
        [
            pytest.param(_close, id="closed"),
            pytest.param(_reset, id="reset"),
            pytest.param(_garbage, id="not-http"),
            pytest.param(_cut("200 OK"), id="cut-200"),
            pytest.param(_cut("500 Internal Server Error"), id="cut-500"),
            pytest.param(_cut("503 Service Unavailable"), id="cut-503"),
        ],
    )
    async def test_broken_answer_is_sent_once(
        self, case: Case, serve: Callable[..., Server], behavior: Any
    ) -> None:
        server = serve(behavior)
        with pytest.raises(APIConnectionError, match="can be billed again"):
            await case.call(server.url)
        assert server.requests == 1

    async def test_no_answer_is_sent_once(
        self, case: Case, serve: Callable[..., Server]
    ) -> None:
        server = serve(lambda _connection: server.released.wait(5) and None)
        with pytest.raises(APITimeoutError, match="can be billed again"):
            await case.call(server.url, timeout=0.2)
        assert server.requests == 1

    async def test_connection_lost_during_the_upload_is_sent_once(
        self, case: Case, serve: Callable[..., Server]
    ) -> None:
        server = serve(_reset, read=False)
        with pytest.raises(APIConnectionError, match="can be billed again"):
            await case.call(server.url, file={"file": PDF + b"0" * 20_000_000})
        assert server.requests == 1

    async def test_refused_connection_is_retried(
        self, case: Case, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        delays: list[int] = []
        monkeypatch.setattr(
            "docutray._http.calculate_delay",
            lambda attempt, *_args: delays.append(attempt) or 0.0,
        )
        with socket.create_server(("127.0.0.1", 0)) as unused:
            url = f"http://127.0.0.1:{unused.getsockname()[1]}"
        with pytest.raises(APIConnectionError) as caught:
            await case.call(url)
        assert delays == [0, 1, 2]
        assert "billed" not in caught.value.message


@every_method
async def test_detected_type_is_sent(case: Case, api: respx.MockRouter) -> None:
    route = api.post(case.path).respond(500)
    with pytest.raises(APIError):
        await case.call(file={"file": b"\x89PNG\r\n\x1a\n data"})
    body = route.calls[0].request.content
    assert b'filename="document.png"\r\nContent-Type: image/png' in body


def test_split_metadata_matches_the_detected_type(api: respx.MockRouter) -> None:
    route = api.post("/api/split-async").respond(500)
    with Client(api_key="test", base_url=BASE_URL) as client:
        with pytest.raises(APIError):
            client.split.create(file=b"GIF89a", document_type_code_options=OPTIONS)
    body = route.calls[0].request.content
    assert b'name="image_content_type"\r\n\r\nimage/gif' in body
    assert json.dumps(OPTIONS).encode() in body


@every_method
@pytest.mark.parametrize("status", [429, 503])
async def test_retry_sends_the_whole_document(
    case: Case, api: respx.MockRouter, status: int
) -> None:
    route = api.post(case.path).respond(status)
    read_fd, write_fd = os.pipe()
    with os.fdopen(write_fd, "wb") as writer:
        writer.write(PDF)
    with os.fdopen(read_fd, "rb") as pipe, pytest.raises(APIError):
        await case.call(file={"file": pipe})

    assert route.call_count == 4
    for call in route.calls:
        assert PDF in call.request.content
        assert b"application/pdf" in call.request.content


@every_method
async def test_file_that_is_read_once_is_not_resent(
    case: Case, api: respx.MockRouter
) -> None:
    class Stream:
        def __init__(self) -> None:
            self.read = BytesIO(PDF).read

    route = api.post(case.path).respond(429)
    with pytest.raises(RateLimitError):
        await case.call(file={"file": Stream()})
    assert route.call_count == 1
    assert PDF in route.calls.last.request.content


@every_method
async def test_refused_connection_does_not_resend_an_empty_document(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a real closed port: old httpx versions read the file before connecting."""

    class Stream:
        def __init__(self) -> None:
            self.read = BytesIO(PDF).read

    delays: list[int] = []
    monkeypatch.setattr(
        "docutray._http.calculate_delay", lambda *_args: delays.append(1) or 0.0
    )
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        base_url = f"http://127.0.0.1:{reserved.getsockname()[1]}"
        with pytest.raises(APIConnectionError):
            await case.call(base_url, file={"file": Stream()})
        assert delays == []
        with pytest.raises(APIConnectionError):
            await case.call(base_url, file={"file": BytesIO(PDF)})
        assert len(delays) == 3


@every_method
@pytest.mark.parametrize("sent", [b"", PDF])
async def test_non_blocking_pipe_without_an_end_is_rejected(
    case: Case, api: respx.MockRouter, sent: bytes
) -> None:
    route = api.post(case.path).respond(200, json={})
    read_fd, write_fd = os.pipe()
    os.set_blocking(read_fd, False)
    with os.fdopen(read_fd, "rb") as pipe, os.fdopen(write_fd, "wb", 0) as writer:
        writer.write(sent)
        with pytest.raises(ValueError, match="non-blocking"):
            await case.call(file={"file": pipe})
    assert route.call_count == 0


@pytest.mark.parametrize("case", [case for case in CASES if case.values[0].is_async])
async def test_reading_a_pipe_does_not_block_the_event_loop(
    case: Case, api: respx.MockRouter
) -> None:
    route = api.post(case.path).respond(429)
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "rb") as pipe:
        call = asyncio.create_task(case.call(file={"file": pipe}, max_retries=0))
        # The pipe only ends if the loop goes on while it is read
        await asyncio.sleep(0.02)
        with os.fdopen(write_fd, "wb") as writer:
            writer.write(PDF)
        with pytest.raises(RateLimitError):
            await call
    assert PDF in route.calls.last.request.content


@every_method
async def test_download_that_was_cut_is_not_sent(
    case: Case, api: respx.MockRouter
) -> None:
    route = api.post(case.path).respond(200, json={})
    with socket.create_server(("127.0.0.1", 0)) as server:

        def answer() -> None:
            connection, _ = server.accept()
            with connection:
                connection.recv(65536)
                connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
                connection.sendall(b"%PDF-1.7")

        thread = threading.Thread(target=answer)
        thread.start()
        with urlopen(f"http://127.0.0.1:{server.getsockname()[1]}") as download:
            with pytest.raises(IncompleteRead):
                await case.call(file={"file": download})
        thread.join()
    assert route.call_count == 0


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("raw", [False, True])
@pytest.mark.parametrize(
    ("resource", "method", "arguments"),
    [
        ("identify", "run", {"document_type_code_options": []}),
        ("identify", "run_async", {"document_type_code_options": []}),
        ("split", "create", {"document_type_code_options": ["otro"]}),
        (
            "split",
            "create",
            {"document_type_code_options": OPTIONS, "document_metadata": {"a": {}}},
        ),
        ("steps", "run_async", {"step_id": "s", "document_metadata": {"a": {}}}),
    ],
)
async def test_invalid_arguments_do_not_consume_a_pipe(
    resource: str, method: str, arguments: dict[str, Any], raw: bool, is_async: bool
) -> None:
    client: Any = (AsyncClient if is_async else Client)(api_key="test")
    target = getattr(_Raw(client) if raw else client, resource)
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "rb") as pipe:
        with os.fdopen(write_fd, "wb") as writer:
            writer.write(PDF)
        with pytest.raises(ValueError):
            result = getattr(target, method)(file=pipe, **arguments)
            if inspect.isawaitable(result):
                await result
        assert pipe.read() == PDF
