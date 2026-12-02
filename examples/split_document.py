"""Split a file into documents and convert each one with the DocuTray SDK.

Starts a split of a file that holds several documents, waits for it, crops
every segment that is not ``otro`` with ``crop_segment()`` and starts one
conversion per segment with that segment's document type.

Requires the ``split`` extra: pip install "docutray[split]" python-dotenv

NOTE: Running this script consumes credits from your DocuTray account (the
split counts the file's pages, and each conversion the pages of its crop).

Usage:
    python split_document.py bundle.pdf factura boleta
"""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

import docutray
from docutray.split import crop_segment

load_dotenv()

api_key = os.getenv("DOCUTRAY_API_KEY")
if not api_key:
    print("Error: DOCUTRAY_API_KEY not set.")
    print("Copy .env.example to .env and add your API key.")
    sys.exit(1)

if len(sys.argv) < 3:
    print("Usage: python split_document.py <file> <document type code>...")
    sys.exit(1)

client = docutray.Client(api_key=api_key)


def main(path: Path, codes: list[str]) -> None:
    """Split the file and print its segments (bills the file's pages)."""
    split = client.split.create(
        file=path,
        document_type_code_options=codes,
        document_metadata={"source": "examples/split_document.py"},
    )
    print(f"Split {split.split_id} enqueued")

    # A timeout does not cancel the split: resume with client.split.wait(split_id).
    result = split.wait(on_status=lambda s: print(f"Status: {s.status}"))
    if result.is_failed():
        print(f"Split failed: {result.error}")
        sys.exit(1)

    for segment in result.segments or []:
        print(
            f"Pages {segment.pages.start}-{segment.pages.end}: "
            f"{segment.document_type.code} ({segment.document_type.confidence_level})"
        )

    # Uncomment to crop and convert every segment (each conversion bills its pages):
    # crop_and_convert(path, result)


def crop_and_convert(path: Path, result: docutray.SplitStatus) -> None:
    """Crop every segment that is not otro and start its conversion."""
    for segment in result.segments or []:
        code = segment.document_type.code
        pages = f"{segment.pages.start}-{segment.pages.end}"
        if code == "otro":
            print(f"Pages {pages}: otro, skipped")
            continue
        crop = crop_segment(path, segment)
        conversion = client.convert.run_async(
            file=crop.as_file(),
            content_type=crop.content_type,
            document_type_code=code,
            document_metadata={
                "split_id": result.split_id,
                "segment_index": segment.index,
            },
        )
        print(
            f"Pages {pages}: {code} ({crop.method}), conversion {conversion.conversion_id}"
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
