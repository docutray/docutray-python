"""Tests for docutray.split (crop each segment of a split)."""

from __future__ import annotations

import io
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter

from docutray.split import (
    SPLIT_RENDER_DPI,
    SegmentPiece,
    crop_segment,
    expand_box,
    segment_pieces,
)
from docutray.types import SplitBox, SplitSegment

FIXTURES = Path(__file__).parent / "fixtures" / "split"
A4 = (595.28, 841.89)
FULL = {"x0": 0, "y0": 0, "x1": 1, "y1": 1}


def px(points: float) -> int:
    return round(points * SPLIT_RENDER_DPI / 72)


def segment(
    start: int,
    end: int,
    regions: list[dict[str, Any]] | None,
    code: str = "factura",
    index: int = 0,
) -> SplitSegment:
    return SplitSegment.model_validate(
        {
            "index": index,
            "document_type": {"code": code, "name": code, "confidence_level": "high"},
            "pages": {"start": start, "end": end},
            "regions": regions,
            "flags": {"multiple_documents_on_page": False},
        }
    )


def blank_pdf(sizes: list[tuple[float, float]], rotate: int = 0) -> bytes:
    """A PDF with one blank page per size: the size tells the pages apart."""
    writer = PdfWriter()
    for width, height in sizes:
        page = writer.add_blank_page(width=width, height=height)
        if rotate:
            page.rotate(rotate)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def page_sizes(data: bytes) -> list[tuple[float, float]]:
    return [
        (round(float(p.mediabox.width)), round(float(p.mediabox.height)))
        for p in PdfReader(io.BytesIO(data)).pages
    ]


def two_color_png() -> bytes:
    """400×200: left half red, right half blue."""
    image = Image.new("RGB", (400, 200), (255, 0, 0))
    image.paste((0, 0, 255), (200, 0, 400, 200))
    output = io.BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


def test_expand_box_clamps() -> None:
    box = expand_box(SplitBox(x0=0.01, y0=0.5, x1=0.5, y1=0.99))
    assert (box.x0, box.x1, box.y1) == (0, 0.52, 1)
    assert box.y0 == pytest.approx(0.48)


def test_segment_pieces() -> None:
    half = {"x0": 0, "y0": 0.5, "x1": 1, "y1": 1}
    pieces = segment_pieces(
        segment(2, 4, [{"page": 2, "box": FULL}, {"page": 4, "box": half}])
    )
    assert pieces == [
        SegmentPiece(2, None),
        SegmentPiece(3, None),
        SegmentPiece(4, SplitBox(**half)),
    ]
    assert segment_pieces(segment(1, 2, None)) == [
        SegmentPiece(1, None),
        SegmentPiece(2, None),
    ]


