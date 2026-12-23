"""Raw response wrappers for HTTP debugging access."""

from __future__ import annotations

import json
import warnings
from collections.abc import Callable
from datetime import date
from typing import TYPE_CHECKING, Any, Generic, TypeVar
from urllib.parse import quote

import httpx

from ._types import NOT_GIVEN, NotGiven

if TYPE_CHECKING:
    from ._pagination import AsyncPage, Page
    from .resources.convert import AsyncConvert, Convert
    from .resources.document_types import AsyncDocumentTypes, DocumentTypes
    from .resources.identify import AsyncIdentify, Identify
    from .resources.knowledge_bases import AsyncKnowledgeBases, KnowledgeBases
    from .resources.split import AsyncSplit, Split
    from .resources.steps import AsyncSteps, Steps
    from .types.convert import ConversionResult, ConversionStatus
    from .types.document_type import (
        ConversionMode,
        DocumentType,
        ValidateData,
        ValidationResult,
    )
    from .types.identify import IdentificationResult, IdentificationStatus
    from .types.knowledge_base import KnowledgeBase, SearchResult, SyncResult
    from .types.split import SplitStatus
    from .types.step import StepExecutionStatus

T = TypeVar("T")


class RawResponse(Generic[T]):
    """A wrapper around an HTTP response providing access to raw details.

    This class wraps an httpx.Response and provides convenient access to
    status code, headers, and the ability to parse the response body
    into a typed model.

    Example:
        >>> response = client.convert.with_raw_response.run(
        ...     file=Path("invoice.pdf"),
        ...     document_type_code="invoice"
        ... )
        >>> print(f"Status: {response.status_code}")
        >>> print(f"Request ID: {response.headers.get('x-request-id')}")
        >>> result = response.parse()
        >>> print(result.data)
    """

    def __init__(
        self,
        response: httpx.Response,
        parse_func: Callable[[httpx.Response], T],
    ) -> None:
        """Initialize a RawResponse.

        Args:
            response: The underlying httpx.Response.
            parse_func: Function or callable to parse the response into typed model.
        """
        self._response = response
        self._parse_func = parse_func

    @property
    def status_code(self) -> int:
        """The HTTP status code of the response."""
        return self._response.status_code

    @property
    def headers(self) -> httpx.Headers:
        """The HTTP headers of the response."""
        return self._response.headers

    @property
    def http_response(self) -> httpx.Response:
        """The underlying httpx.Response object."""
        return self._response

    @property
    def content(self) -> bytes:
        """The raw response body as bytes."""
        return self._response.content

    @property
    def text(self) -> str:
        """The response body as a string."""
        return self._response.text

    def json(self) -> Any:
        """Parse the response body as JSON."""
        return self._response.json()

    def parse(self) -> T:
        """Parse the response body into the appropriate typed model.

        Returns:
            The parsed response model.
        """
        return self._parse_func(self._response)


# ============================================================================
# Convert Resource Raw Response Wrappers
# ============================================================================


