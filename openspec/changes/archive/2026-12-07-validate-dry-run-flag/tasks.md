## 1. Resource

- [x] 1.1 `resources/document_types.py`: `_validate_params(reference_date, dsl_rules)` always returns `dryRun` (`"true"` when `dsl_rules` is given, `"false"` for `NOT_GIVEN`), combined with `referenceDate`; sync and async `validate()` pass `dsl_rules`.
- [x] 1.2 `_response.py`: both `with_raw_response.validate()` pass `dsl_rules` to `_validate_params()`.

## 2. Tests and docs

- [x] 2.1 Tests: every mode (stored rules, `dsl_rules` str/`None`/`""`) × with/without `reference_date` × sync/async/raw; envelope-shaped document sent as is with `dryRun=false`; list data; `datetime` rejected before the request in dry-run mode; `400` from a dry run. Updated query-string assertions in existing tests.
- [x] 2.2 Docstrings, README and CHANGELOG.