class TestPdf:
    def test_copies_pages_without_regions(self) -> None:
        data = blank_pdf([(100, 100), (200, 200), (300, 300)])
        crop = crop_segment(data, segment(2, 3, None, code="boleta", index=4))
        assert crop.content_type == "application/pdf"
        assert crop.filename == "segment-4-boleta.pdf"
        assert crop.method == "pages"
        assert page_sizes(crop.content) == [(200, 200), (300, 300)]

    def test_full_page_regions_are_whole_pages(self, tmp_path: Path) -> None:
        path = tmp_path / "bundle.pdf"
        path.write_bytes(blank_pdf([(100, 100), (200, 200)]))
        crop = crop_segment(
            path, segment(1, 2, [{"page": 1, "box": FULL}, {"page": 2, "box": FULL}])
        )
        assert crop.method == "pages"
        assert page_sizes(crop.content) == [(100, 100), (200, 200)]

    def test_one_region_gives_a_png_with_margin(self) -> None:
        data = blank_pdf([A4, A4])
        crop = crop_segment(
            data,
            segment(
                2, 2, [{"page": 2, "box": {"x0": 0.1, "y0": 0.5, "x1": 0.6, "y1": 1}}]
            ),
        )
        assert (crop.content_type, crop.extension, crop.method) == (
            "image/png",
            ".png",
            "rendered",
        )
        width, height = px(A4[0]), px(A4[1])
        with Image.open(io.BytesIO(crop.content)) as image:
            assert image.size == (
                round(0.62 * width) - round(0.08 * width),
                height - round(0.48 * height),
            )

    def test_several_pieces_give_a_pdf(self) -> None:
        data = blank_pdf([A4, A4, A4])
        crop = crop_segment(
            data,
            segment(
                1,
                3,
                [
                    {"page": 1, "box": FULL},
                    {"page": 3, "box": {"x0": 0, "y0": 0, "x1": 1, "y1": 0.4}},
                    {"page": 3, "box": {"x0": 0, "y0": 0.6, "x1": 1, "y1": 1}},
                ],
            ),
        )
        assert crop.content_type == "application/pdf"
        assert crop.method == "rendered"
        assert len(PdfReader(io.BytesIO(crop.content)).pages) == 4

    def test_rotated_page_is_cropped_as_displayed(self) -> None:
        data = blank_pdf([A4], rotate=90)
        crop = crop_segment(
            data,
            segment(1, 1, [{"page": 1, "box": {"x0": 0, "y0": 0, "x1": 0.5, "y1": 1}}]),
            margin=0,
        )
        with Image.open(io.BytesIO(crop.content)) as image:
            # Displayed landscape (841.89 × 595.28 pt): the box is its left half.
            assert image.size == (round(0.5 * px(A4[1])), px(A4[0]))

    def test_owner_encrypted_pdf(self) -> None:
        data = (FIXTURES / "aes128-owner.pdf").read_bytes()
        pages = crop_segment(data, segment(1, 2, None))
        assert pages.method == "pages"
        reader = PdfReader(io.BytesIO(pages.content))
        assert not reader.is_encrypted
        assert len(reader.pages) == 2
        assert reader.pages[0].extract_text().strip()

        region = crop_segment(
            data,
            segment(3, 3, [{"page": 3, "box": {"x0": 0, "y0": 0, "x1": 1, "y1": 0.5}}]),
        )
        with Image.open(io.BytesIO(region.content)) as image:
            assert image.size == (px(A4[0]), round(0.52 * px(A4[1])))
            dark = sum(image.convert("L").histogram()[:128])
            assert dark > 100

    def test_page_outside_the_file(self) -> None:
        data = blank_pdf([A4])
        with pytest.raises(ValueError, match="The file has 1 pages"):
            crop_segment(data, segment(1, 2, None))
        with pytest.raises(ValueError, match="The file has 1 pages"):
            crop_segment(
                data,
                segment(
                    2, 2, [{"page": 2, "box": {"x0": 0, "y0": 0, "x1": 0.5, "y1": 0.5}}]
                ),
            )


