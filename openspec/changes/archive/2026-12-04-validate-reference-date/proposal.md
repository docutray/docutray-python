## Why

`POST /api/document-types/{id}/validate` accepts an optional `referenceDate` query parameter (`YYYY-MM-DD`, a UTC calendar day) that sets the date `today` stands for in DSL rules, and echoes the date used in the `200` response (docutray/docutray#1389). It also validates documents whose root is a JSON array with `field[*]` rules (docutray/docutray#1406). The SDK exposes neither: `validate()` has no way to pin `today`, `ValidationResult` drops `referenceDate`, and `data` is typed `dict[str, Any]`, so a root-list document is a type error (#35).

## What Changes

- `validate()` on `DocumentTypes`, `AsyncDocumentTypes` and both raw-response wrappers gains keyword-only `reference_date: str | date | None = None`, sent only as the `referenceDate` query parameter. A `date` is serialized as `YYYY-MM-DD`, a `str` is sent as given (the API answers `400` for any other format), a `datetime` raises `TypeError` before any request. The JSON body, including the `{data, dslRules}` dry-run envelope, is unchanged.
- `data` widens to `ValidateData = dict[str, Any] | list[Any]`.
- `ValidationResult.reference_date: date | None` (alias `referenceDate`, `populate_by_name=True`); `None` when the API does not send it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `document-types-resource`: the validate requirement covers `reference_date` and root-list documents.

## Impact

- **Code**: `resources/document_types.py`, `_response.py`, `types/document_type.py` (Client layer only; the HTTP layer already drops `None` query parameters).
- **Tests**: `tests/test_validation.py` (`TestValidateReferenceDate`, respx: query parameter, body unchanged, list bodies, `datetime` rejected, `400`, sync/async/raw).
- **Docs**: README, CHANGELOG (`Unreleased`).
- **Compatibility**: additive; no new API parameters beyond `referenceDate`.
