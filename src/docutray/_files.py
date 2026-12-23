"""File input preparation utilities for the DocuTray SDK."""

from __future__ import annotations

import asyncio
import base64
import mimetypes
import os
import re
import stat
from io import BytesIO
from pathlib import Path
from typing import IO, Any

from ._types import (
    CONTENT_TYPE_BMP,
    CONTENT_TYPE_GIF,
    CONTENT_TYPE_JPEG,
    CONTENT_TYPE_PDF,
    CONTENT_TYPE_PNG,
    CONTENT_TYPE_TIFF,
    CONTENT_TYPE_WEBP,
    EXTENSION_TO_CONTENT_TYPE,
    FileInput,
)

# Note: The DocuTray API uses "image" as the field name for all document uploads,
# regardless of whether the document is an actual image or a PDF. This naming
# convention is part of the API specification.
_UPLOAD_FIELD_NAME = "image"

# Bytes needed to tell the supported content types apart
_SNIFF_BYTES = 12

_DEFAULT_EXTENSIONS = {
    CONTENT_TYPE_PDF: ".pdf",
    CONTENT_TYPE_JPEG: ".jpg",
    CONTENT_TYPE_PNG: ".png",
    CONTENT_TYPE_GIF: ".gif",
    CONTENT_TYPE_BMP: ".bmp",
    CONTENT_TYPE_WEBP: ".webp",
    CONTENT_TYPE_TIFF: ".tiff",
}


def detect_content_type(path: Path) -> str:
    """Detect content type from file extension.

    Args:
        path: Path to the file.

    Returns:
        The detected content type, or application/octet-stream if unknown.
    """
    suffix = path.suffix.lower()
    if suffix in EXTENSION_TO_CONTENT_TYPE:
        return EXTENSION_TO_CONTENT_TYPE[suffix]

    # Fall back to mimetypes library
    mime_type, _ = mimetypes.guess_type(str(path))
    return mime_type or "application/octet-stream"


def sniff_content_type(data: bytes) -> str | None:
    """Detect a supported content type from the first bytes of a file.

    Args:
        data: The file contents, or at least its first 12 bytes.

    Returns:
        The content type, or None if it is not a supported one.
    """
    if data.startswith(b"%PDF-"):
        return CONTENT_TYPE_PDF
    if data.startswith(b"\x89PNG"):
        return CONTENT_TYPE_PNG
    if data.startswith(b"\xff\xd8\xff"):
        return CONTENT_TYPE_JPEG
    if data.startswith(b"GIF8"):
        return CONTENT_TYPE_GIF
    if data.startswith(b"BM"):
        return CONTENT_TYPE_BMP
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return CONTENT_TYPE_WEBP
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return CONTENT_TYPE_TIFF
    return None


def can_rewind(file: Any) -> bool:
    """Whether a file object can be read again from the start."""
    try:
        file.seek(file.tell())
    except (AttributeError, OSError, ValueError):
        return False
    return True


class _BufferedStream(BytesIO):
    """The contents of a stream, with the name of its file object."""

    name: Any = None


def _is_stream(file: Any) -> bool:
    """Whether a file object is a pipe, a socket or a terminal."""
    try:
        descriptor = file.fileno()
    except (AttributeError, OSError):
        return False
    try:
        return not stat.S_ISREG(os.fstat(descriptor).st_mode)
    except OSError:
        # On Windows, the descriptor of a socket is not a file descriptor
        return True


def read_stream(file: Any) -> Any:
    """Read a pipe or a socket into memory; return any other input unchanged.

    httpx takes the size of a file from its descriptor, which is 0 in a pipe.

    Raises:
        ValueError: If the stream is non-blocking and has no data yet.
    """
    if not _is_stream(file):
        return file
    chunks = []
    # Without a size: a download that was cut raises an error only in this case
    while chunk := file.read():
        chunks.append(chunk)
    if chunk is None:
        raise ValueError(
            "The file is a non-blocking stream that has not ended and has no data "
            "available. Read it to the end and pass the bytes."
        )
    stream = _BufferedStream(b"".join(chunks))
    stream.name = getattr(file, "name", None)
    return stream


async def read_stream_async(file: Any) -> Any:
    """Like ``read_stream()``, without blocking the event loop."""
    if not _is_stream(file):
        return file
    return await asyncio.to_thread(read_stream, file)


def _peek(file: IO[bytes]) -> bytes:
    """Read the first bytes of a file object, leaving its position unchanged.

    Returns no bytes when the object cannot go back.
    """
    try:
        position = file.tell()
        file.seek(0)
        try:
            head = file.read(_SNIFF_BYTES)
        finally:
            file.seek(position)
    except (AttributeError, OSError, ValueError):
        return b""
    return head if isinstance(head, bytes) else b""


