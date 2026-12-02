"""Crop each segment of a split into its own file, ready for ``client.convert``.

Cropping needs the optional ``split`` extra (pypdf, pypdfium2, Pillow and
cryptography, which pypdf needs to read AES-encrypted PDFs such as those with
only an owner password)::

    pip install "docutray[split]"

:func:`expand_box` and :func:`segment_pieces` need none of them, and neither
does a segment of an image that covers the whole image. The dependencies are
imported the first time a crop needs them; when they are missing,
:func:`crop_segment` raises an :class:`ImportError` that says what to install.

Example:
    >>> from pathlib import Path
    >>> from docutray import Client
    >>> from docutray.split import crop_segment
    >>>
    >>> client = Client()
    >>> path = Path("bundle.pdf")
    >>> split = client.split.create(
    ...     file=path, document_type_code_options=["factura", "boleta"]
    ... )
    >>> # Keep split.split_id: after a timeout, resume with
    >>> # client.split.wait(split.split_id), never with a second create().
    >>> result = split.wait()
    >>> if result.is_failed():
    ...     raise RuntimeError(f"Split failed: {result.error}")
    >>> conversions = []
    >>> for segment in result.segments or []:
    ...     if segment.document_type.code == "otro":
    ...         continue
    ...     crop = crop_segment(path, segment)
    ...     conversions.append(
    ...         client.convert.run_async(
    ...             file=crop.as_file(),  # bytes named segment-<index>-<code>.<ext>
    ...             content_type=crop.content_type,
    ...             document_type_code=segment.document_type.code,
    ...             document_metadata={
    ...                 "split_id": result.split_id,
    ...                 "segment_index": segment.index,
    ...             },
    ...         )
    ...     )
    >>> for conversion in conversions:
    ...     final = conversion.wait()
    ...     print(final.status, final.data)
"""

from __future__ import annotations

import io
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, Literal

from .types.split import SplitBox, SplitSegment

if TYPE_CHECKING:
    from PIL.Image import Image

__all__ = [
    "SPLIT_CROP_MARGIN",
    "SPLIT_RENDER_DPI",
    "CroppedSegment",
    "SegmentPiece",
    "crop_segment",
    "expand_box",
    "segment_pieces",
]

SPLIT_CROP_MARGIN = 0.02
"""Margin added on each side of a region: 2 % of the page width and height."""

SPLIT_RENDER_DPI = 200
"""Resolution at which PDF pages are rendered to crop them by region."""

INSTALL_HINT = 'pip install "docutray[split]"'

# PDFium is not thread-safe: every use of pypdfium2 in this module holds it.
_PDFIUM_LOCK = threading.Lock()

_EXTENSIONS = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/webp": ".webp",
    "image/tiff": ".tiff",
}
_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".webp": "image/webp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


def expand_box(box: SplitBox, margin: float = SPLIT_CROP_MARGIN) -> SplitBox:
    """The region plus a margin on each side, kept inside the page.

    Each coordinate is clamped to [0, 1]. The boxes of a split are tight; the
    margin keeps the edges of the paper.
    """
    return SplitBox(
        x0=max(0.0, box.x0 - margin),
        y0=max(0.0, box.y0 - margin),
        x1=min(1.0, box.x1 + margin),
        y1=min(1.0, box.y1 + margin),
    )


@dataclass(frozen=True)
class SegmentPiece:
    """One piece of a segment: a page, and the box to crop or ``None`` (whole)."""

    page: int
    box: SplitBox | None


def segment_pieces(segment: SplitSegment) -> list[SegmentPiece]:
    """What to send for a segment, in order.

    One piece per region, and the whole page for a page of the segment without a
    region (Docutray never puts a page without a region in two segments). With
    ``regions`` set to ``None`` every page is whole.
    """
    regions = segment.regions or []
    pieces: list[SegmentPiece] = []
    for page in range(segment.pages.start, segment.pages.end + 1):
        boxes = [region.box for region in regions if region.page == page]
        if not boxes:
            pieces.append(SegmentPiece(page, None))
        for box in boxes:
            pieces.append(SegmentPiece(page, None if box.is_full_page() else box))
    return pieces


