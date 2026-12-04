## MODIFIED Requirements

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
