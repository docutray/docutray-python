"""Types for split operations (one file with several documents into segments)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from ..resources.split import AsyncSplit, Split

SplitStatusType = Literal["ENQUEUED", "PROCESSING", "SUCCESS", "FAILED"]
"""Status of a split. A split ends in ``SUCCESS`` or ``FAILED`` (not ``ERROR``)."""

SplitConfidenceLevel = Literal["high", "medium", "low"]
"""Confidence of a segment: the lowest among its parts."""


class SplitBox(BaseModel):
    """A box on a page as displayed, from 0 to 1, origin at the top-left corner.

    PDF rotation and crop box are applied, and EXIF orientation for images. The
    box has no margin: add one before cropping (see
    :func:`docutray.split.expand_box`).
    """

    # Frozen, so it is hashable (SegmentPiece and sets of boxes).
    model_config = ConfigDict(extra="allow", frozen=True)

    x0: float
    y0: float
    x1: float
    y1: float

    def is_full_page(self) -> bool:
        """``True`` for ``{x0: 0, y0: 0, x1: 1, y1: 1}``."""
        return self.x0 == 0 and self.y0 == 0 and self.x1 == 1 and self.y1 == 1


class SplitRegion(BaseModel):
    """**Beta.** One part of a segment on one page."""

    model_config = ConfigDict(extra="allow")

    page: int
    """1-based page number."""

    box: SplitBox
    """Where the part is on the page."""


class SplitSegmentDocumentType(BaseModel):
    """The document type of a segment."""

    model_config = ConfigDict(extra="allow")

    code: str
    """One of the candidates sent with the split, or ``otro``."""

    name: str
    """Name of the document type."""

    confidence_level: SplitConfidenceLevel
    """The lowest confidence among the parts of the segment."""

    evidence: str | None = None
    """Why a new document starts where the segment starts."""


class SplitPages(BaseModel):
    """First and last page of a segment, 1-based and inclusive."""

    model_config = ConfigDict(extra="allow")

    start: int
    end: int


class SplitSegmentFlags(BaseModel):
    """Flags of a segment."""

    model_config = ConfigDict(extra="allow")

    multiple_documents_on_page: bool
    """``True`` when a page of the segment has more than one part (region)."""


class SplitSegment(BaseModel):
    """One document found in the file.

    Segments follow the file in order and cover every page; two consecutive
    segments can share their border page.
    """

    model_config = ConfigDict(extra="allow")

    index: int
    """Position of the segment, starting at 0."""

    document_type: SplitSegmentDocumentType
    pages: SplitPages

    regions: list[SplitRegion] | None = None
    """**Beta.** Where the segment is on each of its pages, or ``None`` when no
    location is known. A page without a region is never shared: send it whole."""

    flags: SplitSegmentFlags


def _poll_interval(value: float | None) -> float:
    """The polling interval: the default when omitted, and never 0 or less.

    A zero interval polls without pause and runs into the rate limit of the
    status endpoint; ``timeout=0`` stays valid (one status check).
    """
    from .._constants import DEFAULT_POLL_INTERVAL

    if value is None:
        return DEFAULT_POLL_INTERVAL
    if value <= 0:
        raise ValueError(f"poll_interval must be greater than 0 seconds, got {value}")
    return value


class SplitStatus(BaseModel):
    """Status of a split.

    Returned by ``split.create()`` (``status == "ENQUEUED"``, with ``status_url``)
    and by ``split.get_status()`` (with ``segments`` on ``SUCCESS`` and ``error``
    on ``FAILED``).
    """

    model_config = ConfigDict(extra="allow")

    split_id: str
    """Unique split ID."""

    status: SplitStatusType
    """Current status."""

    status_url: str | None = None
    """URL of the status endpoint (in the response of ``create()``)."""

    page_count: int | None = None
    """Pages of the file."""

    document_type_code_options: list[str] | None = None
    """The candidates sent with the split (without the implicit ``otro``)."""

    document_metadata: dict[str, Any] | None = None
    """The ``document_metadata`` sent with the split, as-is."""

    request_timestamp: datetime | None = None
    response_timestamp: datetime | None = None
    """Present when the status is ``SUCCESS`` or ``FAILED``."""

    segments: list[SplitSegment] | None = None
    """Present when the status is ``SUCCESS``."""

    error: str | None = None
    """Present when the status is ``FAILED``."""

    # Internal reference to the resource for polling
    _resource: Split | AsyncSplit | None = None

    def is_complete(self) -> bool:
        """Check if the split reached a final status (``SUCCESS`` or ``FAILED``)."""
        return self.status in ("SUCCESS", "FAILED")

    def is_success(self) -> bool:
        """Check if the split succeeded."""
        return self.status == "SUCCESS"

    def is_failed(self) -> bool:
        """Check if the split failed."""
        return self.status == "FAILED"

    def wait(
        self,
        *,
        poll_interval: float | None = None,
        timeout: float | None = None,
        on_status: Callable[[SplitStatus], None] | None = None,
    ) -> SplitStatus:
        """Wait for the split to finish by polling.

        Args:
            poll_interval: Seconds between status checks. Defaults to 2.0; must
                be greater than 0 (0 would poll without pause into the rate limit).
            timeout: Maximum seconds to wait. Defaults to 1800.0 (30 minutes):
                a split of 100 pages can take over 25 minutes. A timeout does
                not cancel the split: resume with ``client.split.wait(split_id)``,
                never with a new ``create()`` (it would be billed again).
            on_status: Optional callback invoked with each status update.

        Returns:
            The final status. A failed split is returned with
            ``status == "FAILED"`` (check ``is_failed()``); it is not raised.

        Raises:
            APITimeoutError: If the split doesn't finish within timeout.
            ValueError: If this status wasn't created by the split resource.
        """
        from .._constants import DEFAULT_SPLIT_POLL_TIMEOUT
        from .._polling import wait_for_completion

        return wait_for_completion(
            self,
            poll_interval=_poll_interval(poll_interval),
            timeout=DEFAULT_SPLIT_POLL_TIMEOUT if timeout is None else timeout,
            on_status=on_status,
        )

    async def wait_async(
        self,
        *,
        poll_interval: float | None = None,
        timeout: float | None = None,
        on_status: Callable[[SplitStatus], None]
        | Callable[[SplitStatus], Awaitable[None]]
        | None = None,
    ) -> SplitStatus:
        """Wait for the split to finish by polling (async version).

        Args:
            poll_interval: Seconds between status checks. Defaults to 2.0; must
                be greater than 0 (0 would poll without pause into the rate limit).
            timeout: Maximum seconds to wait. Defaults to 1800.0 (30 minutes):
                a split of 100 pages can take over 25 minutes. A timeout does
                not cancel the split: resume with ``client.split.wait(split_id)``,
                never with a new ``create()`` (it would be billed again).
            on_status: Optional callback (sync or async) invoked with each update.

        Returns:
            The final status; a failed split is returned, not raised.

        Raises:
            APITimeoutError: If the split doesn't finish within timeout.
        """
        from .._constants import DEFAULT_SPLIT_POLL_TIMEOUT
        from .._polling import wait_for_completion_async

        return await wait_for_completion_async(
            self,
            poll_interval=_poll_interval(poll_interval),
            timeout=DEFAULT_SPLIT_POLL_TIMEOUT if timeout is None else timeout,
            on_status=on_status,
        )
