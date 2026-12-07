## MODIFIED Requirements

### Requirement: Validate JSON data against document type
The SDK SHALL provide a `document_types.validate()` method that validates a JSON document (an object, or a list for root-list documents) against a document type via `/api/document-types/{id}/validate`, with an optional keyword-only `reference_date` sent only as the `referenceDate` query parameter. Every request SHALL carry the `dryRun` query parameter.

#### Scenario: Validate valid data
- **WHEN** user calls `client.document_types.validate(type_id="dt_123", data={"invoice_number": "INV-001", "total": 100})`
- **THEN** the SDK returns `ValidationResult` with zero errors

#### Scenario: Validate invalid data
- **WHEN** user calls `client.document_types.validate(type_id="dt_123", data={"total": "not-a-number"})`
- **THEN** the SDK returns `ValidationResult` with errors listing validation failures

#### Scenario: Dry run with temporary rules
- **WHEN** user calls `client.document_types.validate("dt_123", data, dsl_rules=rules)`, with `rules` a string, `None` or `""`
- **THEN** the request SHALL carry `?dryRun=true` and the body SHALL be exactly `{"data": data, "dslRules": rules}`

#### Scenario: Stored rules
- **WHEN** `dsl_rules` is omitted
- **THEN** the request SHALL carry `?dryRun=false` and the body SHALL be `data` as given

#### Scenario: Envelope-shaped document with stored rules
- **WHEN** `dsl_rules` is omitted and `data` is an object whose root keys are exactly `data` and `dslRules`
- **THEN** the request SHALL carry `?dryRun=false` and the body SHALL be that object unchanged, so the API validates it as a document with the stored rules

#### Scenario: Pin the reference date
- **WHEN** user calls `client.document_types.validate("dt_123", data, reference_date=date(2024, 9, 30))` or passes the string `"2024-09-30"`
- **THEN** the request SHALL carry `referenceDate=2024-09-30` together with `dryRun`, the JSON body SHALL be the same as without `reference_date` (including the `{data, dslRules}` dry-run envelope), and `result.reference_date` SHALL be `date(2024, 9, 30)` when the API echoes it

#### Scenario: No reference date
- **WHEN** `reference_date` is omitted
- **THEN** the query string SHALL contain only `dryRun` and `result.reference_date` SHALL be `None` if the API does not report one

#### Scenario: Datetime rejected
- **WHEN** `reference_date` is a `datetime`
- **THEN** the SDK SHALL raise `TypeError` and send no request

#### Scenario: Root-list document
- **WHEN** `data` is a list
- **THEN** the SDK SHALL send the list as the body with `dryRun=false`, or as `data` inside the dry-run envelope with `dryRun=true` when `dsl_rules` is given