def _describe(name: str | None, head: bytes) -> tuple[str, str]:
    """Choose the filename and content type of a file without a content type."""
    detected = sniff_content_type(head)
    if name:
        by_extension = EXTENSION_TO_CONTENT_TYPE.get(Path(name).suffix.lower())
        return name, detected or by_extension or CONTENT_TYPE_PDF
    if detected is None:
        return "document", CONTENT_TYPE_PDF
    return f"document{_DEFAULT_EXTENSIONS[detected]}", detected


class FileUpload:
    """Result of preparing a file for multipart upload.

    Attributes:
        files: Dictionary for httpx files parameter.
        content_type: The detected or provided content type.
    """

    def __init__(
        self,
        files: dict[str, tuple[str, Any, str]],
        content_type: str,
    ) -> None:
        self.files: dict[str, tuple[str, Any, str]] = files
        self.content_type = content_type


def prepare_file_upload(
    file: FileInput,
    *,
    content_type: str | None = None,
    filename: str | None = None,
) -> FileUpload:
    """Prepare a file for multipart upload.

    Note:
        When passing a file-like object (BinaryIO), be aware that:
        - The object will be read during the request (consumed)
        - The SDK does not close user-provided file objects
        - File position is not reset after reading
        - A pipe or a socket is read into memory
        - Other objects that cannot seek are sent in parts, and only once: the
          request is not retried

    Args:
        file: File input - Path, bytes, or file-like object.
        content_type: Content type override. If not provided, a Path uses its
            extension. Bytes and file-like objects use their first bytes or, if
            those are not of a known type, the extension of the filename.
            ``application/pdf`` if both are unknown.
        filename: Filename override. If not provided, it is the name of the Path
            or file object, or ``document`` with the extension of the detected type.

    Returns:
        A FileUpload object with files dict and data dict for httpx.
    """
    file_obj: IO[bytes]
    detected_filename: str
    detected_content_type: str

    if isinstance(file, Path):
        # Read file from path
        file_obj = BytesIO(file.read_bytes())
        detected_filename = file.name
        detected_content_type = content_type or detect_content_type(file)
    elif isinstance(file, bytes):
        # Wrap bytes in BytesIO
        file_obj = BytesIO(file)
        detected_filename, detected_content_type = _describe(
            filename, b"" if content_type else file[:_SNIFF_BYTES]
        )
    else:
        # Assume file-like object (BinaryIO)
        file_obj = read_stream(file)
        file_name_attr = getattr(file, "name", None)
        name = filename or (file_name_attr if isinstance(file_name_attr, str) else None)
        if name:
            # The local folders are not sent
            name = re.split(r"[/\\]", name)[-1]
        detected_filename, detected_content_type = _describe(
            name, b"" if content_type else _peek(file_obj)
        )

    # Use provided overrides
    final_filename = filename or detected_filename
    final_content_type = content_type or detected_content_type

    files = {_UPLOAD_FIELD_NAME: (final_filename, file_obj, final_content_type)}
    return FileUpload(files=files, content_type=final_content_type)


def check_flat_metadata(metadata: dict[str, Any]) -> None:
    """With a file upload (multipart) the API accepts only primitive values."""
    nested = [
        key
        for key, value in metadata.items()
        if value is not None and not isinstance(value, str | int | float | bool)
    ]
    if nested:
        raise ValueError(
            "With file=, document_metadata values must be strings, numbers, "
            f"booleans or None (nested: {', '.join(nested)}). Send nested "
            "metadata with url= or file_base64=."
        )


def prepare_url_upload(
    url: str,
    *,
    content_type: str | None = None,
) -> dict[str, Any]:
    """Prepare a URL for JSON upload.

    Args:
        url: URL of the file to process.
        content_type: Content type override. Auto-detected by server if not provided.

    Returns:
        A dictionary with the URL and optional content type for JSON body.
    """
    result: dict[str, Any] = {"image_url": url}
    if content_type:
        result["image_content_type"] = content_type
    return result


def prepare_base64_upload(
    file_base64: str,
    *,
    content_type: str | None = None,
) -> dict[str, Any]:
    """Prepare base64-encoded data for JSON upload.

    Args:
        file_base64: Base64-encoded file data. Can include data URI prefix.
        content_type: Content type override. Required if data URI prefix not present.

    Returns:
        A dictionary with the base64 data and content type for JSON body.
    """
    result: dict[str, Any] = {"image_base64": file_base64}

    # Check if it's a data URI with embedded content type
    if file_base64.startswith("data:"):
        # Format: data:image/jpeg;base64,xxxxx
        # Content type is embedded, no need to add separately
        pass
    elif content_type:
        result["image_content_type"] = content_type

    return result


def encode_file_to_base64(file: FileInput) -> str:
    """Encode a file to base64 string.

    Args:
        file: File input - Path, bytes, or file-like object.

    Returns:
        Base64-encoded string of the file contents.
    """
    if isinstance(file, Path):
        data = file.read_bytes()
    elif isinstance(file, bytes):
        data = file
    else:
        # File-like object
        data = file.read()

    return base64.b64encode(data).decode("ascii")
