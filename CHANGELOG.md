# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.7.0] - 2026-12-23

### Changed

- Requests that start billable work (`convert.run()`, `convert.run_async()`, `identify.run()`, `identify.run_async()`, `split.create()` and `steps.run_async()`; sync, async and `with_raw_response`) are retried only when the server did not start the work: failure to connect (DNS failure, refused connection, unreachable host, connect timeout, no free connection in the pool), 429 or 503. After a read or write timeout, a lost connection, a response cut halfway or a 500, 502 or 504 they now fail at once, whatever `max_retries` is; before, the document was sent again and could be billed up to `max_retries + 1` times. Other requests, including status checks, keep their retries.
- As a result, these methods can fail at the first attempt where a retry used to hide the failure. `run_async()` and `split.create()` keep the 60-second limits for sending and for waiting: on a slow network, set a longer `timeout` in the client.
- `convert.run()` and `identify.run()` wait up to 600 seconds for the response by default instead of 60. A `timeout` set in the client still takes precedence.
- In those requests, the error message of a timeout, a lost connection, a 502 or a 504 says that the server may still be processing the document and that sending it again can be billed again. The `should_retry` of the timeout and connection errors is then `False`. The message of a 500 does not change.
- A 402 raises the new `QuotaExceededError`, a subclass of the `APIError` raised before.

### Added

- `QuotaExceededError`, with `error`, `quota`, `used` and `reset_date`.

### Fixed

- `bytes` and binary file objects without a name or `content_type` are sent with the type detected from their first bytes (PDF, PNG, JPEG, WebP, TIFF, GIF or BMP) and a matching file name, such as `document.png`. Before, they were always sent as `application/pdf`. Unknown content still is.
- An open file with a name, such as `open("scan.png", "rb")`, and `bytes` with a file name are sent with the type of their content or, if it is not recognized, of their extension. Before, they were always sent as `application/pdf`. A `Path` still uses its extension.
- A pipe or a socket, such as `sys.stdin.buffer`, can be sent as `file`: it is read into memory first, in a thread with `AsyncClient`. A non-blocking one that has no data yet raises `ValueError`. Before, sending it failed with `httpx.LocalProtocolError`.
- A file object that can only be read once is never retried. Before, the retry sent an empty document.
- `steps.run_async()` with `file=` rejects nested `document_metadata` with a `ValueError` before sending it, as `split.create()` does. The API answered with a 400.
- The name of a file opened on Windows is sent without its local folders.
- `steps.with_raw_response.run_async()` (sync and async) accepts `document_metadata` and a positional `step_id`, as `steps.run_async()` does. It used to take the metadata as `input_data` and send it with that name, which the API ignores, so the metadata was lost.
- README examples that raised `AttributeError`: `page.total_pages`, `kb.document_count`, `status.progress`, `is_failed()` on a conversion, and `conversion_id` and `status` on the result of `convert.run()`. Every example now runs in the tests.
- Docstrings: the default base URL is `https://app.docutray.com`, the async example of `steps` uses `wait_async()`, and the raw response example of `identify` passes `document_type_code_options`.
- The docstring of `AsyncPage.next_page()` says that it raises `RuntimeError` after the last page, as it always did, not `StopIteration`.
- The wheel and the sdist include the `LICENSE` file.
- The generated API reference includes the parameters of the client constructors, every exception, and `Page`, `AsyncPage` and `RawResponse`, lists the arguments one by one, and its examples can be copied.

### Deprecated

- `input_data` in `steps.with_raw_response.run_async()`: use `document_metadata`. It still works, is now sent as `document_metadata` and raises a `DeprecationWarning`. As the API reads it now, nested values with `file=` raise `ValueError`; they used to be ignored. Passing both raises `ValueError`.

## [0.6.0] - 2026-12-07

### Changed

