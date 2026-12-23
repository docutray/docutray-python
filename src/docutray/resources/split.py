"""Split resource: one file with several documents into typed segments."""

from __future__ import annotations

import json
from functools import cached_property
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from .._files import (
    check_flat_metadata,
    prepare_base64_upload,
    prepare_file_upload,
    prepare_url_upload,
    read_stream_async,
)
from .._types import FileInput
from ..types.split import SplitStatus

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from .._base_client import BaseAsyncClient, BaseClient

SPLIT_MAX_CANDIDATES = 20
"""Most candidate document types a split accepts."""

SPLIT_PATH = "/api/split-async"


def _status_path(split_id: str) -> str:
    return f"{SPLIT_PATH}/status/{quote(split_id, safe='')}"


def _check_candidates(codes: list[str]) -> list[str]:
    """The candidates without repeats, in order; rejects what the API would reject.

    The API counts distinct codes, so repeats are removed before the 20 limit
    (and the deduplicated list is what gets sent).
    """
    codes = list(dict.fromkeys(codes))
    if not codes:
        raise ValueError(
            "Must provide document_type_code_options with at least one "
            "document type code"
        )
    if len(codes) > SPLIT_MAX_CANDIDATES:
        raise ValueError(
            f"document_type_code_options accepts at most {SPLIT_MAX_CANDIDATES} "
            f"codes, got {len(codes)}"
        )
    if "otro" in codes:
        raise ValueError(
            "'otro' is implicit: do not include it in document_type_code_options"
        )
    return codes


def _check_arguments(
    file: FileInput | None,
    document_type_code_options: list[str],
    document_metadata: dict[str, Any] | None,
) -> list[str]:
    """Check the arguments and return the candidates without duplicates."""
    if file is not None and document_metadata:
        check_flat_metadata(document_metadata)
    return _check_candidates(document_type_code_options)


