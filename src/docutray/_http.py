"""HTTP transport layer for the DocuTray SDK."""

from __future__ import annotations

import asyncio
import logging
import os
import random
import time
from typing import Any

import httpx

from ._constants import (
    BILLABLE_RETRYABLE_STATUS_CODES,
    DEFAULT_RETRY_CONFIG,
    DEFAULT_TIMEOUT,
    ENV_VAR_LOG,
    RetryConfig,
)
from ._exceptions import (
    APIConnectionError,
    APITimeoutError,
    raise_for_status,
)
from ._files import can_rewind
from ._version import __version__

# Configure logger
logger = logging.getLogger("docutray")


def _is_logging_enabled() -> bool:
    """Check if logging is enabled via environment variable.

    Returns:
        True if DOCUTRAY_LOG is set to a truthy value.
    """
    log_value = os.environ.get(ENV_VAR_LOG, "").lower()
    return log_value in ("1", "true", "yes", "on", "debug")


def build_headers(api_key: str) -> dict[str, str]:
    """Build the default headers for API requests.

    Args:
        api_key: The API key for authentication.

    Returns:
        Dictionary of HTTP headers.

    Note:
        Content-Type is NOT included here because httpx automatically sets
        the correct Content-Type based on the request body:
        - application/json for json= parameter
        - multipart/form-data with boundary for files= parameter
        Setting Content-Type explicitly would break multipart uploads.
    """
    return {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": f"docutray-python/{__version__}",
        "Accept": "application/json",
    }


def calculate_delay(
    attempt: int,
    config: RetryConfig,
    retry_after: float | None = None,
) -> float:
    """Calculate the delay before the next retry attempt.

    Uses exponential backoff with jitter.

    Args:
        attempt: The current attempt number (0-indexed).
        config: The retry configuration.
        retry_after: Optional Retry-After header value in seconds.

    Returns:
        The delay in seconds before the next retry.
    """
    # Calculate exponential backoff
    delay = min(
        config.initial_delay * (config.exponential_base**attempt),
        config.max_delay,
    )

    # Add jitter (random factor between jitter_min and jitter_max of delay)
    jitter_factor = random.uniform(config.jitter_min, config.jitter_max)
    delay += delay * jitter_factor

    # Respect Retry-After header if present
    if retry_after is not None:
        delay = max(delay, retry_after)

    return delay


def should_retry(
    attempt: int,
    config: RetryConfig,
    exception: Exception | None = None,
    status_code: int | None = None,
) -> bool:
    """Determine whether a request should be retried.

    Args:
        attempt: The current attempt number (0-indexed).
        config: The retry configuration.
        exception: The exception that occurred, if any.
        status_code: The HTTP status code, if any.

    Returns:
        True if the request should be retried.
    """
    # Don't retry if we've exhausted retries
    if attempt >= config.max_retries:
        return False

    # Retry connection errors (they have should_retry attribute)
    if isinstance(exception, APIConnectionError):
        return exception.should_retry

    # Retry specific status codes
    if status_code is not None and status_code in config.retryable_status_codes:
        return True

    return False


# Appended to the errors of a billable request that may have reached the server
BILLING_NOTE = (
    "The server may still be processing the document: "
    "sending it again can be billed again."
)

# Answers of a proxy that stopped waiting: the server may still be working
_UNKNOWN_OUTCOME_STATUS_CODES = frozenset({502, 504})

# The request was not sent: no connection was made, or none was free
_NEVER_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)

# Nothing was sent either, but trying again would fail in the same way
_NOT_SENDABLE = (httpx.UnsupportedProtocol, httpx.ProxyError)


def _is_retryable_status(
    attempt: int, config: RetryConfig, status_code: int, billable: bool
) -> bool:
    """Whether a response with this status should be requested again."""
    if billable and status_code not in BILLABLE_RETRYABLE_STATUS_CODES:
        return False
    return should_retry(attempt, config, status_code=status_code)


def _can_resend(files: dict[str, tuple[str, Any, str]] | None) -> bool:
    """Whether the files of a request can be read again to send it again."""
    return all(can_rewind(file) for _, file, _ in (files or {}).values())


def _connection_error(error: httpx.RequestError, billable: bool) -> APIConnectionError:
    """Convert an httpx error to the SDK's.

    The error of a billable request is retryable only when the request was never
    sent. Everything else, unknown errors included, may have started the work.
    """
    error_class = (
        APITimeoutError
        if isinstance(error, httpx.TimeoutException)
        else APIConnectionError
    )
    if not billable or isinstance(error, _NEVER_SENT):
        return error_class(str(error))
    if isinstance(error, _NOT_SENDABLE):
        return error_class(str(error), should_retry=False)
    # Some httpx errors have no message
    reason = (str(error) or type(error).__name__).rstrip(".")
    return error_class(f"{reason}. {BILLING_NOTE}", should_retry=False)


