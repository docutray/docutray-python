## MODIFIED Requirements

### Requirement: Version consistency verification
The workflow SHALL verify that the git tag version matches the version in `pyproject.toml` before building, and that `docutray.__version__` reported by the built wheel, installed in a clean environment, matches the tag before publishing. `pyproject.toml` SHALL be the only file that sets the version: `docutray.__version__` SHALL be read from the installed distribution metadata. This prevents releasing mismatched versions.

#### Scenario: Matching versions proceed
- **WHEN** tag `v1.2.3` is pushed and `pyproject.toml` contains `version = "1.2.3"`
- **THEN** the build SHALL proceed

#### Scenario: Mismatched versions fail
- **WHEN** tag `v1.2.3` is pushed and `pyproject.toml` contains `version = "1.2.0"`
- **THEN** the build SHALL fail with an error message indicating the mismatch

#### Scenario: Built wheel reports a different version
- **WHEN** tag `v1.2.3` is pushed and the built wheel, once installed, reports a `docutray.__version__` other than `1.2.3`
- **THEN** the build job SHALL fail with an error message indicating the mismatch and nothing SHALL be published

#### Scenario: Version read from metadata
- **WHEN** the installed `docutray` distribution has version `1.2.3`
- **THEN** `docutray.__version__` SHALL be `1.2.3` and requests SHALL send `User-Agent: docutray-python/1.2.3`

#### Scenario: Package not installed
- **WHEN** `docutray` is imported from a source tree without installed metadata
- **THEN** the import SHALL succeed and `docutray.__version__` SHALL be `0.0.0+unknown`

#### Scenario: Manual trigger skips version check
- **WHEN** the workflow is triggered via `workflow_dispatch`
- **THEN** the version consistency checks SHALL be skipped