- `client.document_types.validate()` (sync, async and `with_raw_response`) always sends the `dryRun` query parameter ([docutray/docutray#1438](https://github.com/docutray/docutray/issues/1438), #39): `dryRun=true` with the `{data, dslRules}` body when `dsl_rules` is given (including `None` or `""`), and `dryRun=false` otherwise. The body is unchanged, and `reference_date` still travels as `referenceDate` alongside it. The SDK no longer relies on the API's deprecated detection of the dry run by the body's shape, whose responses carry a `Deprecation` header.

### Fixed

- `validate()` without `dsl_rules` now validates a document whose root keys are exactly `data` and `dslRules` as a document with the stored rules; it used to be read as a dry run. API deployments without the `dryRun` flag ignore it and keep the old behavior.
- `docutray.__version__` (and the `User-Agent: docutray-python/<version>` header) is read from the installed package metadata, so `pyproject.toml` is the only place a release sets the version and a wheel can no longer report a different version than it was published as (#38). Imported from a source tree without installed metadata, it reports `0.0.0+unknown`. The publish workflow also installs the built wheel and fails when its `docutray.__version__` differs from the tag.

### Packaging note

- Apps frozen with PyInstaller must bundle the package metadata, with `--copy-metadata docutray` (or `copy_metadata("docutray")` from `PyInstaller.utils.hooks` in a spec file or hook), so `docutray.__version__` and the `User-Agent` report the real version; without it they report `0.0.0+unknown`.

## [0.5.0] - 2026-12-04

### Added

- `client.document_types.validate(..., reference_date=...)` (sync, async and `with_raw_response`): the date `today` stands for in DSL rules, as a `date` or a `"YYYY-MM-DD"` string ([docutray/docutray#1389](https://github.com/docutray/docutray/issues/1389), #35). It is sent as the `referenceDate` query parameter, so the body is unchanged; omitted, the API uses the current UTC date. A `datetime` raises `TypeError`; any other string format is rejected by the API with `BadRequestError`.
- `ValidationResult.reference_date`: the date the rules used, read from the response's `referenceDate` (`None` for API versions that do not send it).
- `validate()` accepts a list as `data`, for documents whose root is a list (validated with `field[*]` rules, [docutray/docutray#1406](https://github.com/docutray/docutray/issues/1406)), with and without `dsl_rules`. The type alias `ValidateData` (`dict[str, Any] | list[Any]`) is exported from `docutray` and `docutray.types`.

### Changed

- `ValidationResult.referenceDate`, until now an untyped extra attribute holding the API's string, is now the typed `reference_date` (`datetime.date`): `result.referenceDate` no longer exists, and `model_dump()` emits `reference_date` (`model_dump(by_alias=True)` emits `referenceDate`).

## [0.4.1] - 2026-12-02

### Fixed

- API reference (`scripts/gen_api_ref.py`): field and constant descriptions keep their whole first paragraph (they were cut at the first line); signatures show the `*` and `/` markers and the `async` prefix; type aliases such as `SplitStatusType` and `SplitConfidenceLevel`, and the public methods of models (`wait()`, `wait_async()`, `is_success()`, ...), are documented.
- `docutray.split` docstring example: checks `is_failed()`, keeps the split to resume after a timeout, and keeps each `run_async()` status to wait for it.

## [0.4.0] - 2026-12-02

### Added

- `client.split` (sync and async): split a file with several documents into typed segments ([docutray/docutray#1364](https://github.com/docutray/docutray/issues/1364)). `create()` starts a split (`POST /api/split-async`, by file, URL or base64, with 1 to 20 candidate codes and optional `document_metadata`) and returns a `SplitStatus` with `wait()` / `wait_async()`; `get_status()` and `wait(split_id)` read and poll a split until `SUCCESS` or `FAILED`. Candidates are checked before sending (empty, more than 20, or `otro`). `with_raw_response` included.
- Models `SplitStatus`, `SplitSegment`, `SplitRegion`, `SplitBox`, `SplitPages`, `SplitSegmentDocumentType`, `SplitSegmentFlags`; `SplitWebhookPayload` and the `SPLIT_STARTED`, `SPLIT_COMPLETED` and `SPLIT_FAILED` webhook event types.
- `docutray.split`: `crop_segment(file, segment)` returns the segment as its own file (PDF pages copied without rendering, or regions cropped with a 2 % margin as PNG or PDF), plus `expand_box()` and `segment_pieces()`. Needs the new `split` extra (`pip install "docutray[split]"`: pypdf, pypdfium2, Pillow, cryptography); the core SDK dependencies are unchanged.
- `examples/split_document.py`: split a file; its `crop_and_convert()` helper crops and converts each segment.
- `split.wait()` waits up to 1800 seconds by default (conversions keep 300): a 100-page split can take over 25 minutes. A timeout does not cancel the split; resume with `client.split.wait(split_id)`. `poll_interval` must be greater than 0 (`ValueError`): 0 would poll without pause into the rate limit; `timeout=0` stays valid.
- Repeated candidate codes are removed before the 20-code limit, and the deduplicated list is sent. With `file=`, nested `document_metadata` values raise `ValueError` locally (the API accepts only primitive values in multipart).
- `crop_segment` renders filled PDF form fields, composites transparent images over white, rescales 16-bit images, reads binary files from the start and holds a lock around PDFium, which is not thread-safe.

### Known issues

- Preexisting, not changed by split: `bytes` passed as `file` without `content_type` are uploaded as `application/pdf`, whatever they hold. Pass `content_type` for images given as bytes (or a `Path`, whose extension is used).
- Preexisting, not changed by split: `file=` takes a `Path`, bytes or a binary file; a `str` path is not read as a file. Wrap it in `Path(...)`.

## [0.3.0] - 2026-10-29

### Added

- DSL validation rules on document types ([docutray/docutray#1111](https://github.com/docutray/docutray/issues/1111), #22):
  - `DocumentType.dslRules`, and `dsl_rules` on `client.document_types.create()` / `update()`. In `update()`, omitting `dsl_rules` keeps the saved rules and `None` or `""` clears them.
  - `client.document_types.validate(id, data, dsl_rules=...)` dry run: temporary rules replace the saved ones for that call only.
  - `DSLValidationError` (subclass of `BadRequestError`) with typed `diagnostics` (`DSLDiagnostic`: `line`, `column`, `message`) for invalid DSL.
- Structured validation results:
  - `ValidationResult.valid` and `ValidationResult.issues` (`list[ValidationIssue]`).
  - `ConversionResult.validation` and `ConversionStatus.validation`, typed as `ConversionValidation` (`ValidationOutcome | ValidationSystemFailure | dict | None`). Shapes this SDK version does not recognize stay a plain `dict` instead of failing to parse.
  - `StepExecutionStatus.validation` typed as `StepValidationSummary`. The API wire format is unchanged, but the Python attribute is now a model instead of a dict (see **Changed**).
- Webhook payload models: `ConversionWebhookPayload` (with `validation`), `IdentificationWebhookPayload`, `StepWebhookPayload` and the `WebhookEventType` literal.
- `field_locations` (`FieldLocations`) on `ConversionResult` / `ConversionStatus` for document types with bounding boxes enabled.
- Typed `DocumentType` fields `promptHints`, `identifyPromptHints`, `conversionMode`, `keepPropertyOrdering`, `boundingBoxesEnabled` and `conversionSpec`; `bounding_boxes_enabled` and `conversion_spec` arguments on `create()` / `update()` (`conversion_spec=None` clears the spec in `update()`).
- `NOT_GIVEN` / `NotGiven` sentinel for arguments where `None` has a meaning.
- API parameters and fields the SDK did not expose (#27):
  - `document_metadata` on `client.identify.run()` / `run_async()` (sync, async and raw).
  - `schema` and `indexing_preferences` on `client.knowledge_bases.update()`.
  - `force` on `client.knowledge_bases.sync()`.
  - `document_id` filter on `client.knowledge_bases.documents(kb_id).list()` (case-insensitive substring match, as the API applies it).
  - Typed `ConversionStatus.document_metadata`, `IdentificationStatus.document_type_code_options`, and `StepExecutionStatus.step_name`, `identification` (`StepIdentification`) and `document_metadata`. `StepWebhookPayload.identification` uses the same `StepIdentification` model.
  - `KnowledgeBaseDocument.documentId` typed as `str`: it is the ID that `documents(kb_id).get()` / `update()` / `delete()` take.
- `client.document_types.get_by_code(code)` (sync and async): resolves an exact `codeType` to its document type across all pages, raising `NotFoundError` when no accessible type has that code.
- CI workflow running ruff, mypy and pytest (Python 3.10 to 3.13) on pull requests and pushes to `main` (#25).

### Changed

- **Breaking:** `document_type_code_options` is now required on `client.identify.run()` / `run_async()` (sync, async and raw), as in the API and docutray-node 0.2.0 (#29). Omitting it raises `TypeError`; passing `None` or an empty list raises `ValueError` before any request is sent. The API always rejected requests without it (`400 Validation error`), so such calls already failed at runtime.
- **Breaking:** `client.knowledge_bases.documents(kb_id).create()` now requires `document_id`. The API always rejected documents without it (400), so code that omitted it already failed at runtime; it now fails with `TypeError` before the request.
- **Breaking:** `StepExecutionStatus.identification` used to be a plain dict (passed through by `extra="allow"`) and is now a `StepIdentification` model, so `status.identification["documentTypeCode"]` raises `TypeError`. Use `status.identification.documentTypeCode` or `.model_dump()`. (`StepWebhookPayload` is new in this release.)
- `ValidationResult.is_valid()` without a `valid` flag only returns `True` when the API sent an error `count` of zero; an empty `errors` summary no longer reads as valid.
- `StepExecutionStatus.execution_id` is read from `execution_id` first, then `id` and the deprecated `conversion_id`, so it keeps working when the API drops `conversion_id`.
- `wait()` / `wait_async()` docstrings state that a failed operation is returned with `status == "ERROR"`, not raised.
- **Breaking:** `ConversionResult.validation`, `ConversionResult.field_locations`, `ConversionStatus.validation`, `ConversionStatus.field_locations` and `StepExecutionStatus.validation` used to be plain dicts (passed through by `extra="allow"`). They are now Pydantic models, so dict access such as `result.validation["valid"]` raises `TypeError`. To migrate, use attribute access (`result.validation.valid`, `result.field_locations.fields`, `status.validation.errors.count`) or call `.model_dump()` to get the previous dict. `result.validation` can be a `ValidationOutcome`, a `ValidationSystemFailure` (`status == "error"`), a `dict` (unrecognized shape) or `None`, so check its type before reading `.valid`.
- Validation models are lenient so off-spec values never break parsing of a conversion, status, document type or webhook: `ValidationIssue.field` accepts `None` and normalizes list paths (`["items", 0, "total"]` → `items[0].total`) and other non-string values to strings; `code` and `message` default to `""`, read `null` as `""` and other non-string values as strings; `severity`, `source` and `rule` also read non-string values as strings; `details` accepts any JSON value; `severity` and `source` keep unknown values as plain strings; `ValidationOutcome.errors`/`warnings` and `StepValidationSummary.errors`/`warnings` (including `count`/`messages`) default to empty; `DocumentType.conversionMode` keeps unknown modes as plain strings. One malformed issue no longer turns the whole `ValidationOutcome` into a `dict`.
- `DSLValidationError` is raised only when every entry of the 400 response's `errors` has an integer `line` and `column` and a string `message`. Any other 400 stays a plain `BadRequestError`.

### Fixed

- `client.knowledge_bases.sync()` (sync, async and raw) is no longer retried by default (`max_retries=0`), matching docutray-node 0.2.0. A timeout used to resend the request while the first sync could still be running on the server, and every attempt is billed. Pass `max_retries=` to opt in per call; for large knowledge bases use a client with a larger `timeout`.
- Ids are percent-encoded as a single path segment (`urllib.parse.quote(id, safe="")`) in every resource path (document types, knowledge bases and their documents, steps and async status endpoints), matching docutray-node. An id containing `/`, `?` or `#` can no longer change the requested route.
- Docs: document types are fetched, updated and validated by internal `id`, not `codeType` (#21). The README resolves the id from the full (org-prefixed) `codeType` with the new `get_by_code()`, and explains the camelCase model fields. The `type_id` docstrings say it is the internal id, examples use cuid-shaped ids, and the `search` docstring now says it matches name, `codeType` and description.
- README: knowledge base documents are fetched, updated and deleted by their `documentId` (given on create), not by `id`; the `document_id` docstrings say so.
- Docstrings quote API paths with `{id}` placeholders in backticks.
- API errors whose body is `{"error": "<message>"}` now use that message as `APIError.message` instead of the raw response text.

## [0.2.1] - 2026-05-07

### Fixed

- `client.document_types.get(id)` now correctly unwraps the `{ data }` envelope returned by `GET /api/document-types/{id}`. Previously every typed field (`id`, `name`, `codeType`, …) silently fell back to defaults because the actual fields were nested under `data`. Sync and async, including the `.with_raw_response.get()` variants. (Port of [docutray-node#20](https://github.com/docutray/docutray-node/pull/20).)

### Changed

- **Type-only breaking change:** renamed `DocumentType.schema_` to `DocumentType.jsonSchema` to match the API wire format. The previous name never received a value (the API returns `jsonSchema`), so no real consumer was reading the old attribute. Pre-1.0 patch releases are allowed to carry type-level breaking changes per project policy.

### Added

- `is_public: bool | None` keyword argument on `client.document_types.create()` and `client.document_types.update()` (sync, async, and raw response wrappers). Closes a gap from the [docutray-node#18](https://github.com/docutray/docutray-node/pull/18) port — the Node `DocumentTypeCreateParams` / `DocumentTypeUpdateParams` interfaces have always exposed `isPublic`.

## [0.2.0] - 2026-04-07

### Added

- `client.document_types.create()` method to create custom document types with JSON schemas
- `client.document_types.update()` method to update existing document types (partial update support)
- `ConversionMode` literal type for type-safe conversion mode parameter (`"json"`, `"toon"`, `"multi_prompt"`)
- `status` field on `DocumentType` model
- Sync and async support for both new methods
- Raw response wrappers (`.with_raw_response.create()` / `.with_raw_response.update()`)

## [0.1.0] - 2026-02-05

### Added

#### Core Infrastructure
- `Client` and `AsyncClient` classes for synchronous and asynchronous API access
- Support for API key authentication via constructor or `DOCUTRAY_API_KEY` environment variable
- Configurable base URL, timeout, and retry settings
- Context manager support for automatic resource cleanup

#### HTTP Transport
- HTTP transport layer built on httpx with automatic retry logic
- Exponential backoff with jitter for failed requests
- Configurable timeout settings (connect, read, write, pool)
- Support for multipart file uploads, JSON requests, and URL-based documents

#### Exception Handling
- Complete exception hierarchy mapping HTTP status codes to specific errors
- `DocuTrayError` base class for all SDK errors
- `APIConnectionError` and `APITimeoutError` for network issues
- `APIError` base class for HTTP errors with `status_code`, `request_id`, `body`, and `headers`
- Specific exceptions: `BadRequestError` (400), `AuthenticationError` (401), `PermissionDeniedError` (403), `NotFoundError` (404), `ConflictError` (409), `UnprocessableEntityError` (422), `RateLimitError` (429), `InternalServerError` (5xx)
- `RateLimitError.retry_after` property for rate limit handling

#### API Resources
- **Convert**: Document conversion with `run()` for sync and `run_async()` for async operations
- **Identify**: Document type identification with confidence scores and alternatives
- **DocumentTypes**: List and retrieve document type definitions with pagination
- **Steps**: Execute predefined document processing workflows
- **KnowledgeBases**: Full CRUD operations for knowledge bases, document management, and semantic search

#### Type Safety
- Full type hints compatible with mypy strict mode
- Pydantic v2 models for all API responses
- Generic `Page[T]` and `AsyncPage[T]` classes for paginated results
- Type-safe file input handling with `FileInput` type alias

#### Advanced Features
- **Pagination**: `iter_pages()` and `auto_paging_iter()` for automatic page traversal
- **Raw Response Access**: `.with_raw_response` property on all resources for HTTP debugging
- **Async Polling**: `wait()` method on status objects with `on_status` callback support
- **Knowledge Base Search**: Semantic search with similarity scores

#### Testing & Quality
- Comprehensive test suite with pytest and pytest-asyncio
- Mock-based testing with respx for HTTP mocking
- Pre-commit hooks for code quality enforcement
- Full test coverage for all public APIs

[Unreleased]: https://github.com/docutray/docutray-python/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/docutray/docutray-python/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/docutray/docutray-python/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/docutray/docutray-python/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/docutray/docutray-python/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/docutray/docutray-python/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/docutray/docutray-python/compare/v0.2.1...v0.3.0
[0.1.0]: https://github.com/docutray/docutray-python/releases/tag/v0.1.0
