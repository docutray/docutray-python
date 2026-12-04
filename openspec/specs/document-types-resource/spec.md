# Document Types Resource

## Purpose

Provides access to document type definitions, schemas, and validation capabilities for the DocuTray API.

## Requirements

### Requirement: List document types
The SDK SHALL provide a `document_types.list()` method that retrieves available document types from `/api/document-types` and returns a `Page[DocumentType]` with automatic pagination support.

#### Scenario: List all document types
- **WHEN** user calls `client.document_types.list()`
- **THEN** the SDK returns a `Page[DocumentType]` with `data`, pagination info, and iteration methods

#### Scenario: List with pagination
- **WHEN** user calls `client.document_types.list(page=2, limit=10)`
- **THEN** the SDK returns the second page with 10 items as `Page[DocumentType]`

#### Scenario: Search document types
- **WHEN** user calls `client.document_types.list(search="invoice")`
- **THEN** the SDK returns `Page[DocumentType]` with document types matching the search term

#### Scenario: Iterate all document types
- **WHEN** user calls `for doc_type in client.document_types.list().auto_paging_iter()`
- **THEN** the SDK yields all document types across all pages

### Requirement: Get document type by ID
The SDK SHALL provide a `document_types.get()` method that retrieves a specific document type from `/api/document-types/{id}`.

#### Scenario: Get existing document type
- **WHEN** user calls `client.document_types.get(type_id="dt_123")`
- **THEN** the SDK returns the `DocumentType` with full details including schema

#### Scenario: Get non-existent document type
- **WHEN** user calls `client.document_types.get(type_id="invalid")`
- **THEN** the SDK raises `NotFoundError`

### Requirement: Validate JSON data against document type
The SDK SHALL provide a `document_types.validate()` method that validates JSON data against a document type's schema via `/api/document-types/{id}/validate`. `data` SHALL accept an object or a list (a document whose root is a list, validated with `field[*]` rules). The optional keyword-only `reference_date` (a `date` or a `"YYYY-MM-DD"` string) SHALL be sent only as the `referenceDate` query parameter, never in the body, and `ValidationResult.reference_date` SHALL expose the `referenceDate` the API reports.

#### Scenario: Validate valid data
- **WHEN** user calls `client.document_types.validate(type_id="dt_123", data={"invoice_number": "INV-001", "total": 100})`
- **THEN** the SDK returns `ValidationResult` with zero errors

#### Scenario: Validate invalid data
- **WHEN** user calls `client.document_types.validate(type_id="dt_123", data={"total": "not-a-number"})`
- **THEN** the SDK returns `ValidationResult` with errors listing validation failures

#### Scenario: Pin the reference date
- **WHEN** user calls `client.document_types.validate("dt_123", data, reference_date=date(2024, 9, 30))` or passes `"2024-09-30"`
- **THEN** the request SHALL carry `?referenceDate=2024-09-30`, the JSON body SHALL be the same as without `reference_date` (including the `{data, dslRules}` dry-run envelope), and `result.reference_date` SHALL be `date(2024, 9, 30)` when the API echoes it

#### Scenario: No reference date
- **WHEN** `reference_date` is omitted
- **THEN** the request SHALL have no query string and `result.reference_date` SHALL be `None` if the API does not report one

#### Scenario: Datetime rejected
- **WHEN** `reference_date` is a `datetime`
- **THEN** the SDK SHALL raise `TypeError` and send no request

#### Scenario: Root-list document
- **WHEN** `data` is a list
- **THEN** the SDK SHALL send the list as the body, or as `data` inside the dry-run envelope when `dsl_rules` is given

### Requirement: Async client document types methods
The SDK SHALL provide `AsyncDocumentTypes` class with async versions accessible via `AsyncClient.document_types`.

#### Scenario: Async list document types
- **WHEN** user calls `await async_client.document_types.list()`
- **THEN** the SDK performs async HTTP request and returns list of `DocumentType`

### Requirement: Raw response access for document types
The SDK SHALL provide `with_raw_response` property on `DocumentTypes` resource.

#### Scenario: Get raw response from list
- **WHEN** user calls `client.document_types.with_raw_response.list()`
- **THEN** SDK returns `RawResponse` with HTTP details

#### Scenario: Get raw response from get
- **WHEN** user calls `client.document_types.with_raw_response.get(type_id="dt_123")`
- **THEN** SDK returns `RawResponse` with HTTP details

#### Scenario: Get raw response from validate
- **WHEN** user calls `client.document_types.with_raw_response.validate(type_id="dt_123", data={...})`
- **THEN** SDK returns `RawResponse` with HTTP details