class ConvertWithRawResponse:
    """Wrapper for Convert resource that returns raw HTTP responses."""

    def __init__(self, convert: Convert) -> None:
        """Initialize the wrapper.

        Args:
            convert: The Convert resource instance.
        """
        self._convert = convert

    def run(
        self,
        *,
        document_type_code: str,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[ConversionResult]:
        """Convert a document and return the raw HTTP response.

        Args:
            document_type_code: The document type code to use for conversion.
            file: File to convert (Path, bytes, or file-like object).
            url: URL of the document to convert (alternative to file).
            file_base64: Base64-encoded document (alternative to file).
            content_type: Content type of the file.
            document_metadata: Additional metadata to include.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
        )
        from .types.convert import ConversionResult

        if file is not None:
            upload = prepare_file_upload(file, content_type=content_type)

            data: dict[str, Any] = {"document_type_code": document_type_code}
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = self._convert._client._post_billable(
                "/api/convert", sync=True, files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._convert._client._post_billable(
                "/api/convert", sync=True, json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._convert._client._post_billable(
                "/api/convert", sync=True, json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: ConversionResult.model_validate(r.json()),
        )

    def run_async(
        self,
        *,
        document_type_code: str,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[ConversionStatus]:
        """Start async conversion and return the raw HTTP response.

        Args:
            document_type_code: The document type code to use for conversion.
            file: File to convert (Path, bytes, or file-like object).
            url: URL of the document to convert (alternative to file).
            file_base64: Base64-encoded document (alternative to file).
            content_type: Content type of the file.
            document_metadata: Additional metadata to include.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
        )
        from .types.convert import ConversionStatus

        if file is not None:
            upload = prepare_file_upload(file, content_type=content_type)

            data: dict[str, Any] = {"document_type_code": document_type_code}
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = self._convert._client._post_billable(
                "/api/convert-async", files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._convert._client._post_billable(
                "/api/convert-async", json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._convert._client._post_billable(
                "/api/convert-async", json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: ConversionStatus.model_validate(r.json()),
        )

    def get_status(self, conversion_id: str) -> RawResponse[ConversionStatus]:
        """Get conversion status and return the raw HTTP response.

        Args:
            conversion_id: The conversion ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.convert import ConversionStatus

        response = self._convert._client._request(
            "GET", f"/api/convert-async/status/{quote(conversion_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: ConversionStatus.model_validate(r.json()),
        )


class AsyncConvertWithRawResponse:
    """Wrapper for AsyncConvert resource that returns raw HTTP responses."""

    def __init__(self, convert: AsyncConvert) -> None:
        """Initialize the wrapper.

        Args:
            convert: The AsyncConvert resource instance.
        """
        self._convert = convert

    async def run(
        self,
        *,
        document_type_code: str,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[ConversionResult]:
        """Convert a document and return the raw HTTP response.

        Args:
            document_type_code: The document type code to use for conversion.
            file: File to convert (Path, bytes, or file-like object).
            url: URL of the document to convert (alternative to file).
            file_base64: Base64-encoded document (alternative to file).
            content_type: Content type of the file.
            document_metadata: Additional metadata to include.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
            read_stream_async,
        )
        from .types.convert import ConversionResult

        if file is not None:
            upload = prepare_file_upload(
                await read_stream_async(file), content_type=content_type
            )

            data: dict[str, Any] = {"document_type_code": document_type_code}
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = await self._convert._client._post_billable(
                "/api/convert", sync=True, files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._convert._client._post_billable(
                "/api/convert", sync=True, json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._convert._client._post_billable(
                "/api/convert", sync=True, json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: ConversionResult.model_validate(r.json()),
        )

    async def run_async(
        self,
        *,
        document_type_code: str,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[ConversionStatus]:
        """Start async conversion and return the raw HTTP response.

        Args:
            document_type_code: The document type code to use for conversion.
            file: File to convert (Path, bytes, or file-like object).
            url: URL of the document to convert (alternative to file).
            file_base64: Base64-encoded document (alternative to file).
            content_type: Content type of the file.
            document_metadata: Additional metadata to include.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
            read_stream_async,
        )
        from .types.convert import ConversionStatus

        if file is not None:
            upload = prepare_file_upload(
                await read_stream_async(file), content_type=content_type
            )

            data: dict[str, Any] = {"document_type_code": document_type_code}
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = await self._convert._client._post_billable(
                "/api/convert-async", files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._convert._client._post_billable(
                "/api/convert-async", json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code"] = document_type_code
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._convert._client._post_billable(
                "/api/convert-async", json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: ConversionStatus.model_validate(r.json()),
        )

    async def get_status(self, conversion_id: str) -> RawResponse[ConversionStatus]:
        """Get conversion status and return the raw HTTP response.

        Args:
            conversion_id: The conversion ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.convert import ConversionStatus

        response = await self._convert._client._request(
            "GET", f"/api/convert-async/status/{quote(conversion_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: ConversionStatus.model_validate(r.json()),
        )


# ============================================================================
# Identify Resource Raw Response Wrappers
# ============================================================================


class IdentifyWithRawResponse:
    """Wrapper for Identify resource that returns raw HTTP responses."""

    def __init__(self, identify: Identify) -> None:
        """Initialize the wrapper.

        Args:
            identify: The Identify resource instance.
        """
        self._identify = identify

    def run(
        self,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[IdentificationResult]:
        """Identify a document and return the raw HTTP response.

        Args:
            file: File to identify (Path, bytes, or file-like object).
            url: URL of the document to identify.
            file_base64: Base64-encoded document.
            content_type: Content type of the file.
            document_type_code_options: Document type codes to choose from. Required
                by the API; must contain at least one code.
            document_metadata: Additional metadata to attach to the identification.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
        )
        from .types.identify import IdentificationResult

        if not document_type_code_options:
            raise ValueError(
                "Must provide document_type_code_options with at least one "
                "document type code"
            )
        if file is not None:
            upload = prepare_file_upload(file, content_type=content_type)
            data: dict[str, Any] = {"image_content_type": upload.content_type}
            data["document_type_code_options"] = json.dumps(document_type_code_options)
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = self._identify._client._post_billable(
                "/api/identify", sync=True, files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._identify._client._post_billable(
                "/api/identify", sync=True, json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._identify._client._post_billable(
                "/api/identify", sync=True, json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: IdentificationResult.model_validate(r.json()),
        )

    def run_async(
        self,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[IdentificationStatus]:
        """Start async identification and return the raw HTTP response.

        Args:
            file: File to identify (Path, bytes, or file-like object).
            url: URL of the document to identify.
            file_base64: Base64-encoded document.
            content_type: Content type of the file.
            document_type_code_options: Document type codes to choose from. Required
                by the API; must contain at least one code.
            document_metadata: Additional metadata to attach to the identification.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
        )
        from .types.identify import IdentificationStatus

        if not document_type_code_options:
            raise ValueError(
                "Must provide document_type_code_options with at least one "
                "document type code"
            )
        if file is not None:
            upload = prepare_file_upload(file, content_type=content_type)
            data: dict[str, Any] = {"image_content_type": upload.content_type}
            data["document_type_code_options"] = json.dumps(document_type_code_options)
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = self._identify._client._post_billable(
                "/api/identify-async", files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._identify._client._post_billable(
                "/api/identify-async", json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._identify._client._post_billable(
                "/api/identify-async", json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: IdentificationStatus.model_validate(r.json()),
        )

    def get_status(self, identification_id: str) -> RawResponse[IdentificationStatus]:
        """Get identification status and return the raw HTTP response.

        Args:
            identification_id: The identification ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.identify import IdentificationStatus

        response = self._identify._client._request(
            "GET", f"/api/identify-async/status/{quote(identification_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: IdentificationStatus.model_validate(r.json()),
        )


class AsyncIdentifyWithRawResponse:
    """Wrapper for AsyncIdentify resource that returns raw HTTP responses."""

    def __init__(self, identify: AsyncIdentify) -> None:
        """Initialize the wrapper.

        Args:
            identify: The AsyncIdentify resource instance.
        """
        self._identify = identify

    async def run(
        self,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[IdentificationResult]:
        """Identify a document and return the raw HTTP response.

        Args:
            file: File to identify (Path, bytes, or file-like object).
            url: URL of the document to identify.
            file_base64: Base64-encoded document.
            content_type: Content type of the file.
            document_type_code_options: Document type codes to choose from. Required
                by the API; must contain at least one code.
            document_metadata: Additional metadata to attach to the identification.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
            read_stream_async,
        )
        from .types.identify import IdentificationResult

        if not document_type_code_options:
            raise ValueError(
                "Must provide document_type_code_options with at least one "
                "document type code"
            )
        if file is not None:
            upload = prepare_file_upload(
                await read_stream_async(file), content_type=content_type
            )
            data: dict[str, Any] = {"image_content_type": upload.content_type}
            data["document_type_code_options"] = json.dumps(document_type_code_options)
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = await self._identify._client._post_billable(
                "/api/identify", sync=True, files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._identify._client._post_billable(
                "/api/identify", sync=True, json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._identify._client._post_billable(
                "/api/identify", sync=True, json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: IdentificationResult.model_validate(r.json()),
        )

    async def run_async(
        self,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[IdentificationStatus]:
        """Start async identification and return the raw HTTP response.

        Args:
            file: File to identify (Path, bytes, or file-like object).
            url: URL of the document to identify.
            file_base64: Base64-encoded document.
            content_type: Content type of the file.
            document_type_code_options: Document type codes to choose from. Required
                by the API; must contain at least one code.
            document_metadata: Additional metadata to attach to the identification.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
            read_stream_async,
        )
        from .types.identify import IdentificationStatus

        if not document_type_code_options:
            raise ValueError(
                "Must provide document_type_code_options with at least one "
                "document type code"
            )
        if file is not None:
            upload = prepare_file_upload(
                await read_stream_async(file), content_type=content_type
            )
            data: dict[str, Any] = {"image_content_type": upload.content_type}
            data["document_type_code_options"] = json.dumps(document_type_code_options)
            if document_metadata:
                data["document_metadata"] = json.dumps(document_metadata)
            response = await self._identify._client._post_billable(
                "/api/identify-async", files=upload.files, data=data
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._identify._client._post_billable(
                "/api/identify-async", json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            body["document_type_code_options"] = document_type_code_options
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._identify._client._post_billable(
                "/api/identify-async", json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: IdentificationStatus.model_validate(r.json()),
        )

    async def get_status(
        self, identification_id: str
    ) -> RawResponse[IdentificationStatus]:
        """Get identification status and return the raw HTTP response.

        Args:
            identification_id: The identification ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.identify import IdentificationStatus

        response = await self._identify._client._request(
            "GET", f"/api/identify-async/status/{quote(identification_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: IdentificationStatus.model_validate(r.json()),
        )


# ============================================================================
# DocumentTypes Resource Raw Response Wrappers
# ============================================================================


class DocumentTypesWithRawResponse:
    """Wrapper for DocumentTypes resource that returns raw HTTP responses."""

    def __init__(self, document_types: DocumentTypes) -> None:
        """Initialize the wrapper.

        Args:
            document_types: The DocumentTypes resource instance.
        """
        self._document_types = document_types

    def list(
        self,
        *,
        page: int | None = None,
        limit: int | None = None,
        search: str | None = None,
    ) -> RawResponse[Page[DocumentType]]:
        """List document types and return the raw HTTP response.

        Args:
            page: Page number (1-indexed).
            limit: Number of items per page.
            search: Search term matched against name, ``codeType`` and description.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._pagination import Page
        from .types.document_type import DocumentType
        from .types.shared import Pagination

        params: dict[str, Any] = {}
        if page is not None:
            params["page"] = page
        if limit is not None:
            params["limit"] = limit
        if search is not None:
            params["search"] = search

        response = self._document_types._client._request(
            "GET", "/api/document-types", params=params
        )

        def parse_page(r: httpx.Response) -> Page[DocumentType]:
            data = r.json()
            pagination = Pagination.model_validate(data.get("pagination", {}))
            items = [DocumentType.model_validate(item) for item in data.get("data", [])]
            return Page(
                data=items,
                pagination=pagination,
                fetch_page=lambda p: self._document_types._fetch_page(
                    p, limit=limit, search=search
                ),
            )

        return RawResponse(response, parse_page)

    def get(self, type_id: str) -> RawResponse[DocumentType]:
        """Get a document type and return the raw HTTP response.

        Args:
            type_id: The document type's internal ID (not its ``codeType``).

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.document_type import DocumentType

        response = self._document_types._client._request(
            "GET", f"/api/document-types/{quote(type_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: DocumentType.model_validate(r.json().get("data", r.json())),
        )

    def validate(
        self,
        type_id: str,
        data: ValidateData,
        *,
        dsl_rules: str | None | NotGiven = NOT_GIVEN,
        reference_date: str | date | None = None,
    ) -> RawResponse[ValidationResult]:
        """Validate data against a document type and return the raw HTTP response.

        Args:
            type_id: The document type's internal ID (not its ``codeType``).
            data: The JSON document to validate: an object, or a list for
                root-list documents.
            dsl_rules: Temporary DSL rules for a dry run. They replace the stored
                rules for this call only (JSON Schema still runs); ``None`` or
                ``""`` validates without DSL. Sent with ``?dryRun=true`` and the
                ``{data, dslRules}`` envelope as the body. Omit to use the stored
                rules: the request then carries ``?dryRun=false`` and ``data`` is
                the body as is, so a document whose root keys are exactly
                ``data`` and ``dslRules`` is validated as a document.
            reference_date: The date ``today`` stands for in the DSL rules
                (``date`` or ``"YYYY-MM-DD"``), sent as the ``referenceDate``
                query parameter. Omit to use the current UTC date.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .resources.document_types import _validate_body, _validate_params
        from .types.document_type import ValidationResult

        response = self._document_types._client._request(
            "POST",
            f"/api/document-types/{quote(type_id, safe='')}/validate",
            json=_validate_body(data, dsl_rules),
            params=_validate_params(reference_date, dsl_rules),
        )
        return RawResponse(
            response,
            lambda r: ValidationResult.model_validate(r.json()),
        )

    def create(
        self,
        *,
        name: str,
        code_type: str,
        description: str,
        json_schema: dict[str, Any],
        is_draft: bool | None = None,
        prompt_hints: str | None = None,
        identify_prompt_hints: str | None = None,
        conversion_mode: ConversionMode | None = None,
        keep_property_ordering: bool | None = None,
        bounding_boxes_enabled: bool | None = None,
        conversion_spec: dict[str, Any] | None = None,
        dsl_rules: str | None = None,
        is_public: bool | None = None,
    ) -> RawResponse[DocumentType]:
        """Create a document type and return the raw HTTP response.

        Args:
            name: Document type name.
            code_type: Unique code identifier, prefixed by the API with the
                organization slug when missing.
            description: Document type description.
            json_schema: JSON Schema for document validation.
            is_draft: Whether the document type is a draft.
            prompt_hints: Hints for OCR prompt processing.
            identify_prompt_hints: Hints for document identification prompt.
            conversion_mode: Processing mode.
            keep_property_ordering: Preserve property ordering in schema.
            bounding_boxes_enabled: Also return per-field locations (admin API keys only).
            conversion_spec: Spec mapping extracted JSON to CSV/Excel export columns.
            dsl_rules: DSL validation rules (64 KiB max). Invalid syntax raises
                DSLValidationError.
            is_public: Whether the document type is publicly available.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .resources.document_types import _create_body
        from .types.document_type import DocumentType

        body = _create_body(
            name=name,
            code_type=code_type,
            description=description,
            json_schema=json_schema,
            is_draft=is_draft,
            prompt_hints=prompt_hints,
            identify_prompt_hints=identify_prompt_hints,
            conversion_mode=conversion_mode,
            keep_property_ordering=keep_property_ordering,
            bounding_boxes_enabled=bounding_boxes_enabled,
            conversion_spec=conversion_spec,
            dsl_rules=dsl_rules,
            is_public=is_public,
        )

        response = self._document_types._client._request(
            "POST", "/api/document-types", json=body
        )
        return RawResponse(
            response,
            lambda r: DocumentType.model_validate(r.json().get("data", r.json())),
        )

    def update(
        self,
        type_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        json_schema: dict[str, Any] | None = None,
        is_draft: bool | None = None,
        prompt_hints: str | None = None,
        identify_prompt_hints: str | None = None,
        conversion_mode: ConversionMode | None = None,
        keep_property_ordering: bool | None = None,
        bounding_boxes_enabled: bool | None = None,
        conversion_spec: dict[str, Any] | None | NotGiven = NOT_GIVEN,
        dsl_rules: str | None | NotGiven = NOT_GIVEN,
        is_public: bool | None = None,
    ) -> RawResponse[DocumentType]:
        """Update a document type and return the raw HTTP response.

        Args:
            type_id: The document type's internal ID (not its ``codeType``).
            name: New document type name.
            description: New description.
            json_schema: New JSON Schema.
            is_draft: New draft status.
            prompt_hints: New OCR prompt hints.
            identify_prompt_hints: New identification prompt hints.
            conversion_mode: New processing mode.
            keep_property_ordering: New property ordering setting.
            bounding_boxes_enabled: Also return per-field locations (admin API keys only).
            conversion_spec: New export spec. ``None`` clears it; omit to keep it.
            dsl_rules: New DSL validation rules (64 KiB max). ``None`` or ``""``
                clears them; omit to keep the saved rules. Invalid syntax raises
                DSLValidationError.
            is_public: New public/private flag.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .resources.document_types import _update_body
        from .types.document_type import DocumentType

        body = _update_body(
            name=name,
            description=description,
            json_schema=json_schema,
            is_draft=is_draft,
            prompt_hints=prompt_hints,
            identify_prompt_hints=identify_prompt_hints,
            conversion_mode=conversion_mode,
            keep_property_ordering=keep_property_ordering,
            bounding_boxes_enabled=bounding_boxes_enabled,
            conversion_spec=conversion_spec,
            dsl_rules=dsl_rules,
            is_public=is_public,
        )

        response = self._document_types._client._request(
            "PUT",
            f"/api/document-types/{quote(type_id, safe='')}",
            json=body,
        )
        return RawResponse(
            response,
            lambda r: DocumentType.model_validate(r.json().get("data", r.json())),
        )


class AsyncDocumentTypesWithRawResponse:
    """Wrapper for AsyncDocumentTypes resource that returns raw HTTP responses."""

    def __init__(self, document_types: AsyncDocumentTypes) -> None:
        """Initialize the wrapper.

        Args:
            document_types: The AsyncDocumentTypes resource instance.
        """
        self._document_types = document_types

    async def list(
        self,
        *,
        page: int | None = None,
        limit: int | None = None,
        search: str | None = None,
    ) -> RawResponse[AsyncPage[DocumentType]]:
        """List document types and return the raw HTTP response.

        Args:
            page: Page number (1-indexed).
            limit: Number of items per page.
            search: Search term matched against name, ``codeType`` and description.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._pagination import AsyncPage
        from .types.document_type import DocumentType
        from .types.shared import Pagination

        params: dict[str, Any] = {}
        if page is not None:
            params["page"] = page
        if limit is not None:
            params["limit"] = limit
        if search is not None:
            params["search"] = search

        response = await self._document_types._client._request(
            "GET", "/api/document-types", params=params
        )

        def parse_page(r: httpx.Response) -> AsyncPage[DocumentType]:
            data = r.json()
            pagination = Pagination.model_validate(data.get("pagination", {}))
            items = [DocumentType.model_validate(item) for item in data.get("data", [])]
            return AsyncPage(
                data=items,
                pagination=pagination,
                fetch_page=lambda p: self._document_types._fetch_page(
                    p, limit=limit, search=search
                ),
            )

        return RawResponse(response, parse_page)

    async def get(self, type_id: str) -> RawResponse[DocumentType]:
        """Get a document type and return the raw HTTP response.

        Args:
            type_id: The document type's internal ID (not its ``codeType``).

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.document_type import DocumentType

        response = await self._document_types._client._request(
            "GET", f"/api/document-types/{quote(type_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: DocumentType.model_validate(r.json().get("data", r.json())),
        )

    async def validate(
        self,
        type_id: str,
        data: ValidateData,
        *,
        dsl_rules: str | None | NotGiven = NOT_GIVEN,
        reference_date: str | date | None = None,
    ) -> RawResponse[ValidationResult]:
        """Validate data against a document type and return the raw HTTP response.

        Args:
            type_id: The document type's internal ID (not its ``codeType``).
            data: The JSON document to validate: an object, or a list for
                root-list documents.
            dsl_rules: Temporary DSL rules for a dry run. They replace the stored
                rules for this call only (JSON Schema still runs); ``None`` or
                ``""`` validates without DSL. Sent with ``?dryRun=true`` and the
                ``{data, dslRules}`` envelope as the body. Omit to use the stored
                rules: the request then carries ``?dryRun=false`` and ``data`` is
                the body as is, so a document whose root keys are exactly
                ``data`` and ``dslRules`` is validated as a document.
            reference_date: The date ``today`` stands for in the DSL rules
                (``date`` or ``"YYYY-MM-DD"``), sent as the ``referenceDate``
                query parameter. Omit to use the current UTC date.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .resources.document_types import _validate_body, _validate_params
        from .types.document_type import ValidationResult

        response = await self._document_types._client._request(
            "POST",
            f"/api/document-types/{quote(type_id, safe='')}/validate",
            json=_validate_body(data, dsl_rules),
            params=_validate_params(reference_date, dsl_rules),
        )
        return RawResponse(
            response,
            lambda r: ValidationResult.model_validate(r.json()),
        )

    async def create(
        self,
        *,
        name: str,
        code_type: str,
        description: str,
        json_schema: dict[str, Any],
        is_draft: bool | None = None,
        prompt_hints: str | None = None,
        identify_prompt_hints: str | None = None,
        conversion_mode: ConversionMode | None = None,
        keep_property_ordering: bool | None = None,
        bounding_boxes_enabled: bool | None = None,
        conversion_spec: dict[str, Any] | None = None,
        dsl_rules: str | None = None,
        is_public: bool | None = None,
    ) -> RawResponse[DocumentType]:
        """Create a document type and return the raw HTTP response.

        Args:
            name: Document type name.
            code_type: Unique code identifier, prefixed by the API with the
                organization slug when missing.
            description: Document type description.
            json_schema: JSON Schema for document validation.
            is_draft: Whether the document type is a draft.
            prompt_hints: Hints for OCR prompt processing.
            identify_prompt_hints: Hints for document identification prompt.
            conversion_mode: Processing mode.
            keep_property_ordering: Preserve property ordering in schema.
            bounding_boxes_enabled: Also return per-field locations (admin API keys only).
            conversion_spec: Spec mapping extracted JSON to CSV/Excel export columns.
            dsl_rules: DSL validation rules (64 KiB max). Invalid syntax raises
                DSLValidationError.
            is_public: Whether the document type is publicly available.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .resources.document_types import _create_body
        from .types.document_type import DocumentType

        body = _create_body(
            name=name,
            code_type=code_type,
            description=description,
            json_schema=json_schema,
            is_draft=is_draft,
            prompt_hints=prompt_hints,
            identify_prompt_hints=identify_prompt_hints,
            conversion_mode=conversion_mode,
            keep_property_ordering=keep_property_ordering,
            bounding_boxes_enabled=bounding_boxes_enabled,
            conversion_spec=conversion_spec,
            dsl_rules=dsl_rules,
            is_public=is_public,
        )

        response = await self._document_types._client._request(
            "POST", "/api/document-types", json=body
        )
        return RawResponse(
            response,
            lambda r: DocumentType.model_validate(r.json().get("data", r.json())),
        )

    async def update(
        self,
        type_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        json_schema: dict[str, Any] | None = None,
        is_draft: bool | None = None,
        prompt_hints: str | None = None,
        identify_prompt_hints: str | None = None,
        conversion_mode: ConversionMode | None = None,
        keep_property_ordering: bool | None = None,
        bounding_boxes_enabled: bool | None = None,
        conversion_spec: dict[str, Any] | None | NotGiven = NOT_GIVEN,
        dsl_rules: str | None | NotGiven = NOT_GIVEN,
        is_public: bool | None = None,
    ) -> RawResponse[DocumentType]:
        """Update a document type and return the raw HTTP response.

        Args:
            type_id: The document type's internal ID (not its ``codeType``).
            name: New document type name.
            description: New description.
            json_schema: New JSON Schema.
            is_draft: New draft status.
            prompt_hints: New OCR prompt hints.
            identify_prompt_hints: New identification prompt hints.
            conversion_mode: New processing mode.
            keep_property_ordering: New property ordering setting.
            bounding_boxes_enabled: Also return per-field locations (admin API keys only).
            conversion_spec: New export spec. ``None`` clears it; omit to keep it.
            dsl_rules: New DSL validation rules (64 KiB max). ``None`` or ``""``
                clears them; omit to keep the saved rules. Invalid syntax raises
                DSLValidationError.
            is_public: New public/private flag.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .resources.document_types import _update_body
        from .types.document_type import DocumentType

        body = _update_body(
            name=name,
            description=description,
            json_schema=json_schema,
            is_draft=is_draft,
            prompt_hints=prompt_hints,
            identify_prompt_hints=identify_prompt_hints,
            conversion_mode=conversion_mode,
            keep_property_ordering=keep_property_ordering,
            bounding_boxes_enabled=bounding_boxes_enabled,
            conversion_spec=conversion_spec,
            dsl_rules=dsl_rules,
            is_public=is_public,
        )

        response = await self._document_types._client._request(
            "PUT",
            f"/api/document-types/{quote(type_id, safe='')}",
            json=body,
        )
        return RawResponse(
            response,
            lambda r: DocumentType.model_validate(r.json().get("data", r.json())),
        )


# ============================================================================
# Steps Resource Raw Response Wrappers
# ============================================================================


def _step_metadata(
    document_metadata: dict[str, Any] | None, input_data: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Accept ``input_data``, the former name of ``document_metadata``."""
    if input_data is None:
        return document_metadata
    if document_metadata is not None:
        raise ValueError(
            "Pass only document_metadata: input_data is its deprecated alias"
        )
    warnings.warn(
        "input_data is deprecated: use document_metadata",
        DeprecationWarning,
        stacklevel=3,
    )
    return input_data


class StepsWithRawResponse:
    """Wrapper for Steps resource that returns raw HTTP responses."""

    def __init__(self, steps: Steps) -> None:
        """Initialize the wrapper.

        Args:
            steps: The Steps resource instance.
        """
        self._steps = steps

    def run_async(
        self,
        step_id: str,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_metadata: dict[str, Any] | None = None,
        input_data: dict[str, Any] | None = None,
    ) -> RawResponse[StepExecutionStatus]:
        """Execute a step and return the raw HTTP response.

        Args:
            step_id: The step ID to execute.
            file: File to process (Path, bytes, or file-like object).
            url: URL of the document to process.
            file_base64: Base64-encoded document.
            content_type: Content type of the file.
            document_metadata: Additional metadata to include with the document.
            input_data: Deprecated alias of ``document_metadata``.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            check_flat_metadata,
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
        )
        from .types.step import StepExecutionStatus

        document_metadata = _step_metadata(document_metadata, input_data)
        if file is not None:
            if document_metadata:
                check_flat_metadata(document_metadata)
            upload = prepare_file_upload(file, content_type=content_type)

            data: dict[str, Any] = {}
            if document_metadata:
                # Multipart form data requires JSON-stringified metadata
                data["document_metadata"] = json.dumps(document_metadata)
            response = self._steps._client._post_billable(
                f"/api/steps-async/{quote(step_id, safe='')}",
                files=upload.files,
                data=data if data else None,
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._steps._client._post_billable(
                f"/api/steps-async/{quote(step_id, safe='')}", json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = self._steps._client._post_billable(
                f"/api/steps-async/{quote(step_id, safe='')}", json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: StepExecutionStatus.model_validate(r.json()),
        )

    def get_status(self, execution_id: str) -> RawResponse[StepExecutionStatus]:
        """Get step execution status and return the raw HTTP response.

        Args:
            execution_id: The execution ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.step import StepExecutionStatus

        response = self._steps._client._request(
            "GET", f"/api/steps-async/status/{quote(execution_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: StepExecutionStatus.model_validate(r.json()),
        )


class AsyncStepsWithRawResponse:
    """Wrapper for AsyncSteps resource that returns raw HTTP responses."""

    def __init__(self, steps: AsyncSteps) -> None:
        """Initialize the wrapper.

        Args:
            steps: The AsyncSteps resource instance.
        """
        self._steps = steps

    async def run_async(
        self,
        step_id: str,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_metadata: dict[str, Any] | None = None,
        input_data: dict[str, Any] | None = None,
    ) -> RawResponse[StepExecutionStatus]:
        """Execute a step and return the raw HTTP response.

        Args:
            step_id: The step ID to execute.
            file: File to process (Path, bytes, or file-like object).
            url: URL of the document to process.
            file_base64: Base64-encoded document.
            content_type: Content type of the file.
            document_metadata: Additional metadata to include with the document.
            input_data: Deprecated alias of ``document_metadata``.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._files import (
            check_flat_metadata,
            prepare_base64_upload,
            prepare_file_upload,
            prepare_url_upload,
            read_stream_async,
        )
        from .types.step import StepExecutionStatus

        document_metadata = _step_metadata(document_metadata, input_data)
        if file is not None:
            if document_metadata:
                check_flat_metadata(document_metadata)
            upload = prepare_file_upload(
                await read_stream_async(file), content_type=content_type
            )

            data: dict[str, Any] = {}
            if document_metadata:
                # Multipart form data requires JSON-stringified metadata
                data["document_metadata"] = json.dumps(document_metadata)
            response = await self._steps._client._post_billable(
                f"/api/steps-async/{quote(step_id, safe='')}",
                files=upload.files,
                data=data if data else None,
            )
        elif url is not None:
            body = prepare_url_upload(url, content_type=content_type)
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._steps._client._post_billable(
                f"/api/steps-async/{quote(step_id, safe='')}", json=body
            )
        elif file_base64 is not None:
            body = prepare_base64_upload(file_base64, content_type=content_type)
            if document_metadata:
                body["document_metadata"] = document_metadata
            response = await self._steps._client._post_billable(
                f"/api/steps-async/{quote(step_id, safe='')}", json=body
            )
        else:
            raise ValueError("Must provide one of: file, url, or file_base64")

        return RawResponse(
            response,
            lambda r: StepExecutionStatus.model_validate(r.json()),
        )

    async def get_status(self, execution_id: str) -> RawResponse[StepExecutionStatus]:
        """Get step execution status and return the raw HTTP response.

        Args:
            execution_id: The execution ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.step import StepExecutionStatus

        response = await self._steps._client._request(
            "GET", f"/api/steps-async/status/{quote(execution_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: StepExecutionStatus.model_validate(r.json()),
        )


# ============================================================================
# KnowledgeBases Resource Raw Response Wrappers
# ============================================================================


class KnowledgeBasesWithRawResponse:
    """Wrapper for KnowledgeBases resource that returns raw HTTP responses."""

    def __init__(self, knowledge_bases: KnowledgeBases) -> None:
        """Initialize the wrapper.

        Args:
            knowledge_bases: The KnowledgeBases resource instance.
        """
        self._knowledge_bases = knowledge_bases

    def list(
        self,
        *,
        page: int | None = None,
        limit: int | None = None,
        search: str | None = None,
        is_active: bool | None = None,
    ) -> RawResponse[Page[KnowledgeBase]]:
        """List knowledge bases and return the raw HTTP response.

        Args:
            page: Page number (1-indexed).
            limit: Number of items per page.
            search: Search term to filter by name or description.
            is_active: Filter by active status.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._pagination import Page
        from .types.knowledge_base import KnowledgeBase
        from .types.shared import Pagination

        params: dict[str, Any] = {}
        if page is not None:
            params["page"] = page
        if limit is not None:
            params["limit"] = limit
        if search is not None:
            params["search"] = search
        if is_active is not None:
            params["isActive"] = is_active

        response = self._knowledge_bases._client._request(
            "GET", "/api/knowledge-bases", params=params
        )

        def parse_page(r: httpx.Response) -> Page[KnowledgeBase]:
            data = r.json()
            pagination = Pagination.model_validate(data.get("pagination", {}))
            items = [
                KnowledgeBase.model_validate(item) for item in data.get("data", [])
            ]
            return Page(
                data=items,
                pagination=pagination,
                fetch_page=lambda p: self._knowledge_bases._fetch_page(
                    p, limit=limit, search=search, is_active=is_active
                ),
            )

        return RawResponse(response, parse_page)

    def get(self, knowledge_base_id: str) -> RawResponse[KnowledgeBase]:
        """Get a knowledge base and return the raw HTTP response.

        Args:
            knowledge_base_id: The knowledge base ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.knowledge_base import KnowledgeBase

        response = self._knowledge_bases._client._request(
            "GET", f"/api/knowledge-bases/{quote(knowledge_base_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: KnowledgeBase.model_validate(r.json().get("data", r.json())),
        )

    def search(
        self,
        knowledge_base_id: str,
        *,
        query: str,
        limit: int | None = None,
        similarity_threshold: float | None = None,
        include_metadata: bool | None = None,
    ) -> RawResponse[SearchResult]:
        """Search a knowledge base and return the raw HTTP response.

        Args:
            knowledge_base_id: The knowledge base ID.
            query: Search query text.
            limit: Maximum number of results.
            similarity_threshold: Minimum similarity score.
            include_metadata: Include document metadata.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.knowledge_base import (
            KnowledgeBaseDocument,
            SearchResult,
            SearchResultItem,
        )

        body: dict[str, Any] = {"query": query}
        if limit is not None:
            body["limit"] = limit
        if similarity_threshold is not None:
            body["similarityThreshold"] = similarity_threshold
        if include_metadata is not None:
            body["includeMetadata"] = include_metadata

        response = self._knowledge_bases._client._request(
            "POST",
            f"/api/knowledge-bases/{quote(knowledge_base_id, safe='')}/search",
            json=body,
        )

        def parse_search(r: httpx.Response) -> SearchResult:
            data = r.json()
            items = []
            for item_data in data.get("data", []):
                doc = KnowledgeBaseDocument.model_validate(
                    item_data.get("document", {})
                )
                items.append(
                    SearchResultItem(
                        document=doc, similarity=item_data.get("similarity", 0)
                    )
                )
            return SearchResult(
                data=items,
                query=data.get("query"),
                resultsCount=data.get("resultsCount", len(items)),
            )

        return RawResponse(response, parse_search)

    def sync(
        self,
        knowledge_base_id: str,
        *,
        regenerate_embeddings: bool | None = None,
        force: bool | None = None,
        max_retries: int = 0,
    ) -> RawResponse[SyncResult]:
        """Sync a knowledge base and return the raw HTTP response.

        Args:
            knowledge_base_id: The knowledge base ID.
            regenerate_embeddings: Whether to regenerate existing embeddings.
            force: Force regeneration of all embeddings. The server defaults to ``False``.
            max_retries: Retries for this request. Defaults to ``0``: a timed-out
                sync may still be running on the server, and each retry starts the
                whole sync again (and is billed). For large knowledge bases, create
                the client with a larger ``timeout`` instead of retrying.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.knowledge_base import SyncResult

        body: dict[str, Any] = {}
        if regenerate_embeddings is not None:
            body["regenerateEmbeddings"] = regenerate_embeddings
        if force is not None:
            body["force"] = force

        response = self._knowledge_bases._client._request(
            "POST",
            f"/api/knowledge-bases/{quote(knowledge_base_id, safe='')}/sync",
            json=body if body else None,
            max_retries=max_retries,
        )
        return RawResponse(
            response,
            lambda r: SyncResult.model_validate(r.json().get("data", r.json())),
        )


class AsyncKnowledgeBasesWithRawResponse:
    """Wrapper for AsyncKnowledgeBases resource that returns raw HTTP responses."""

    def __init__(self, knowledge_bases: AsyncKnowledgeBases) -> None:
        """Initialize the wrapper.

        Args:
            knowledge_bases: The AsyncKnowledgeBases resource instance.
        """
        self._knowledge_bases = knowledge_bases

    async def list(
        self,
        *,
        page: int | None = None,
        limit: int | None = None,
        search: str | None = None,
        is_active: bool | None = None,
    ) -> RawResponse[AsyncPage[KnowledgeBase]]:
        """List knowledge bases and return the raw HTTP response.

        Args:
            page: Page number (1-indexed).
            limit: Number of items per page.
            search: Search term to filter by name or description.
            is_active: Filter by active status.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from ._pagination import AsyncPage
        from .types.knowledge_base import KnowledgeBase
        from .types.shared import Pagination

        params: dict[str, Any] = {}
        if page is not None:
            params["page"] = page
        if limit is not None:
            params["limit"] = limit
        if search is not None:
            params["search"] = search
        if is_active is not None:
            params["isActive"] = is_active

        response = await self._knowledge_bases._client._request(
            "GET", "/api/knowledge-bases", params=params
        )

        def parse_page(r: httpx.Response) -> AsyncPage[KnowledgeBase]:
            data = r.json()
            pagination = Pagination.model_validate(data.get("pagination", {}))
            items = [
                KnowledgeBase.model_validate(item) for item in data.get("data", [])
            ]
            return AsyncPage(
                data=items,
                pagination=pagination,
                fetch_page=lambda p: self._knowledge_bases._fetch_page(
                    p, limit=limit, search=search, is_active=is_active
                ),
            )

        return RawResponse(response, parse_page)

    async def get(self, knowledge_base_id: str) -> RawResponse[KnowledgeBase]:
        """Get a knowledge base and return the raw HTTP response.

        Args:
            knowledge_base_id: The knowledge base ID.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.knowledge_base import KnowledgeBase

        response = await self._knowledge_bases._client._request(
            "GET", f"/api/knowledge-bases/{quote(knowledge_base_id, safe='')}"
        )
        return RawResponse(
            response,
            lambda r: KnowledgeBase.model_validate(r.json().get("data", r.json())),
        )

    async def search(
        self,
        knowledge_base_id: str,
        *,
        query: str,
        limit: int | None = None,
        similarity_threshold: float | None = None,
        include_metadata: bool | None = None,
    ) -> RawResponse[SearchResult]:
        """Search a knowledge base and return the raw HTTP response.

        Args:
            knowledge_base_id: The knowledge base ID.
            query: Search query text.
            limit: Maximum number of results.
            similarity_threshold: Minimum similarity score.
            include_metadata: Include document metadata.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.knowledge_base import (
            KnowledgeBaseDocument,
            SearchResult,
            SearchResultItem,
        )

        body: dict[str, Any] = {"query": query}
        if limit is not None:
            body["limit"] = limit
        if similarity_threshold is not None:
            body["similarityThreshold"] = similarity_threshold
        if include_metadata is not None:
            body["includeMetadata"] = include_metadata

        response = await self._knowledge_bases._client._request(
            "POST",
            f"/api/knowledge-bases/{quote(knowledge_base_id, safe='')}/search",
            json=body,
        )

        def parse_search(r: httpx.Response) -> SearchResult:
            data = r.json()
            items = []
            for item_data in data.get("data", []):
                doc = KnowledgeBaseDocument.model_validate(
                    item_data.get("document", {})
                )
                items.append(
                    SearchResultItem(
                        document=doc, similarity=item_data.get("similarity", 0)
                    )
                )
            return SearchResult(
                data=items,
                query=data.get("query"),
                resultsCount=data.get("resultsCount", len(items)),
            )

        return RawResponse(response, parse_search)

    async def sync(
        self,
        knowledge_base_id: str,
        *,
        regenerate_embeddings: bool | None = None,
        force: bool | None = None,
        max_retries: int = 0,
    ) -> RawResponse[SyncResult]:
        """Sync a knowledge base and return the raw HTTP response.

        Args:
            knowledge_base_id: The knowledge base ID.
            regenerate_embeddings: Whether to regenerate existing embeddings.
            force: Force regeneration of all embeddings. The server defaults to ``False``.
            max_retries: Retries for this request. Defaults to ``0``: a timed-out
                sync may still be running on the server, and each retry starts the
                whole sync again (and is billed). For large knowledge bases, create
                the client with a larger ``timeout`` instead of retrying.

        Returns:
            RawResponse wrapping the HTTP response.
        """
        from .types.knowledge_base import SyncResult

        body: dict[str, Any] = {}
        if regenerate_embeddings is not None:
            body["regenerateEmbeddings"] = regenerate_embeddings
        if force is not None:
            body["force"] = force

        response = await self._knowledge_bases._client._request(
            "POST",
            f"/api/knowledge-bases/{quote(knowledge_base_id, safe='')}/sync",
            json=body if body else None,
            max_retries=max_retries,
        )
        return RawResponse(
            response,
            lambda r: SyncResult.model_validate(r.json().get("data", r.json())),
        )


# ============================================================================
# Split Resource Raw Response Wrappers
# ============================================================================


def _split_status_parser(
    split: Split | AsyncSplit,
) -> Callable[[httpx.Response], SplitStatus]:
    from .types.split import SplitStatus

    def parse(response: httpx.Response) -> SplitStatus:
        status = SplitStatus.model_validate(response.json())
        object.__setattr__(status, "_resource", split)
        return status

    return parse


class SplitWithRawResponse:
    """Wrapper for Split resource that returns raw HTTP responses."""

    def __init__(self, split: Split) -> None:
        """Initialize the wrapper.

        Args:
            split: The Split resource instance.
        """
        self._split = split

    def create(
        self,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[SplitStatus]:
        """Start a split and return the raw HTTP response."""
        from .resources.split import SPLIT_PATH, _create_request

        response = self._split._client._post_billable(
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
        return RawResponse(response, _split_status_parser(self._split))

    def get_status(self, split_id: str) -> RawResponse[SplitStatus]:
        """Get the status of a split and return the raw HTTP response."""
        from .resources.split import _status_path

        response = self._split._client._request("GET", _status_path(split_id))
        return RawResponse(response, _split_status_parser(self._split))


class AsyncSplitWithRawResponse:
    """Wrapper for AsyncSplit resource that returns raw HTTP responses."""

    def __init__(self, split: AsyncSplit) -> None:
        """Initialize the wrapper.

        Args:
            split: The AsyncSplit resource instance.
        """
        self._split = split

    async def create(
        self,
        *,
        file: Any = None,
        url: str | None = None,
        file_base64: str | None = None,
        content_type: str | None = None,
        document_type_code_options: list[str],
        document_metadata: dict[str, Any] | None = None,
    ) -> RawResponse[SplitStatus]:
        """Start a split and return the raw HTTP response."""
        from ._files import read_stream_async
        from .resources.split import SPLIT_PATH, _create_request

        response = await self._split._client._post_billable(
            SPLIT_PATH,
            **_create_request(
                file=await read_stream_async(file),
                url=url,
                file_base64=file_base64,
                content_type=content_type,
                document_type_code_options=document_type_code_options,
                document_metadata=document_metadata,
            ),
        )
        return RawResponse(response, _split_status_parser(self._split))

    async def get_status(self, split_id: str) -> RawResponse[SplitStatus]:
        """Get the status of a split and return the raw HTTP response."""
        from .resources.split import _status_path

        response = await self._split._client._request("GET", _status_path(split_id))
        return RawResponse(response, _split_status_parser(self._split))