class TestImages:
    def test_whole_image_as_is(self) -> None:
        png = two_color_png()
        crop = crop_segment(
            png, segment(1, 1, [{"page": 1, "box": FULL}], code="boleta")
        )
        assert crop.content == png
        assert crop.filename == "segment-0-boleta.png"
        assert crop.method == "pages"

    def test_region_with_margin(self) -> None:
        crop = crop_segment(
            io.BytesIO(two_color_png()),
            segment(
                1, 1, [{"page": 1, "box": {"x0": 0.6, "y0": 0.2, "x1": 0.9, "y1": 0.8}}]
            ),
        )
        with Image.open(io.BytesIO(crop.content)) as image:
            assert image.size == (
                round(0.92 * 400) - round(0.58 * 400),
                round(0.82 * 200) - round(0.18 * 200),
            )
            assert image.convert("RGB").getpixel(
                (image.width // 2, image.height // 2)
            ) == (0, 0, 255)

    def test_exif_orientation(self) -> None:
        # 40×20 with orientation 6: displayed as 20×40.
        jpeg = (FIXTURES / "exif-orientation-6.jpg").read_bytes()
        crop = crop_segment(
            jpeg,
            segment(1, 1, [{"page": 1, "box": {"x0": 0, "y0": 0, "x1": 1, "y1": 0.5}}]),
            margin=0,
        )
        with Image.open(io.BytesIO(crop.content)) as image:
            assert image.size == (20, 20)

    def test_tiff_region_is_cropped(self) -> None:
        output = io.BytesIO()
        Image.open(io.BytesIO(two_color_png())).save(output, "TIFF")
        crop = crop_segment(
            output.getvalue(),
            segment(1, 1, [{"page": 1, "box": {"x0": 0, "y0": 0, "x1": 0.5, "y1": 1}}]),
            margin=0,
        )
        assert crop.content_type == "image/png"
        with Image.open(io.BytesIO(crop.content)) as image:
            assert image.size == (200, 200)

    def test_rejects_other_pages_and_unknown_types(self) -> None:
        with pytest.raises(ValueError, match="single page"):
            crop_segment(two_color_png(), segment(1, 2, None))
        with pytest.raises(ValueError, match="Unsupported file type"):
            crop_segment(b"plain text", segment(1, 1, None))

    def test_accepts_a_segment_dict_and_as_file(self) -> None:
        crop = crop_segment(two_color_png(), segment(1, 1, None).model_dump())
        assert crop.as_file().name == crop.filename
        assert crop.as_file().read() == crop.content


class TestMissingDependencies:
    def test_says_what_to_install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "pypdf", None)
        with pytest.raises(ImportError, match=r'pip install "docutray\[split\]"'):
            crop_segment(blank_pdf([A4]), segment(1, 1, None))

    def test_rendering_says_what_to_install(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(sys.modules, "pypdfium2", None)
        with pytest.raises(ImportError, match="docutray.split needs"):
            crop_segment(
                blank_pdf([A4]),
                segment(
                    1, 1, [{"page": 1, "box": {"x0": 0, "y0": 0, "x1": 0.5, "y1": 0.5}}]
                ),
            )

    def test_aes_pdf_without_cryptography_says_what_to_install(self) -> None:
        # pypdf picks its AES provider when it is imported: block cryptography
        # (and pycryptodome) in a fresh interpreter, as in an install of pypdf
        # without the extra.
        script = (
            "import sys\n"
            "sys.modules['cryptography'] = None\n"
            "sys.modules['Crypto'] = None\n"
            "from docutray.split import crop_segment\n"
            "segment = {'index': 0, 'document_type': {'code': 'f', 'name': 'f',"
            " 'confidence_level': 'high'}, 'pages': {'start': 1, 'end': 1},"
            " 'regions': None, 'flags': {'multiple_documents_on_page': False}}\n"
            "try:\n"
            "    crop_segment(sys.argv[1], segment)\n"
            "except ImportError as error:\n"
            "    print(type(error.__cause__).__name__, error)\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script, str(FIXTURES / "aes128-owner.pdf")],
            capture_output=True,
            text=True,
            check=True,
        )
        assert result.stdout.startswith("DependencyError ")
        assert 'pip install "docutray[split]"' in result.stdout

    def test_whole_image_needs_nothing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        png = two_color_png()
        for name in ("pypdf", "pypdfium2", "PIL"):
            monkeypatch.setitem(sys.modules, name, None)
        assert crop_segment(png, segment(1, 1, None)).content == png


class TestReviewFixes:
    def test_binary_file_already_read_is_read_from_the_start(self) -> None:
        png = two_color_png()
        handle = io.BytesIO(png)
        handle.read()  # e.g. consumed by client.split.create(file=handle)
        crop = crop_segment(handle, segment(1, 1, None))
        assert crop.content == png
        assert handle.tell() == len(png)  # position restored

    def test_empty_file(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            crop_segment(b"", segment(1, 1, None), content_type="application/pdf")

    def test_filled_form_fields_are_rendered(self) -> None:
        data = (FIXTURES / "filled-form.pdf").read_bytes()
        crop = crop_segment(
            data,
            segment(
                1, 1, [{"page": 1, "box": {"x0": 0, "y0": 0, "x1": 0.99, "y1": 0.99}}]
            ),
        )
        with Image.open(io.BytesIO(crop.content)) as image:
            assert sum(image.convert("L").histogram()[:128]) > 100

    def test_transparent_pixels_become_white(self) -> None:
        image = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        output = io.BytesIO()
        image.save(output, "PNG")
        crop = crop_segment(
            output.getvalue(),
            segment(
                1, 1, [{"page": 1, "box": {"x0": 0.2, "y0": 0.2, "x1": 0.8, "y1": 0.8}}]
            ),
        )
        with Image.open(io.BytesIO(crop.content)) as cropped:
            assert cropped.convert("RGB").getpixel((10, 10)) == (255, 255, 255)

    def test_16_bit_grayscale_is_rescaled(self) -> None:
        image = Image.new("I;16", (100, 100), 32768)
        output = io.BytesIO()
        image.save(output, "PNG")
        crop = crop_segment(
            output.getvalue(),
            segment(
                1, 1, [{"page": 1, "box": {"x0": 0.2, "y0": 0.2, "x1": 0.8, "y1": 0.8}}]
            ),
        )
        with Image.open(io.BytesIO(crop.content)) as cropped:
            assert cropped.convert("L").getpixel((10, 10)) == 128

    def test_concurrent_renders(self) -> None:
        from concurrent.futures import ThreadPoolExecutor

        data = (FIXTURES / "aes128-owner.pdf").read_bytes()
        box = {"x0": 0, "y0": 0, "x1": 1, "y1": 0.5}

        def crop(page: int) -> int:
            result = crop_segment(
                data, segment(page, page, [{"page": page, "box": box}])
            )
            return len(result.content)

        with ThreadPoolExecutor(max_workers=6) as pool:
            sizes = list(pool.map(crop, range(1, 7)))
        assert all(size > 0 for size in sizes)

    def test_split_box_is_hashable(self) -> None:
        box = SplitBox(x0=0, y0=0, x1=0.5, y1=0.5)
        assert len({SegmentPiece(1, box), SegmentPiece(1, box)}) == 1
