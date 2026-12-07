## Why

`POST /api/document-types/{id}/validate` now takes an explicit `dryRun` query parameter (docutray/docutray#1438, PR docutray/docutray#1443, in production): `true` requires the body to be exactly `{data, dslRules}`, `false` makes the whole body the document, and omitting it falls back to detecting the dry run by the body's shape, which is deprecated (`Deprecation`/`Link` response headers). The SDK up to 0.5.0 never sends the flag, so it relies on the deprecated path and cannot validate, with the stored rules, a document whose root keys are exactly `data` and `dslRules`: the API reads it as a dry run (#39).

## What Changes

- `validate()` on `DocumentTypes`, `AsyncDocumentTypes` and both raw-response wrappers always sends `dryRun`: `true` when `dsl_rules` is given (a string, `None` or `""`; `NOT_GIVEN` is the only "not given"), `false` otherwise.
- The body is unchanged: the `{data, dslRules}` envelope in dry-run mode, the document itself otherwise. `reference_date` still travels as `referenceDate` and combines with `dryRun`.
- API deployments that predate the flag only read `referenceDate` from the query string, so they ignore `dryRun` and keep detecting by shape; the envelope keeps working there.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `document-types-resource`: the validate requirement states the `dryRun` query parameter for both modes.

## Impact

- **Code**: `resources/document_types.py` (`_validate_params()` takes `dsl_rules`), `_response.py` (both raw wrappers). Client layer only.
- **Tests**: `tests/test_validation.py` (`TestValidateDryRunFlag`: every mode × with/without `reference_date` × sync/async/raw; envelope-shaped document with `dryRun=false`; list data), updated query-string assertions in `TestValidateReferenceDate` and `tests/test_api_coverage.py`.
- **Docs**: docstrings, README, CHANGELOG (`Unreleased`).
- **Compatibility**: the public signature is unchanged; every validate request gains a query string.
