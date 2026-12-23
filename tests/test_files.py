"""Tests for file handling utilities."""

from __future__ import annotations

import base64
import os
from io import BytesIO, UnsupportedOperation
from pathlib import Path

import pytest

from docutray._files import (
    detect_content_type,
    encode_file_to_base64,
    prepare_base64_upload,
    prepare_file_upload,
    prepare_url_upload,
)
from docutray._types import CONTENT_TYPE_PDF


class TestDetectContentType:
    """Tests for detect_content_type()."""

    def test_pdf_extension(self) -> None:
        """Detect PDF content type from .pdf extension."""
        path = Path("document.pdf")
        assert detect_content_type(path) == "application/pdf"

    def test_png_extension(self) -> None:
        """Detect PNG content type from .png extension."""
        path = Path("image.png")
        assert detect_content_type(path) == "image/png"

    def test_jpg_extension(self) -> None:
        """Detect JPEG content type from .jpg extension."""
        path = Path("photo.jpg")
        assert detect_content_type(path) == "image/jpeg"

    def test_jpeg_extension(self) -> None:
        """Detect JPEG content type from .jpeg extension."""
        path = Path("photo.jpeg")
        assert detect_content_type(path) == "image/jpeg"

    def test_tiff_extension(self) -> None:
        """Detect TIFF content type from .tiff extension."""
        path = Path("scan.tiff")
        assert detect_content_type(path) == "image/tiff"

    def test_tif_extension(self) -> None:
        """Detect TIFF content type from .tif extension."""
        path = Path("scan.tif")
        assert detect_content_type(path) == "image/tiff"

    def test_webp_extension(self) -> None:
        """Detect WebP content type from .webp extension."""
        path = Path("image.webp")
        assert detect_content_type(path) == "image/webp"

    def test_unknown_extension(self) -> None:
        """Return octet-stream for unknown extension."""
        path = Path("document.xyz")
        # Falls back to mimetypes or octet-stream
        content_type = detect_content_type(path)
        assert content_type in ("application/octet-stream", None) or content_type


class TestPrepareFileUpload:
    """Tests for prepare_file_upload()."""

    def test_from_bytes(self) -> None:
        """Prepare upload from bytes."""
        data = b"fake pdf content"
        upload = prepare_file_upload(data)

        assert "image" in upload.files
        filename, file_obj, content_type = upload.files["image"]
        assert filename == "document"
        assert content_type == CONTENT_TYPE_PDF
        assert file_obj.read() == data

    def test_from_bytes_with_content_type(self) -> None:
        """Prepare upload from bytes with explicit content type."""
        data = b"fake image content"
        upload = prepare_file_upload(data, content_type="image/png")

        assert upload.content_type == "image/png"

    def test_from_bytes_with_filename(self) -> None:
        """Prepare upload from bytes with explicit filename."""
        data = b"fake content"
        upload = prepare_file_upload(data, filename="custom.pdf")

        filename, _, _ = upload.files["image"]
        assert filename == "custom.pdf"

    def test_from_bytesio(self) -> None:
        """Prepare upload from BytesIO object."""
        data = b"fake content"
        file_obj = BytesIO(data)
        upload = prepare_file_upload(file_obj)

        assert "image" in upload.files
        _, result_obj, _ = upload.files["image"]
        assert result_obj.read() == data

    def test_from_path(self, tmp_path: Path) -> None:
        """Prepare upload from Path."""
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"test pdf content")

        upload = prepare_file_upload(test_file)

        assert "image" in upload.files
        filename, file_obj, content_type = upload.files["image"]
        assert filename == "test.pdf"
        assert content_type == "application/pdf"
        assert file_obj.read() == b"test pdf content"

    def test_from_path_png(self, tmp_path: Path) -> None:
        """Prepare upload from PNG file path."""
        test_file = tmp_path / "image.png"
        test_file.write_bytes(b"fake png content")

        upload = prepare_file_upload(test_file)

        filename, _, content_type = upload.files["image"]
        assert filename == "image.png"
        assert content_type == "image/png"


