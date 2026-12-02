## Why

The DocuTray API ships split (`POST /api/split-async`, `GET /api/split-async/status/{id}`, docutray/docutray#1360 and #1362): it finds where each document of a multi-document file starts and ends, with its type among the caller's candidates and, in beta, its regions on each page. Split does not extract data: the caller crops each segment and converts it. The SDK exposes neither the endpoints nor the crop, so every consumer re-implements the polling, the models and the crop logic of the guide (docutray/docutray#1364).

## What Changes

- New `Split` / `AsyncSplit` resources (`client.split`): `create()` (file, URL or base64; 1 to 20 candidates without `otro`; optional `document_metadata`), `get_status()`, `wait(split_id)`, `with_raw_response`. `create()` returns a `SplitStatus` with `wait()` / `wait_async()`; candidates are checked before sending.
- Pydantic models mirroring the API contract (`SplitStatus`, `SplitSegment`, `SplitRegion`, `SplitBox`, …), `SplitWebhookPayload` and the `SPLIT_*` webhook events. `_polling` learns `SplitStatus` (final states `SUCCESS` and `FAILED`).
- New module `docutray.split` with `crop_segment(file, segment)`, `expand_box()` and `segment_pieces()`, following the guide: page ranges copied with pypdf without rendering (owner-encrypted PDFs decrypted with the empty user password), regions cropped with a 2 % margin per side after rendering with pypdfium2 at 200 dpi or applying EXIF orientation with Pillow.
- New optional extra `split` (pypdf, pypdfium2, Pillow, cryptography), imported lazily; a crop without it raises an `ImportError` naming `pip install "docutray[split]"`. Core dependencies unchanged.

## Capabilities

### New Capabilities

- `split-resource`: the split endpoints, their models and the crop helper.

### Modified Capabilities

None.

## Impact

- **Code**: `resources/split.py`, `types/split.py`, `types/webhook.py`, `split.py`, `_polling.py`, `_response.py`, `_client.py`, exports.
- **Packaging**: `split` extra; the same packages in the dev group for tests; mypy override for pypdfium2 (no type information).
- **Tests**: `tests/test_resources/test_split.py` (respx), `tests/test_split_crop.py` (real PDFs and images, owner-encrypted AES-128 fixture, rotation, EXIF, missing dependencies).
- **Docs**: README, CHANGELOG, `examples/split_document.py`.
- **Compatibility**: additive.