def _create_request(
    *,
    file: FileInput | None,
    url: str | None,
    file_base64: str | None,
    content_type: str | None,
    document_type_code_options: list[str],
    document_metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    """Keyword arguments for ``_post_billable(SPLIT_PATH, ...)``."""
    document_type_code_options = _check_arguments(
        file, document_type_code_options, document_metadata
    )
    if file is not None:
        upload = prepare_file_upload(file, content_type=content_type)
        data: dict[str, Any] = {
            "image_content_type": upload.content_type,
            "document_type_code_options": json.dumps(document_type_code_options),
        }
        if document_metadata:
            data["document_metadata"] = json.dumps(document_metadata)
        return {"files": upload.files, "data": data}
    if url is not None:
        body = prepare_url_upload(url, content_type=content_type)
    elif file_base64 is not None:
        body = prepare_base64_upload(file_base64, content_type=content_type)
    else:
        raise ValueError("Must provide one of: file, url, or file_base64")
    body["document_type_code_options"] = document_type_code_options
    if document_metadata:
        body["document_metadata"] = document_metadata
    return {"json": body}


async def _create_request_async(
    *,
    file: FileInput | None,
    document_type_code_options: list[str],
    document_metadata: dict[str, Any] | None,
    **source: str | None,
) -> dict[str, Any]:
    """Like ``_create_request()``, reading a pipe without blocking the event loop."""
    # Before reading: a pipe can only be read once
    _check_arguments(file, document_type_code_options, document_metadata)
    return _create_request(
        file=await read_stream_async(file),
        document_type_code_options=document_type_code_options,
        document_metadata=document_metadata,
        url=source["url"],
        file_base64=source["file_base64"],
        content_type=source["content_type"],
    )


class Split:
    """Split a file that holds several documents into typed segments.

    Split is asynchronous only and does not extract data: crop each segment
    with :func:`docutray.split.crop_segment` and convert it.

    Example:
        >>> split = client.split.create(
        ...     file=Path("bundle.pdf"),
        ...     document_type_code_options=["factura", "boleta"],
        ... )
        >>> result = split.wait()
        >>> if result.is_success():
        ...     for segment in result.segments or []:
        ...         print(segment.pages.start, segment.document_type.code)
    """

    def __init__(self, client: BaseClient) -> None:
        """Initialize the Split resource.

        Args:
            client: The parent client instance.
        """
        self._client = client

    def create(
        self,
        *,
        file: FileInput | None = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> SplitStatus:
        """Start a split.

        Args:
            file: File to split (Path, bytes, or file-like object). PDF up to 100
                pages, or a single-page image.
            url: Public URL of the file (alternative to file).
            file_base64: Base64-encoded file, or a data URI (alternative to file).
            content_type: Content type of the file. Auto-detected if not provided.
            document_type_code_options: 1 to 20 candidate document type codes,
                without ``otro`` (it is always a candidate).
            document_metadata: JSON object returned as-is in the status and the
                ``SPLIT_*`` webhooks, up to 64 KB. The key ``_split`` is reserved.
                With ``file=`` (multipart) its values must be strings, numbers,
                booleans or ``None``; nested values need ``url=`` or
                ``file_base64=``.

        Returns:
            The queued split (``status == "ENQUEUED"``); call ``wait()`` on it.

        Raises:
            ValueError: If no file input is given or the candidates are invalid.
            PermissionDeniedError: If some candidates are not accessible.
        """
        response = self._client._post_billable(
            SPLIT_PATH,
            **_create_request(
                file=file,
                url=url,
                file_base64=file_base64,
                content_type=content_type,
                document_type_code_options=document_type_code_options,
                document_metadata=document_metadata,
            ),
        )
        return self._bind(SplitStatus.model_validate(response.json()))

    def get_status(self, split_id: str) -> SplitStatus:
        """Get the status of a split and, on ``SUCCESS``, its segments.

        Args:
            split_id: The ``split_id`` returned by :meth:`create`.
        """
        response = self._client._request("GET", _status_path(split_id))
        return self._bind(SplitStatus.model_validate(response.json()))

    def wait(
        self,
        split_id: str,
        *,
        poll_interval: float | None = None,
        timeout: float | None = None,
        on_status: Callable[[SplitStatus], None] | None = None,
    ) -> SplitStatus:
        """Poll a split until ``SUCCESS`` or ``FAILED`` and return that status.

        Useful when only the ``split_id`` is at hand (for example in a webhook
        handler). A failed split is returned, not raised.

        ``timeout`` defaults to 1800 seconds (30 minutes), longer than for
        conversions: a split of 100 pages can take over 25 minutes. A timeout
        does not cancel the split: call ``wait(split_id)`` again to resume,
        never ``create()`` again (that starts and bills a second split).

        Raises:
            APITimeoutError: If the split doesn't finish within timeout.
        """
        return self.get_status(split_id).wait(
            poll_interval=poll_interval, timeout=timeout, on_status=on_status
        )

    def _bind(self, status: SplitStatus) -> SplitStatus:
        object.__setattr__(status, "_resource", self)
        return status

    @cached_property
    def with_raw_response(self) -> SplitWithRawResponse:
        """Access methods that return raw HTTP responses."""
        return SplitWithRawResponse(self)


class AsyncSplit:
    """Split a file into typed segments (async client).

    Example:
        >>> async with AsyncClient() as client:
        ...     split = await client.split.create(
        ...         file=Path("bundle.pdf"), document_type_code_options=["factura"]
        ...     )
        ...     result = await split.wait_async()
    """

    def __init__(self, client: BaseAsyncClient) -> None:
        """Initialize the AsyncSplit resource.

        Args:
            client: The parent async client instance.
        """
        self._client = client

    async def create(
        self,
        *,
        file: FileInput | None = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> SplitStatus:
        """Start a split. See :meth:`Split.create`."""
        response = await self._client._post_billable(
            SPLIT_PATH,
            **await _create_request_async(
                file=file,
                url=url,
                file_base64=file_base64,
                content_type=content_type,
                document_type_code_options=document_type_code_options,
                document_metadata=document_metadata,
            ),
        )
        return self._bind(SplitStatus.model_validate(response.json()))

    async def get_status(self, split_id: str) -> SplitStatus:
        """Get the status of a split. See :meth:`Split.get_status`."""
        response = await self._client._request("GET", _status_path(split_id))
        return self._bind(SplitStatus.model_validate(response.json()))

    async def wait(
        self,
        split_id: str,
        *,
        poll_interval: float | None = None,
        timeout: float | None = None,
        on_status: Callable[[SplitStatus], None]
        | Callable[[SplitStatus], Awaitable[None]]
        | None = None,
    ) -> SplitStatus:
        """Poll a split until it finishes. See :meth:`Split.wait`."""
        status = await self.get_status(split_id)
        return await status.wait_async(
            poll_interval=poll_interval, timeout=timeout, on_status=on_status
        )

    def _bind(self, status: SplitStatus) -> SplitStatus:
        object.__setattr__(status, "_resource", self)
        return status

    @cached_property
    def with_raw_response(self) -> AsyncSplitWithRawResponse:
        """Access methods that return raw HTTP responses."""
        return AsyncSplitWithRawResponse(self)


# Import here to avoid circular imports
from .._response import (  # noqa: E402
    AsyncSplitWithRawResponse,
    SplitWithRawResponse,
)
