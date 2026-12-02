## ADDED Requirements

### Requirement: Split resource
`Client.split` and `AsyncClient.split` SHALL expose `create()`, `get_status(split_id)` and `wait(split_id)`. `create()` SHALL send the file as multipart (`image`, `document_type_code_options` and `document_metadata` as JSON strings) or as JSON (`image_url` or `image_base64`) to `POST /api/split-async` and return a `SplitStatus` bound to the resource, so that `wait()` / `wait_async()` poll `GET /api/split-async/status/{id}` until `SUCCESS` or `FAILED` and return that status without raising on `FAILED`.

#### Scenario: Invalid candidates are rejected locally
- **WHEN** `document_type_code_options` is empty, has more than 20 codes, or includes `otro`
- **THEN** `create()` SHALL raise `ValueError` and send no request

#### Scenario: Waiting on a failed split
- **WHEN** the status endpoint answers `FAILED` with an `error`
- **THEN** `wait()` SHALL return that status and `is_failed()` SHALL be `True`

### Requirement: Crop helper
`docutray.split.crop_segment(file, segment)` SHALL return the segment as its own file (`content`, `content_type`, `extension`, `filename`, `method`).

#### Scenario: Segment without partial regions
- **WHEN** `regions` is `None` or every region is a whole page
- **THEN** a PDF SHALL give a new unencrypted PDF with the segment's pages copied without rendering, and an image SHALL be returned as-is

#### Scenario: Partial regions
- **WHEN** a segment has a region smaller than its page
- **THEN** each region SHALL be cropped from the page as displayed with a margin of 2 % of the page per side clamped to [0, 1], one region giving a PNG and several pieces a PDF with one page per piece

#### Scenario: Missing extra
- **WHEN** a package of the `split` extra is missing and a crop needs it
- **THEN** `crop_segment()` SHALL raise an `ImportError` naming `pip install "docutray[split]"`, and importing `docutray.split` SHALL still succeed
