## 1. Models and resource

- [x] 1.1 `types/split.py`: `SplitStatus` (with `wait()` / `wait_async()`), `SplitSegment`, `SplitRegion`, `SplitBox`, `SplitPages`, flags and document type.
- [x] 1.2 `types/webhook.py`: `SplitWebhookPayload` and `SPLIT_*` in `WebhookEventType`.
- [x] 1.3 `resources/split.py`: `Split` / `AsyncSplit` with `create()`, `get_status()`, `wait()`; candidate checks; `client.split` on both clients.
- [x] 1.4 `_polling.py` handles `SplitStatus`; raw-response wrappers in `_response.py`; exports.

## 2. Crop helper

- [x] 2.1 `docutray/split.py`: `expand_box()`, `segment_pieces()`, `crop_segment()` with content-type detection, page copy, rendering, region crop and encrypted PDFs.
- [x] 2.2 `split` extra, lazy imports with an `ImportError` naming the extra.

## 3. Tests and docs

- [x] 3.1 Resource tests (multipart, URL, base64, candidate checks, 403, polling, timeout, raw responses, async).
- [x] 3.2 Crop tests with real PDFs and images, owner-encrypted fixture, rotation, EXIF and missing dependencies.
- [x] 3.3 README, CHANGELOG, `examples/split_document.py`.
