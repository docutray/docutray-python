## Context

`validate(type_id, data, *, dsl_rules=NOT_GIVEN, reference_date=None)` already distinguishes "not given" (`NOT_GIVEN` sentinel) from "given as `None`" (test without DSL). `_validate_body()` builds the envelope when `dsl_rules` is given, and `_validate_params()` builds the query string, shared by the four entry points (sync, async, and their raw wrappers).

## Goals / Non-Goals

**Goals:** never use the API's deprecated shape detection; validate envelope-shaped documents as documents.

**Non-Goals:** a public `dry_run` argument (the mode is fully determined by `dsl_rules`); detecting the server version.

## Decisions

- **Derive `dryRun` from `dsl_rules` in `_validate_params()`.** `NOT_GIVEN` → `"false"`, anything else (`str`, `None`, `""`) → `"true"`. Both modes always send the flag, so the API never guesses. Keeping it in the shared helper updates all four entry points at once.
- **String values `"true"`/`"false"`.** The API accepts only those two literals (any other value is `400`), and httpx would serialize a Python `bool` as `true`/`false` too, but explicit strings make the wire format independent of the HTTP library.
- **Body unchanged.** The server contract for `dryRun=true` is exactly the envelope the SDK already sends.

## Risks / Trade-offs

- Older API deployments (before docutray/docutray#1443) only read `referenceDate` from the query string, so they ignore `dryRun`: dry runs still work through shape detection, but an envelope-shaped document is still read as a dry run there. The parent issue is deployed to production, so this only affects self-hosted or stale environments.