@dataclass(frozen=True)
class CroppedSegment:
    """The file to convert for a segment."""

    content: bytes
    """The bytes; pass them as ``file`` to ``client.convert``."""

    content_type: str
    """MIME type of ``content``."""

    extension: str
    """Extension of ``content``, with the dot (``.pdf``, ``.png``, ...)."""

    filename: str
    """``segment-<index>-<code><extension>``."""

    method: Literal["pages", "rendered"]
    """``pages``: PDF pages copied (or the image as-is), without rendering;
    ``rendered``: pages rendered or images decoded, and cropped."""

    def as_file(self) -> io.BytesIO:
        """``content`` as a binary file named :attr:`filename`.

        Pass it as ``file`` to ``client.convert`` (with ``content_type``) so the
        upload carries the segment's filename.
        """
        buffer = io.BytesIO(self.content)
        buffer.name = self.filename
        return buffer


def crop_segment(
    file: Path | str | bytes | BinaryIO,
    segment: SplitSegment | dict[str, Any],
    *,
    content_type: str | None = None,
    margin: float = SPLIT_CROP_MARGIN,
    dpi: int = SPLIT_RENDER_DPI,
) -> CroppedSegment:
    """Crop a segment of a split out of the original file.

    - **``regions`` is ``None``, or every region is a whole page:** a PDF gives a
      new PDF with the segment's pages, copied without rendering (an
      owner-encrypted PDF is decrypted on the way); an image is returned as-is.
    - **Otherwise it crops by region**, with the margin: a PDF page is rendered at
      ``dpi`` first; an image is read with its EXIF orientation applied. One
      region gives a PNG; several pieces give a PDF with one page per piece. A
      page without a region goes whole.

    Args:
        file: The same file that was split: a path, its bytes or a binary file.
        segment: A segment from ``split.get_status()`` or ``wait()`` (or its dict).
        content_type: MIME type of the file. Detected from the path or the bytes
            when omitted.
        margin: Margin on each side of a region. Defaults to 2 %.
        dpi: Resolution for rendering PDF pages. Defaults to 200.

    Raises:
        ImportError: If the ``split`` extra is not installed and the crop needs it.
        ValueError: If the file type is unsupported or a page is out of range.
    """
    if not isinstance(segment, SplitSegment):
        segment = SplitSegment.model_validate(segment)
    data, name = _read(file)
    kind = _content_type(data, name, content_type)
    pieces = segment_pieces(segment)
    is_pdf = kind == "application/pdf"

    def result(
        content: bytes, type_: str, method: Literal["pages", "rendered"]
    ) -> CroppedSegment:
        extension = _EXTENSIONS[type_]
        return CroppedSegment(
            content=content,
            content_type=type_,
            extension=extension,
            filename=f"segment-{segment.index}-{segment.document_type.code}{extension}",
            method=method,
        )

    if not is_pdf and any(piece.page != 1 for piece in pieces):
        raise ValueError(
            f"An image has a single page; segment {segment.index} asks for pages "
            f"{segment.pages.start}-{segment.pages.end}"
        )

    if all(piece.box is None for piece in pieces):
        if not is_pdf:
            return result(data, kind, "pages")  # an image is a single page
        return result(_copy_pdf_pages(data, [p.page for p in pieces]), kind, "pages")

    pages = (
        _render_pdf_pages(data, sorted({p.page for p in pieces}), dpi)
        if is_pdf
        else {1: _decode_image(data)}
    )
    images = []
    for piece in pieces:
        image = pages[piece.page]
        if piece.box is not None:
            box = expand_box(piece.box, margin)
            width, height = image.size
            left, top = round(box.x0 * width), round(box.y0 * height)
            right = max(left + 1, round(box.x1 * width))
            bottom = max(top + 1, round(box.y1 * height))
            image = image.crop((left, top, right, bottom))
        images.append(image)

    output = io.BytesIO()
    if len(images) == 1:
        images[0].save(output, "PNG")
        return result(output.getvalue(), "image/png", "rendered")
    images[0].save(
        output, "PDF", resolution=dpi, save_all=True, append_images=images[1:]
    )
    return result(output.getvalue(), "application/pdf", "rendered")


def _missing(error: Exception) -> ImportError:
    missing = ImportError(
        "docutray.split needs the optional 'split' extra (pypdf, pypdfium2, Pillow "
        f"and cryptography) to crop segments: {INSTALL_HINT}"
    )
    missing.__cause__ = error
    return missing


