"""Tests for the Split resource."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from docutray import (
    APITimeoutError,
    AsyncClient,
    Client,
    PermissionDeniedError,
    SplitStatus,
    SplitWebhookPayload,
)

CODES = ["factura", "boleta"]

ENQUEUED = {
    "split_id": "split-1",
    "status_url": "https://api.test.docutray.com/api/split-async/status/split-1",
    "status": "ENQUEUED",
}

PROCESSING = {
    "split_id": "split-1",
    "status": "PROCESSING",
    "page_count": 4,
    "document_type_code_options": CODES,
    "document_metadata": {"batch": "2026-12-01"},
    "request_timestamp": "2026-12-01T12:00:00.000Z",
}

SUCCESS = {
    **PROCESSING,
    "status": "SUCCESS",
    "response_timestamp": "2026-12-01T12:00:21.000Z",
    "segments": [
        {
            "index": 0,
            "document_type": {
                "code": "factura",
                "name": "Factura",
                "confidence_level": "high",
                "evidence": "Folio 1",
            },
            "pages": {"start": 1, "end": 2},
            "regions": [
                {"page": 1, "box": {"x0": 0, "y0": 0, "x1": 1, "y1": 1}},
                {"page": 2, "box": {"x0": 0, "y0": 0, "x1": 1, "y1": 0.5}},
            ],
            "flags": {"multiple_documents_on_page": True},
        },
        {
            "index": 1,
            "document_type": {
                "code": "boleta",
                "name": "Boleta",
                "confidence_level": "medium",
                "evidence": None,
            },
            "pages": {"start": 2, "end": 4},
            "regions": None,
            "flags": {"multiple_documents_on_page": True},
        },
    ],
}

FAILED = {
    **PROCESSING,
    "status": "FAILED",
    "error": "The model did not return one valid entry per page",
}


def _form_field(request: httpx.Request, name: str) -> str:
    body = request.content.decode("latin-1")
    marker = f'name="{name}"\r\n\r\n'
    start = body.index(marker) + len(marker)
    return body[start : body.index("\r\n--", start)]


class TestSplitCreate:
    def test_multipart(self, client: Client, mock_api: respx.MockRouter) -> None:
        route = mock_api.post("/api/split-async").mock(
            return_value=httpx.Response(202, json=ENQUEUED)
        )
        split = client.split.create(
            file=b"%PDF-1.4",
            document_type_code_options=CODES,
            document_metadata={"batch": "2026-12-01"},
        )
        assert isinstance(split, SplitStatus)
        assert split.split_id == "split-1"
        assert split.status == "ENQUEUED"
        assert split.status_url == ENQUEUED["status_url"]
        request = route.calls.last.request
        assert "multipart/form-data" in request.headers["content-type"]
        assert json.loads(_form_field(request, "document_type_code_options")) == CODES
        assert json.loads(_form_field(request, "document_metadata")) == {
            "batch": "2026-12-01"
        }

    @pytest.mark.parametrize(
        ("kwargs", "expected"),
        [
            (
                {"url": "https://example.com/bundle.pdf"},
                {"image_url": "https://example.com/bundle.pdf"},
            ),
            (
                {"file_base64": "JVBERi0xLjQK", "content_type": "application/pdf"},
                {
                    "image_base64": "JVBERi0xLjQK",
                    "image_content_type": "application/pdf",
                },
            ),
        ],
    )
    def test_json(
        self,
        client: Client,
        mock_api: respx.MockRouter,
        kwargs: dict[str, str],
        expected: dict[str, str],
    ) -> None:
        route = mock_api.post("/api/split-async").mock(
            return_value=httpx.Response(202, json=ENQUEUED)
        )
        client.split.create(document_type_code_options=CODES, **kwargs)  # type: ignore[arg-type]
        assert json.loads(route.calls.last.request.content) == {
            **expected,
            "document_type_code_options": CODES,
        }

    @pytest.mark.parametrize(
        ("codes", "message"),
        [
            ([], "at least one"),
            ([f"t{i}" for i in range(21)], "at most 20"),
            (["factura", "otro"], "'otro' is implicit"),
        ],
    )
    def test_invalid_candidates_are_rejected_locally(
        self,
        client: Client,
        mock_api: respx.MockRouter,
        codes: list[str],
        message: str,
    ) -> None:
        route = mock_api.post("/api/split-async")
        with pytest.raises(ValueError, match=message):
            client.split.create(
                url="https://example.com/a.pdf", document_type_code_options=codes
            )
        assert not route.called

    def test_requires_a_source(self, client: Client) -> None:
        with pytest.raises(ValueError, match="file, url, or file_base64"):
            client.split.create(document_type_code_options=CODES)

    def test_forbidden_candidates(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/split-async").mock(
            return_value=httpx.Response(
                403, json={"message": "Document types not accessible: factura_x"}
            )
        )
        with pytest.raises(PermissionDeniedError, match="factura_x"):
            client.split.create(
                url="https://example.com/a.pdf",
                document_type_code_options=["factura_x"],
            )


class TestSplitStatus:
    def test_get_status_parses_segments(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        route = mock_api.get("/api/split-async/status/split%2F1").mock(
            return_value=httpx.Response(200, json=SUCCESS)
        )
        status = client.split.get_status("split/1")
        assert route.called
        assert status.is_success() and status.is_complete()
        assert status.segments is not None
        first, second = status.segments
        assert first.regions is not None
        assert first.regions[0].box.is_full_page()
        assert first.regions[1].box.y1 == 0.5
        assert second.regions is None
        assert second.document_type.evidence is None
        assert second.flags.multiple_documents_on_page is True

    def test_create_then_wait_until_success(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/split-async").mock(
            return_value=httpx.Response(202, json=ENQUEUED)
        )
        mock_api.get("/api/split-async/status/split-1").mock(
            side_effect=[
                httpx.Response(200, json=PROCESSING),
                httpx.Response(200, json=SUCCESS),
            ]
        )
        seen: list[str] = []
        result = client.split.create(
            url="https://example.com/a.pdf", document_type_code_options=CODES
        ).wait(poll_interval=0.001, on_status=lambda s: seen.append(s.status))
        assert result.is_success()
        assert seen == ["PROCESSING", "SUCCESS"]

    def test_wait_by_id_returns_failed(
        self, client: Client, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get("/api/split-async/status/split-1").mock(
            return_value=httpx.Response(200, json=FAILED)
        )
        result = client.split.wait("split-1", poll_interval=0.001)
        assert result.is_failed()
        assert result.error is not None and "valid entry" in result.error

    def test_wait_times_out(self, client: Client, mock_api: respx.MockRouter) -> None:
        mock_api.get("/api/split-async/status/split-1").mock(
            return_value=httpx.Response(200, json=PROCESSING)
        )
        with pytest.raises(APITimeoutError, match="Split split-1"):
            client.split.wait("split-1", poll_interval=0.001, timeout=0.01)

    def test_raw_response(self, client: Client, mock_api: respx.MockRouter) -> None:
        mock_api.post("/api/split-async").mock(
            return_value=httpx.Response(202, json=ENQUEUED)
        )
        mock_api.get("/api/split-async/status/split-1").mock(
            return_value=httpx.Response(200, json=SUCCESS)
        )
        raw = client.split.with_raw_response.create(
            url="https://example.com/a.pdf", document_type_code_options=CODES
        )
        assert raw.status_code == 202
        assert raw.parse().split_id == "split-1"
        # The parsed status can still be waited on.
        assert raw.parse().wait(poll_interval=0.001).is_success()
        assert client.split.with_raw_response.get_status("split-1").parse().segments


class TestAsyncSplit:
    async def test_create_and_wait(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        mock_api.post("/api/split-async").mock(
            return_value=httpx.Response(202, json=ENQUEUED)
        )
        mock_api.get("/api/split-async/status/split-1").mock(
            side_effect=[
                httpx.Response(200, json=PROCESSING),
                httpx.Response(200, json=SUCCESS),
            ]
        )
        split = await async_client.split.create(
            file=b"%PDF-1.4", document_type_code_options=CODES
        )
        result = await split.wait_async(poll_interval=0.001)
        assert result.is_success()

    async def test_wait_by_id_and_raw(
        self, async_client: AsyncClient, mock_api: respx.MockRouter
    ) -> None:
        mock_api.get("/api/split-async/status/split-1").mock(
            return_value=httpx.Response(200, json=FAILED)
        )
        assert (await async_client.split.wait("split-1")).is_failed()
        raw = await async_client.split.with_raw_response.get_status("split-1")
        assert raw.parse().status == "FAILED"

    async def test_invalid_candidates(self, async_client: AsyncClient) -> None:
        with pytest.raises(ValueError, match="'otro' is implicit"):
            await async_client.split.create(
                url="https://example.com/a.pdf", document_type_code_options=["otro"]
            )


def test_webhook_payload() -> None:
    payload = SplitWebhookPayload.model_validate(
        {**SUCCESS, "original_filename": "bundle.pdf"}
    )
    assert payload.original_filename == "bundle.pdf"
    assert payload.segments is not None and payload.segments[0].index == 0


def test_wait_defaults_to_1800_seconds(
    client: Client, mock_api: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    import docutray._polling as polling

    seen: dict[str, float] = {}
    original = polling.wait_for_completion

    def spy(status: SplitStatus, **kwargs: float) -> SplitStatus:
        seen["timeout"] = kwargs["timeout"]
        return original(status, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(polling, "wait_for_completion", spy)
    mock_api.get("/api/split-async/status/split-1").mock(
        return_value=httpx.Response(200, json=SUCCESS)
    )
    client.split.wait("split-1")
    assert seen["timeout"] == 1800.0


def test_candidates_are_deduplicated_before_the_limit(
    client: Client, mock_api: respx.MockRouter
) -> None:
    route = mock_api.post("/api/split-async").mock(
        return_value=httpx.Response(202, json=ENQUEUED)
    )
    codes = [f"t{i}" for i in range(20)] + ["t0", "t1"]
    client.split.create(
        url="https://example.com/a.pdf", document_type_code_options=codes
    )
    sent = json.loads(route.calls.last.request.content)["document_type_code_options"]
    assert sent == [f"t{i}" for i in range(20)]


def test_nested_metadata_with_a_file_is_rejected_locally(
    client: Client, mock_api: respx.MockRouter
) -> None:
    route = mock_api.post("/api/split-async")
    with pytest.raises(ValueError, match="nested: batch"):
        client.split.create(
            file=b"%PDF-1.4",
            document_type_code_options=CODES,
            document_metadata={"batch": {"id": 1}, "ok": "yes"},
        )
    assert not route.called


def test_wait_with_zero_timeout_is_not_the_default(
    client: Client, mock_api: respx.MockRouter
) -> None:
    mock_api.get("/api/split-async/status/split-1").mock(
        return_value=httpx.Response(200, json=PROCESSING)
    )
    with pytest.raises(APITimeoutError):
        client.split.wait("split-1", poll_interval=0.001, timeout=0)


@pytest.mark.parametrize("interval", [0, -1])
def test_wait_rejects_a_poll_interval_of_zero_or_less(
    client: Client, mock_api: respx.MockRouter, interval: float
) -> None:
    mock_api.get("/api/split-async/status/split-1").mock(
        return_value=httpx.Response(200, json=PROCESSING)
    )
    with pytest.raises(ValueError, match="poll_interval must be greater than 0"):
        client.split.wait("split-1", poll_interval=interval)
