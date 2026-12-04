## 1. Model and resource

- [x] 1.1 `types/document_type.py`: `ValidationResult.reference_date: date | None` aliased to `referenceDate`.
- [x] 1.2 `resources/document_types.py`: `ValidateData` alias, `_validate_params()` (date → `YYYY-MM-DD`, str as given, `datetime` → `TypeError`), `reference_date` on sync and async `validate()`.
- [x] 1.3 `_response.py`: `reference_date` and `ValidateData` on both `with_raw_response.validate()`.

## 2. Tests and docs

- [x] 2.1 Tests: query parameter (str and date), no query when omitted, body unchanged with and without `dsl_rules`, list bodies, `datetime` rejected, `400` as `BadRequestError`, response parsing, sync/async/raw.
- [x] 2.2 Docstrings, README and CHANGELOG.