def _read(file: Path | str | bytes | BinaryIO) -> tuple[bytes, str | None]:
    if isinstance(file, bytes | bytearray):
        data, name = bytes(file), None
    elif isinstance(file, str | Path):
        path = Path(file)
        data, name = path.read_bytes(), path.name
    else:
        # The whole file, even if it was already read (for example by
        # client.split.create); its position is restored afterwards.
        position = file.tell() if file.seekable() else None
        try:
            if position is not None:
                file.seek(0)
            read = file.read()
        finally:
            if position is not None:
                file.seek(position)
        if not isinstance(read, bytes | bytearray):
            raise TypeError("crop_segment expects a path, bytes or a binary file")
        attr = getattr(file, "name", None)
        data, name = bytes(read), attr if isinstance(attr, str) else None
    if not data:
        raise ValueError("The file is empty: crop the same file that was split")
    return data, name


def _content_type(data: bytes, name: str | None, explicit: str | None) -> str:
    kind = explicit
    if kind is None and name:
        kind = _BY_EXTENSION.get(Path(name).suffix.lower())
    if kind is None:
        kind = _sniff(data)
    kind = kind.split(";")[0].strip().lower() if kind else None
    if kind == "image/jpg":
        kind = "image/jpeg"
    if kind not in _EXTENSIONS:
        raise ValueError(
            f"Unsupported file type {kind or '(unknown)'}: crop_segment handles PDF, "
            "JPEG, PNG, GIF, BMP, WebP and TIFF"
        )
    return kind


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"GIF8"):
        return "image/gif"
    if data.startswith(b"BM"):
        return "image/bmp"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image/tiff"
    return None


def _check_pages(pages: list[int], page_count: int) -> None:
    outside = [page for page in pages if page < 1 or page > page_count]
    if outside:
        raise ValueError(
            f"The file has {page_count} pages; the segment asks for page "
            f"{outside[0]}. Crop the same file that was split."
        )


def _copy_pdf_pages(data: bytes, pages: list[int]) -> bytes:
    """A new, unencrypted PDF with these pages, copied without rendering."""
    try:
        from pypdf import PdfReader, PdfWriter
        from pypdf.errors import DependencyError
    except ImportError as error:
        raise _missing(error) from error
    # Without cryptography (pypdf installed without the extra), an AES PDF
    # fails with pypdf's DependencyError while decrypting or copying: it is
    # the same missing extra.
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            # Only an owner password (which Docutray accepts): the empty user
            # password opens it. pypdf needs cryptography for AES.
            reader.decrypt("")
        _check_pages(pages, len(reader.pages))
        writer = PdfWriter()
        for page in pages:
            writer.add_page(reader.pages[page - 1])
        output = io.BytesIO()
        writer.write(output)
    except (ImportError, DependencyError) as error:
        raise _missing(error) from error
    return output.getvalue()


def _render_pdf_pages(data: bytes, pages: list[int], dpi: int) -> dict[int, Image]:
    """The pages as displayed (rotation and crop box applied), at ``dpi``."""
    try:
        import pypdfium2 as pdfium
    except ImportError as error:
        raise _missing(error) from error
    _require_pillow()
    with _PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(data)
        try:
            # Before loading pages: without it, filled form fields render empty.
            pdf.init_forms()
            _check_pages(pages, len(pdf))
            return {
                page: _to_rgb(pdf[page - 1].render(scale=dpi / 72).to_pil())
                for page in pages
            }
        finally:
            pdf.close()


def _decode_image(data: bytes) -> Image:
    """The image as displayed: EXIF orientation applied."""
    _require_pillow()
    from PIL import Image as PILImage
    from PIL import ImageOps

    with PILImage.open(io.BytesIO(data)) as image:
        oriented = ImageOps.exif_transpose(image)
        return _to_rgb(oriented or image)


def _to_rgb(image: Image) -> Image:
    """RGB for cropping and saving: transparency over white, 16-bit rescaled.

    A plain ``convert("RGB")`` would turn transparent pixels black and clip
    16-bit grayscale to white.
    """
    from PIL import Image as PILImage

    if image.mode in ("I", "I;16", "I;16B", "I;16L", "I;16N"):
        # 16-bit samples (0-65535) to 8 bits.
        image = image.convert("I").point(lambda value: value * (1 / 256)).convert("L")
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = PILImage.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def _require_pillow() -> None:
    try:
        import PIL  # noqa: F401
    except ImportError as error:
        raise _missing(error) from error