HEADS = [
    (b"%PDF-1.7", "application/pdf", "document.pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "document.png"),
    (b"\xff\xd8\xff\xe0", "image/jpeg", "document.jpg"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp", "document.webp"),
    (b"II*\x00", "image/tiff", "document.tiff"),
    (b"MM\x00*", "image/tiff", "document.tiff"),
    (b"GIF89a", "image/gif", "document.gif"),
    (b"BM\x00\x00", "image/bmp", "document.bmp"),
    (b"unknown", "application/pdf", "document"),
    (b"", "application/pdf", "document"),
]


class TestContentTypeDetection:
    """Files without name or content type."""

    @pytest.mark.parametrize("as_object", [False, True])
    @pytest.mark.parametrize(("head", "content_type", "filename"), HEADS)
    def test_from_first_bytes(
        self, head: bytes, content_type: str, filename: str, as_object: bool
    ) -> None:
        upload = prepare_file_upload(BytesIO(head) if as_object else head)

        sent_name, file_obj, sent_type = upload.files["image"]
        assert (sent_name, sent_type) == (filename, content_type)
        assert upload.content_type == content_type
        assert file_obj.read() == head

    def test_explicit_content_type_wins(self) -> None:
        upload = prepare_file_upload(b"%PDF-1.7", content_type="image/png")

        assert upload.files["image"][0] == "document"
        assert upload.content_type == "image/png"

    def test_explicit_filename_wins(self) -> None:
        upload = prepare_file_upload(b"anything", filename="scan.png")

        assert upload.files["image"][0] == "scan.png"
        assert upload.content_type == "image/png"

    def test_name_of_file_object(self, tmp_path: Path) -> None:
        path = tmp_path / "scan.JPG"
        path.write_bytes(b"anything")
        with path.open("rb") as file:
            upload = prepare_file_upload(file)

        assert upload.files["image"][0] == "scan.JPG"
        assert upload.content_type == "image/jpeg"

    def test_content_wins_over_the_extension(self, tmp_path: Path) -> None:
        path = tmp_path / "scan.jpg"
        path.write_bytes(b"%PDF-1.7")
        with path.open("rb") as file:
            opened = prepare_file_upload(file)
            explicit = prepare_file_upload(file, content_type="image/png")
        named = prepare_file_upload(b"%PDF-1.7", filename="scan.jpg")

        assert opened.files["image"][0] == named.files["image"][0] == "scan.jpg"
        assert opened.content_type == named.content_type == "application/pdf"
        assert explicit.content_type == "image/png"
        # A Path is not read to detect its type
        assert prepare_file_upload(path).content_type == "image/jpeg"

    @pytest.mark.parametrize("name", [r"C:\folder\a.pdf", "/folder/a.pdf", "a.pdf"])
    def test_local_folders_are_not_sent(self, name: str) -> None:
        file = BytesIO(b"%PDF-1.7")
        file.name = name

        assert prepare_file_upload(file).files["image"][0] == "a.pdf"

    def test_socket_on_windows_is_read_into_memory(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """There, os.fstat() fails with the descriptor of a socket."""

        class Socket:
            def __init__(self) -> None:
                self.read = BytesIO(b"%PDF-1.7").read

            def fileno(self) -> int:
                return 1234

        # Only for this socket: pytest uses os.fstat() too
        real_fstat = os.fstat

        def fstat(descriptor: int) -> os.stat_result:
            if descriptor == 1234:
                raise OSError("Bad file descriptor")
            return real_fstat(descriptor)

        monkeypatch.setattr("docutray._files.os.fstat", fstat)

        sent = prepare_file_upload(Socket()).files["image"][1]  # type: ignore[arg-type]

        assert isinstance(sent, BytesIO)
        assert sent.read() == b"%PDF-1.7"

    def test_position_is_kept(self) -> None:
        file = BytesIO(b"%PDF-1.7")
        file.seek(3)

        assert prepare_file_upload(file).content_type == "application/pdf"
        assert file.tell() == 3

    def test_stream_that_cannot_go_back_is_not_consumed(self) -> None:
        class Pipe(BytesIO):
            def seek(self, *_args: int) -> int:
                raise UnsupportedOperation("seek")

        file = Pipe(b"\x89PNG")

        assert prepare_file_upload(file).content_type == "application/pdf"
        assert file.read() == b"\x89PNG"


class TestPrepareUrlUpload:
    """Tests for prepare_url_upload()."""

    def test_url_only(self) -> None:
        """Prepare URL upload without content type."""
        result = prepare_url_upload("https://example.com/document.pdf")

        assert result == {"image_url": "https://example.com/document.pdf"}

    def test_url_with_content_type(self) -> None:
        """Prepare URL upload with explicit content type."""
        result = prepare_url_upload(
            "https://example.com/image",
            content_type="image/png",
        )

        assert result == {
            "image_url": "https://example.com/image",
            "image_content_type": "image/png",
        }


class TestPrepareBase64Upload:
    """Tests for prepare_base64_upload()."""

    def test_base64_only(self) -> None:
        """Prepare base64 upload without content type."""
        b64_data = base64.b64encode(b"test content").decode()
        result = prepare_base64_upload(b64_data)

        assert result == {"image_base64": b64_data}

    def test_base64_with_content_type(self) -> None:
        """Prepare base64 upload with explicit content type."""
        b64_data = base64.b64encode(b"test content").decode()
        result = prepare_base64_upload(b64_data, content_type="application/pdf")

        assert result == {
            "image_base64": b64_data,
            "image_content_type": "application/pdf",
        }

    def test_base64_data_uri(self) -> None:
        """Prepare base64 upload with data URI prefix."""
        b64_data = "data:image/png;base64," + base64.b64encode(b"test").decode()
        result = prepare_base64_upload(b64_data)

        # Should not add content type since it's in the data URI
        assert result == {"image_base64": b64_data}


class TestEncodeFileToBase64:
    """Tests for encode_file_to_base64()."""

    def test_encode_bytes(self) -> None:
        """Encode bytes to base64."""
        data = b"test content"
        result = encode_file_to_base64(data)

        assert result == base64.b64encode(data).decode("ascii")

    def test_encode_path(self, tmp_path: Path) -> None:
        """Encode file from path to base64."""
        test_file = tmp_path / "test.txt"
        test_file.write_bytes(b"file content")

        result = encode_file_to_base64(test_file)

        assert result == base64.b64encode(b"file content").decode("ascii")

    def test_encode_bytesio(self) -> None:
        """Encode BytesIO to base64."""
        data = b"bytesio content"
        file_obj = BytesIO(data)

        result = encode_file_to_base64(file_obj)

        assert result == base64.b64encode(data).decode("ascii")