def _get_retry_after(response: httpx.Response) -> float | None:
    """Extract Retry-After header value from response.

    Args:
        response: The HTTP response.

    Returns:
        The Retry-After value in seconds, or None if not present.
    """
    retry_after = response.headers.get("retry-after") or response.headers.get(
        "Retry-After"
    )
    if retry_after is None:
        return None
    try:
        return float(retry_after)
    except (ValueError, TypeError):
        return None


class SyncHTTPClient:
    """Synchronous HTTP client wrapper around httpx with retry support."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout: httpx.Timeout | float | None = None,
        retry_config: RetryConfig | None = None,
    ) -> None:
        """Initialize the sync HTTP client.

        Args:
            api_key: The API key for authentication.
            base_url: The base URL for API requests.
            timeout: Request timeout configuration.
            retry_config: Configuration for retry behavior.
        """
        self._api_key = api_key
        self._base_url = base_url
        self._timeout = timeout if timeout is not None else DEFAULT_TIMEOUT
        self._retry_config = (
            retry_config if retry_config is not None else DEFAULT_RETRY_CONFIG
        )
        self._client: httpx.Client | None = None

    def _ensure_client(self) -> httpx.Client:
        """Ensure the httpx client is initialized.

        Returns:
            The httpx client instance.
        """
        if self._client is None:
            self._client = httpx.Client(
                base_url=self._base_url,
                headers=build_headers(self._api_key),
                timeout=self._timeout,
            )
        return self._client

    def close(self) -> None:
        """Close the HTTP client and release resources."""
        if self._client is not None:
            self._client.close()
            self._client = None

    def request(
        self,
        method: str,
        path: str,
        *,
        max_retries: int | None = None,
        billable: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """Make an HTTP request with automatic retry.

        Args:
            method: The HTTP method.
            path: The request path.
            max_retries: Retry limit for this request only. Defaults to the
                client's configured limit.
            billable: Whether the request starts billable work. If so, it is
                retried only when the server did not start it: failure to
                connect, 429 or 503.
            **kwargs: Additional arguments to pass to httpx.

        Returns:
            The HTTP response.

        Raises:
            APITimeoutError: If the request times out after all retries.
            APIConnectionError: If a connection error occurs after all retries.
            APIError: If the API returns an error response after all retries.
        """
        client = self._ensure_client()
        last_exception: Exception | None = None
        logging_enabled = _is_logging_enabled()
        can_resend = _can_resend(kwargs.get("files"))
        retry_config = (
            self._retry_config
            if max_retries is None
            else self._retry_config.with_max_retries(max_retries)
        )

        for attempt in range(retry_config.max_retries + 1):
            try:
                response = client.request(method, path, **kwargs)

                # Check for HTTP errors
                if not response.is_success:
                    status_code = response.status_code

                    # Check if we should retry
                    if can_resend and _is_retryable_status(
                        attempt, retry_config, status_code, billable
                    ):
                        retry_after = _get_retry_after(response)
                        delay = calculate_delay(attempt, retry_config, retry_after)

                        if logging_enabled:
                            logger.warning(
                                "Request failed with status %d, retrying in %.2fs (attempt %d/%d)",
                                status_code,
                                delay,
                                attempt + 1,
                                retry_config.max_retries + 1,
                            )

                        time.sleep(delay)
                        continue

                    # Not retryable, raise immediately
                    unknown = billable and status_code in _UNKNOWN_OUTCOME_STATUS_CODES
                    raise_for_status(response, note=BILLING_NOTE if unknown else None)

                return response

            except httpx.TimeoutException as e:
                last_exception = _connection_error(e, billable)

                if can_resend and should_retry(
                    attempt, retry_config, exception=last_exception
                ):
                    delay = calculate_delay(attempt, retry_config)

                    if logging_enabled:
                        logger.warning(
                            "Request timed out, retrying in %.2fs (attempt %d/%d)",
                            delay,
                            attempt + 1,
                            retry_config.max_retries + 1,
                        )

                    time.sleep(delay)
                    continue

                raise last_exception from e

            except httpx.RequestError as e:
                last_exception = _connection_error(e, billable)

                if can_resend and should_retry(
                    attempt, retry_config, exception=last_exception
                ):
                    delay = calculate_delay(attempt, retry_config)

                    if logging_enabled:
                        logger.warning(
                            "Connection error: %s, retrying in %.2fs (attempt %d/%d)",
                            str(e),
                            delay,
                            attempt + 1,
                            retry_config.max_retries + 1,
                        )

                    time.sleep(delay)
                    continue

                raise last_exception from e

        # Should not reach here, but just in case
        if last_exception is not None:
            raise last_exception

        raise APIConnectionError("Request failed after all retries")


class AsyncHTTPClient:
    """Asynchronous HTTP client wrapper around httpx with retry support."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        timeout: httpx.Timeout | float | None = None,
        retry_config: RetryConfig | None = None,
    ) -> None:
        """Initialize the async HTTP client.

        Args:
            api_key: The API key for authentication.
            base_url: The base URL for API requests.
            timeout: Request timeout configuration.
            retry_config: Configuration for retry behavior.
        """
        self._api_key = api_key
        self._base_url = base_url
        self._timeout = timeout if timeout is not None else DEFAULT_TIMEOUT
        self._retry_config = (
            retry_config if retry_config is not None else DEFAULT_RETRY_CONFIG
        )
        self._client: httpx.AsyncClient | None = None

    def _ensure_client(self) -> httpx.AsyncClient:
        """Ensure the httpx async client is initialized.

        Returns:
            The httpx async client instance.
        """
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                headers=build_headers(self._api_key),
                timeout=self._timeout,
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client and release resources."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def request(
        self,
        method: str,
        path: str,
        *,
        max_retries: int | None = None,
        billable: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """Make an async HTTP request with automatic retry.

        Args:
            method: The HTTP method.
            path: The request path.
            max_retries: Retry limit for this request only. Defaults to the
                client's configured limit.
            billable: Whether the request starts billable work. If so, it is
                retried only when the server did not start it: failure to
                connect, 429 or 503.
            **kwargs: Additional arguments to pass to httpx.

        Returns:
            The HTTP response.

        Raises:
            APITimeoutError: If the request times out after all retries.
            APIConnectionError: If a connection error occurs after all retries.
            APIError: If the API returns an error response after all retries.
        """
        client = self._ensure_client()
        last_exception: Exception | None = None
        logging_enabled = _is_logging_enabled()
        can_resend = _can_resend(kwargs.get("files"))
        retry_config = (
            self._retry_config
            if max_retries is None
            else self._retry_config.with_max_retries(max_retries)
        )

        for attempt in range(retry_config.max_retries + 1):
            try:
                response = await client.request(method, path, **kwargs)

                # Check for HTTP errors
                if not response.is_success:
                    status_code = response.status_code

                    # Check if we should retry
                    if can_resend and _is_retryable_status(
                        attempt, retry_config, status_code, billable
                    ):
                        retry_after = _get_retry_after(response)
                        delay = calculate_delay(attempt, retry_config, retry_after)

                        if logging_enabled:
                            logger.warning(
                                "Request failed with status %d, retrying in %.2fs (attempt %d/%d)",
                                status_code,
                                delay,
                                attempt + 1,
                                retry_config.max_retries + 1,
                            )

                        await asyncio.sleep(delay)
                        continue

                    # Not retryable, raise immediately
                    unknown = billable and status_code in _UNKNOWN_OUTCOME_STATUS_CODES
                    raise_for_status(response, note=BILLING_NOTE if unknown else None)

                return response

            except httpx.TimeoutException as e:
                last_exception = _connection_error(e, billable)

                if can_resend and should_retry(
                    attempt, retry_config, exception=last_exception
                ):
                    delay = calculate_delay(attempt, retry_config)

                    if logging_enabled:
                        logger.warning(
                            "Request timed out, retrying in %.2fs (attempt %d/%d)",
                            delay,
                            attempt + 1,
                            retry_config.max_retries + 1,
                        )

                    await asyncio.sleep(delay)
                    continue

                raise last_exception from e

            except httpx.RequestError as e:
                last_exception = _connection_error(e, billable)

                if can_resend and should_retry(
                    attempt, retry_config, exception=last_exception
                ):
                    delay = calculate_delay(attempt, retry_config)

                    if logging_enabled:
                        logger.warning(
                            "Connection error: %s, retrying in %.2fs (attempt %d/%d)",
                            str(e),
                            delay,
                            attempt + 1,
                            retry_config.max_retries + 1,
                        )

                    await asyncio.sleep(delay)
                    continue

                raise last_exception from e

        # Should not reach here, but just in case
        if last_exception is not None:
            raise last_exception

        raise APIConnectionError("Request failed after all retries")
