"""Base client classes for the DocuTray SDK."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import httpx

from ._constants import (
    DEFAULT_BASE_URL,
    DEFAULT_MAX_RETRIES,
    DEFAULT_RETRY_CONFIG,
    DEFAULT_SYNC_TIMEOUT,
    DEFAULT_TIMEOUT,
)
from ._exceptions import make_authentication_error
from ._http import AsyncHTTPClient, SyncHTTPClient
from ._utils import get_api_key_from_env, mask_api_key


class BaseClient(ABC):
    """Abstract base class for synchronous DocuTray clients."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: httpx.Timeout | float | None = None,
        max_retries: int | None = None,
    ) -> None:
        """Initialize the client.

        Args:
            api_key: The API key for authentication. If not provided,
                reads from DOCUTRAY_API_KEY environment variable.
            base_url: The base URL for API requests.
            timeout: Request timeout configuration. Can be a single float
                (seconds) or an httpx.Timeout for granular control. It applies
                to every method. The default waits 60 seconds for a response,
                and 600 in ``convert.run()`` and ``identify.run()``.
            max_retries: Maximum number of retry attempts for failed requests.
                Defaults to 2. Requests that start billable work are retried
                only when the server did not start it.

        Raises:
            AuthenticationError: If no API key is provided or found.
        """
        resolved_api_key = api_key if api_key is not None else get_api_key_from_env()
        if resolved_api_key is None:
            raise make_authentication_error(
                "No API key provided. Either pass api_key to the constructor "
                "or set the DOCUTRAY_API_KEY environment variable."
            )

        self._api_key = resolved_api_key
        self._base_url = base_url if base_url is not None else DEFAULT_BASE_URL
        self._has_explicit_timeout = timeout is not None
        self._timeout = timeout if timeout is not None else DEFAULT_TIMEOUT
        self._max_retries = (
            max_retries if max_retries is not None else DEFAULT_MAX_RETRIES
        )

        if self._max_retries < 0:
            raise ValueError("max_retries must be >= 0")

        self._retry_config = DEFAULT_RETRY_CONFIG.with_max_retries(self._max_retries)
        self._http_client: SyncHTTPClient | None = None

    @property
    def _http(self) -> SyncHTTPClient:
        """Get the HTTP client, creating it if necessary."""
        if self._http_client is None:
            self._http_client = SyncHTTPClient(
                api_key=self._api_key,
                base_url=self._base_url,
                timeout=self._timeout,
                retry_config=self._retry_config,
            )
        return self._http_client

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        max_retries: int | None = None,
    ) -> httpx.Response:
        """Make an HTTP request to the API.

        Args:
            method: HTTP method (GET, POST, PUT, DELETE, etc.).
            path: API endpoint path.
            json: JSON body for the request.
            files: Files for multipart upload.
            params: Query parameters.
            data: Form data for multipart requests.
            max_retries: Retry limit for this request only. Defaults to the
                client's ``max_retries``.

        Returns:
            The HTTP response.
        """
        if max_retries is not None and max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        kwargs: dict[str, Any] = {}

        if params:
            # Filter out None values
            kwargs["params"] = {k: v for k, v in params.items() if v is not None}

        if files:
            # Multipart request - don't use json
            kwargs["files"] = files
            if data:
                kwargs["data"] = data
        elif json is not None:
            kwargs["json"] = json

        return self._http.request(method, path, max_retries=max_retries, **kwargs)

    def _post_billable(
        self,
        path: str,
        *,
        sync: bool = False,
        json: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Send a document to be processed, which is billed.

        It is retried only when the server did not start the work.

        Args:
            path: API endpoint path.
            sync: Whether the response carries the result of the document. If
                so, and the client has no explicit timeout, it waits longer.
            json: JSON body for the request.
            files: Files for multipart upload.
            data: Form data for multipart requests.

        Returns:
            The HTTP response.
        """
        kwargs: dict[str, Any] = {}
        if files:
            kwargs["files"] = files
            if data:
                kwargs["data"] = data
        elif json is not None:
            kwargs["json"] = json
        if sync and not self._has_explicit_timeout:
            kwargs["timeout"] = DEFAULT_SYNC_TIMEOUT

        return self._http.request("POST", path, billable=True, **kwargs)

    def close(self) -> None:
        """Close the client and release resources."""
        if self._http_client is not None:
            self._http_client.close()
            self._http_client = None

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}("
            f"api_key={mask_api_key(self._api_key)}, "
            f"base_url={self._base_url!r})"
        )

    @abstractmethod
    def __enter__(self) -> BaseClient:
        """Enter the context manager."""
        ...

    @abstractmethod
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Exit the context manager."""
        ...


class BaseAsyncClient(ABC):
    """Abstract base class for asynchronous DocuTray clients."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: httpx.Timeout | float | None = None,
        max_retries: int | None = None,
    ) -> None:
        """Initialize the async client.

        Args:
            api_key: The API key for authentication. If not provided,
                reads from DOCUTRAY_API_KEY environment variable.
            base_url: The base URL for API requests.
            timeout: Request timeout configuration. Can be a single float
                (seconds) or an httpx.Timeout for granular control. It applies
                to every method. The default waits 60 seconds for a response,
                and 600 in ``convert.run()`` and ``identify.run()``.
            max_retries: Maximum number of retry attempts for failed requests.
                Defaults to 2. Requests that start billable work are retried
                only when the server did not start it.

        Raises:
            AuthenticationError: If no API key is provided or found.
        """
        resolved_api_key = api_key if api_key is not None else get_api_key_from_env()
        if resolved_api_key is None:
            raise make_authentication_error(
                "No API key provided. Either pass api_key to the constructor "
                "or set the DOCUTRAY_API_KEY environment variable."
            )

        self._api_key = resolved_api_key
        self._base_url = base_url if base_url is not None else DEFAULT_BASE_URL
        self._has_explicit_timeout = timeout is not None
        self._timeout = timeout if timeout is not None else DEFAULT_TIMEOUT
        self._max_retries = (
            max_retries if max_retries is not None else DEFAULT_MAX_RETRIES
        )

        if self._max_retries < 0:
            raise ValueError("max_retries must be >= 0")

        self._retry_config = DEFAULT_RETRY_CONFIG.with_max_retries(self._max_retries)
        self._http_client: AsyncHTTPClient | None = None

    @property
    def _http(self) -> AsyncHTTPClient:
        """Get the async HTTP client, creating it if necessary."""
        if self._http_client is None:
            self._http_client = AsyncHTTPClient(
                api_key=self._api_key,
                base_url=self._base_url,
                timeout=self._timeout,
                retry_config=self._retry_config,
            )
        return self._http_client

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        max_retries: int | None = None,
    ) -> httpx.Response:
        """Make an async HTTP request to the API.

        Args:
            method: HTTP method (GET, POST, PUT, DELETE, etc.).
            path: API endpoint path.
            json: JSON body for the request.
            files: Files for multipart upload.
            params: Query parameters.
            data: Form data for multipart requests.
            max_retries: Retry limit for this request only. Defaults to the
                client's ``max_retries``.

        Returns:
            The HTTP response.
        """
        if max_retries is not None and max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        kwargs: dict[str, Any] = {}

        if params:
            # Filter out None values
            kwargs["params"] = {k: v for k, v in params.items() if v is not None}

        if files:
            # Multipart request - don't use json
            kwargs["files"] = files
            if data:
                kwargs["data"] = data
        elif json is not None:
            kwargs["json"] = json

        return await self._http.request(method, path, max_retries=max_retries, **kwargs)

    async def _post_billable(
        self,
        path: str,
        *,
        sync: bool = False,
        json: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Send a document to be processed, which is billed.

        It is retried only when the server did not start the work.

        Args:
            path: API endpoint path.
            sync: Whether the response carries the result of the document. If
                so, and the client has no explicit timeout, it waits longer.
            json: JSON body for the request.
            files: Files for multipart upload.
            data: Form data for multipart requests.

        Returns:
            The HTTP response.
        """
        kwargs: dict[str, Any] = {}
        if files:
            kwargs["files"] = files
            if data:
                kwargs["data"] = data
        elif json is not None:
            kwargs["json"] = json
        if sync and not self._has_explicit_timeout:
            kwargs["timeout"] = DEFAULT_SYNC_TIMEOUT

        return await self._http.request("POST", path, billable=True, **kwargs)

    async def close(self) -> None:
        """Close the client and release resources."""
        if self._http_client is not None:
            await self._http_client.close()
            self._http_client = None

    def __repr__(self) -> str:
        return (
            f"{self.__class__.__name__}("
            f"api_key={mask_api_key(self._api_key)}, "
            f"base_url={self._base_url!r})"
        )

    @abstractmethod
    async def __aenter__(self) -> BaseAsyncClient:
        """Enter the async context manager."""
        ...

    @abstractmethod
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Exit the async context manager."""
        ...
