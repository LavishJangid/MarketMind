# MarketMind Project Status

## Current milestone: MM-085 — Advanced Dataset Quality Profiling

Milestone 1 (Foundation) and the Presentation Layer Shell & Overview are complete.
MM-021 added the backend dataset record value object, MM-022 added safe storage
path resolution, MM-023 added read-only backend registry loading/listing, and
MM-024 implemented registry registration/update writes. MM-026 adds
metadata-only updates with immutable dataset identity and storage paths.
MM-028 has a user-authorized re-baselined scope for a Parquet dataset file
writer; it is not claimed as a recovered original backlog requirement. It is
complete, committed, and CI-verified. MM-029 is complete, committed, pushed,
and CI-verified. MM-030 registered Parquet dataset loading is complete,
committed as `b584a12`, pushed, and CI-verified; the project owner confirmed
the GitHub Actions Tests workflow is green. MM-031 metadata inspection is complete, committed as `e1e64ec`, pushed, and CI-verified as confirmed by the project owner. MM-032 registered dataset preview is complete, merged, and CI-verified.

### Completed

#### Milestone 1 — Foundation (preserved unchanged)

- Established a `src`-based Python package and pytest/Ruff configuration.
- Added immutable settings (`marketmind.config.Settings`), shared exceptions
  (`marketmind.errors`), explicit logging (`marketmind.logging`), and the
  timezone-aware `DatasetMetadata` contract (`marketmind.contracts`).

#### Presentation Layer — Shell & Overview

- Added `plotly>=5.24` and `streamlit>=1.39` to `pyproject.toml` and installed
  them in the active Python environment (`streamlit 1.67.0`, `plotly 7.2.0`).
- Added `app` to Ruff's source configuration and first-party isort settings, and
  added `.` to pytest `pythonpath` in `pyproject.toml`.
- Added read-only registry inspection in `app/registry.py` using
  `Settings.data_dir` (`registry.json`) and validating entries with
  `marketmind.contracts.DatasetMetadata`. Missing registry files are treated as
  valid empty states; malformed or contract-violating files surface structured
  errors.
- Added restrained visual tokens and a Plotly-compatible layout helper in
  `app/ui/theme.py`.
- Added reusable UI components in `app/ui/components.py`: page header, KPI
  tiles, empty state, and error state.
- Added the Overview page (`app/views/overview.py`) presenting the platform
  introduction, live registry status KPIs, and industry availability cards for
  Retail & E-commerce, Banking & Marketing, and Hospitality without fabricated
  metrics or sample datasets.
- Added the Streamlit entry point and navigation shell (`app/main.py`) with
  MarketMind branding, sidebar navigation, configuration error handling, and
  explicit pending placeholders for industry analytics pages.
- Added registry and Streamlit `AppTest` UI tests in `tests/test_registry.py`
  and `tests/test_ui_app.py`.

#### Milestone 2 — Dataset Registry & Ingestion

- **MM-021 — Backend Dataset Record & Registry API:** added the immutable
  `marketmind.registry.DatasetRecord`, composing the existing
  `DatasetMetadata` with a portable relative `PurePosixPath`. The model rejects
  missing, absolute, traversing, and non-portable path shapes while leaving
  metadata field validation to the existing contract. It performs no registry
  I/O or filesystem resolution.
- Added focused model tests in `tests/test_dataset_record.py` for construction,
  immutability, path validation, and delegation to `DatasetMetadata` validation.
- No registry service methods or dependencies were added in MM-021.

- **MM-022 — Storage Path Policy & Secure Filesystem Resolver:** added
  `resolve_storage_path` to `marketmind.registry`. It accepts a `DatasetRecord`
  or `PurePosixPath`, resolves against `Settings.data_dir`, follows existing
  symlinks, and checks containment with `Path.is_relative_to()`.
- A valid missing destination is returned as an absolute normalized path;
  neither the target nor missing parent directories are created. Callers can
  check `Path.exists()` to distinguish it from an existing target.
- Added resolver tests for existing and nested files, invalid/root paths,
  existing outside paths, missing targets, no mutation, and symlinks. Symlink
  skips are limited to unsupported platforms and known permission/support
  failures. The existing registry symlink test was given the same narrow skip
  policy.

- **MM-023 — Backend Registry Loading & Listing:** added `load_registry(settings)`,
  returning an immutable tuple of validated `DatasetRecord` values. The
  versioned JSON schema is `{"schema_version": 1, "datasets": [...]}`; each
  record contains nested `metadata` and a relative `storage_path`.
- Missing registry files return an empty tuple. Malformed JSON, invalid
  structure, unsupported versions, duplicate IDs, and unmappable legacy
  records raise `RegistryFormatError`. Metadata and path contract violations
  raise the existing `DataContractError`; filesystem read errors propagate as
  `OSError` rather than being treated as an empty registry.
- Legacy list and `{"datasets": [...]}` envelopes are read only when each
  record includes a valid `storage_path`. Existing UI legacy records without a
  storage path cannot be represented as `DatasetRecord` and are rejected
  explicitly; no path is fabricated and no file is rewritten.
- Registry file and dataset paths are checked through the MM-022
  `resolve_storage_path` resolver. Duplicate dataset IDs are rejected;
  identical file contents under different IDs are accepted. No dependencies or
  write operations were added.
- Added `tests/test_backend_registry.py` for versioned and legacy reads, error
  handling, duplicate behavior, resolver integration, and returned tuple
  immutability.
- MM-023 changed `src/marketmind/registry.py`, added
  `tests/test_backend_registry.py`, and updated `PROJECT_STATUS.md`.
- At the MM-023 completion point, MM-024 and later work had not started.

- **MM-024 — Registry Registration & Update Operations:** complete, committed
  as `f6bf96c`, pushed to `main`, and CI-verified. It adds
  `register_dataset(settings, record)` and
  `update_dataset(settings, record)` while preserving the version 1 registry
  schema and existing loader API. Both validate inputs and the complete
  existing registry; registration rejects duplicate IDs, while updates match
  by the record's existing dataset ID and preserve unrelated entries.
- Registry writes serialize the full versioned document as readable UTF-8 JSON
  to a uniquely named temporary file in the resolved registry directory, flush
  and `fsync` it, then atomically replace `registry.json` with `os.replace()`.
  Temporary files are removed after failures. Writes create the configured
  data directory but do not create dataset paths.
- `load_registry()` retains legacy read support. Registration and update reject
  legacy list and `datasets` envelope formats. Malformed JSON, unsupported
  versions, invalid existing records, and filesystem failures are not reset or
  overwritten. Existing contract and registry-format exceptions are used; no
  new exception class was needed.
- Added `tests/test_registry_operations.py` for registration/update behavior,
  legacy and corruption safety, directory behavior, same-directory temporary
  files, and injected creation/write/flush/fsync/replace failures.
- Verification on Python 3.13.7: `python -m compileall -q src app tests`,
  `python -m ruff check .`, and `git diff --check` passed. `python -m pytest -v`
  completed with 125 passed, 6 skipped, 0 failed, and 0 errors. The focused
  `tests/test_registry_operations.py` run completed with 16 passed, 2 skipped,
  0 failed, and 0 errors. All six symlink tests skipped because Windows
  symlink creation returned WinError 1314. Pytest emitted one cache warning
  because `.pytest_cache` is not writable. `TEMP` and `TMP` were set to a
  temporary directory under the writable workspace for test runs.
- MM-025 registration capability was implemented as part of MM-024. MM-026 is
  complete, committed as `9cf79e1`, pushed to `main`, and CI-verified.

- **MM-026 — Metadata-only Updates with Immutable Identity/Storage Fields:**
  implemented `update_dataset_metadata(settings, dataset_id, metadata)`.
  It validates the supplied `DatasetMetadata`, requires its dataset ID to
  match the requested existing ID, preserves the stored storage path and
  record order, and persists through the existing atomic writer. The existing
  `update_dataset()` API and behavior remain unchanged.
- Added focused coverage for successful metadata updates, invalid and
  mismatched metadata, unknown IDs, identity/storage/order preservation, and
  atomic write failure safety.
- Verification on Python 3.13.7: compileall, Ruff, and `git diff --check`
  passed. `python -m pytest -v` completed with 129 passed, 6 skipped, 0 failed,
  and 0 errors. All six symlink tests skipped because Windows symlink creation
  returned WinError 1314. Pytest emitted one cache warning because
  `.pytest_cache` is not writable; `TEMP` and `TMP` were set to a workspace
  temporary directory.
- At the MM-026 completion point, MM-027 and later issues had not started.
  MM-026 is complete, committed as `9cf79e1`, pushed to `main`, and CI-verified.

- **MM-027 — Legacy Registry Compatibility / Explicit Migration Policy:**
  confirmed and tested versioned schema v1 as the canonical writable format.
  Legacy list and `datasets` envelope formats remain readable only when every
  record maps to a valid `DatasetRecord` with its own valid `storage_path`.
  Missing paths are never fabricated; invalid metadata, invalid paths, and
  mixed valid/invalid entries reject the entire load. Legacy reads preserve
  original file bytes. Registration, full-record update, and metadata-only
  update reject legacy registries without changing them. Malformed JSON and
  unsupported schema versions also remain protected from mutation. No automatic
  migration or schema upgrade is performed.
- No registry implementation changes were needed. Tests were added or extended
  in `tests/test_backend_registry.py` and `tests/test_registry_operations.py`;
  `PROJECT_STATUS.md` records the policy and verification.
- Verification on Python 3.13.7: compileall, Ruff, and `git diff --check`
  passed. `python -m pytest -v` completed with 145 passed, 6 skipped, 0 failed,
  and 0 errors. All six symlink tests skipped because Windows symlink creation
  returned WinError 1314. Pytest emitted one cache warning because
  `.pytest_cache` is not writable; `TEMP` and `TMP` were set to a workspace
  temporary directory.
- MM-027 is complete, committed as `5b43f42`, pushed to `main`, and CI-verified.
  At MM-027 completion, MM-028 and later issues had not started; this historical
  note describes the project state at that time.

- **MM-028 — Parquet Dataset File Writer (Re-baselined Scope):** implements
  `write_dataset_parquet(settings, record, dataframe, *, overwrite=False)` as
  a focused ingestion building block. The DataFrame is validated and written
  using the PyArrow Parquet engine to the destination resolved by
  `resolve_storage_path`. Missing parent directories are created only after
  validation and the overwrite check. A unique same-directory temporary file
  is fsynced; default publication uses `os.link()` for atomic no-clobber
  creation, while `overwrite=True` publishes with `os.replace()`. Unsupported
  hard-link publication errors propagate without a clobbering fallback.
  Cleanup errors are attached to the original write/publication exception
  instead of hiding it. Existing dataset files are refused by default.
- Empty DataFrames are allowed; their columns and dtypes are persisted and
  covered by a read-back test. The writer does not register or update registry
  metadata. Added runtime dependencies `pandas>=2.2` and `pyarrow>=18.0`; the
  active environment has pandas 3.1.1 and PyArrow 26.0.1 installed.
- Added `tests/test_parquet_writer.py` for Parquet round trips, nested paths,
  empty frames, overwrite behavior, invalid inputs and paths, serialization and
  replacement failures, a destination-creation race, temporary-file cleanup,
  and separation from registry mutation. Existing registry tests remain
  unchanged.
- Verification on Python 3.13.7: `python -m compileall -q src app tests`,
  `python -m ruff check .`, and `git diff --check` passed. `python -m pytest -v`
  completed with 155 passed, 7 skipped, 0 failed, and 0 errors. The seven
  symlink tests skipped because Windows returned WinError 1314 (symlink
  privilege unavailable). Pytest emitted one cache warning because
  `.pytest_cache` is not writable; `TEMP` and `TMP` were set to a workspace
  temporary directory.
- MM-028 is complete, committed as `149fc4f`, pushed to `main`, and CI-verified.
  Its re-baselined scope is documented above; the original backlog requirement
  was not recovered.

- **MM-029 — Dataset Ingestion Orchestrator:** added the public API
  `marketmind.ingestion.ingest_dataset(settings, record, dataframe) ->
  DatasetRecord`. It writes through `write_dataset_parquet()` with overwrite
  disabled, then registers through `register_dataset()`, returning the
  registered record. It does not duplicate serialization or registry logic.
- If writing fails, registration is not attempted. If registration fails after
  a successful write, the orchestrator removes that output file and re-raises
  the registration exception. Cleanup failures are attached as exception
  notes. Pre-existing dataset files are protected by the writer's no-clobber
  behavior; the registry/data-file workflow does not provide multi-process
  transaction guarantees.
- Added `tests/test_ingestion.py` for success/read-back, validation failures,
  write failure, duplicate-ID rollback, pre-existing file protection,
  corrupt/legacy registry failures, unrelated record preservation, and rollback
  cleanup failure behavior.
- Verification on Python 3.13.7: compileall, Ruff, and `git diff --check`
  passed. The dedicated ingestion tests reported 9 passed. The full suite
  reported 164 passed, 7 skipped, 0 failed, and 0 errors. All seven symlink
  tests skipped because Windows returned WinError 1314. Pytest emitted one
  cache permission warning; `TEMP` and `TMP` were set to a workspace temporary
  directory.
- MM-029 is complete, committed as `33acf10`, pushed to `main`, and verified
  successfully by GitHub Actions CI, as confirmed by the project owner.

- **MM-030 — Load Registered Parquet Datasets (re-baselined scope):** added
  `marketmind.ingestion.load_dataset(settings, dataset_id) -> pandas.DataFrame`.
  It validates the ID, finds the record through `load_registry()`, resolves the
  storage path through `resolve_storage_path()`, and reads with PyArrow via
  `pandas.read_parquet()`. Unknown IDs raise `DataContractError`; registry,
  path-resolution, missing-file, and Parquet decoding errors propagate. The
  operation does not modify registry or dataset bytes.
- Added focused tests in `tests/test_ingestion.py` for record selection and
  DataFrame equality, invalid and unknown IDs, missing dataset files, invalid
  Parquet data, registry format errors, explicit resolver use, and preservation
  of registry/dataset bytes.
- Verification on Python 3.13.7: compileall, Ruff, focused ingestion tests,
  full pytest, and `git diff --check` passed. The focused ingestion tests
  reported 18 passed and 1 skipped. The full suite reported 173 passed, 8
  skipped, 0 failed, and 0 errors. All eight skips were symlink tests blocked
  by Windows `WinError 1314`; pytest also reported a cache permission warning.
- MM-030 is complete, committed as `b584a12`, and pushed. The project owner
  confirmed the GitHub Actions Tests workflow is green. This corrects the
  earlier pending-review and no-commit statements.

- **MM-031 — Parquet Dataset Metadata Inspection:** added
  `marketmind.ingestion.inspect_dataset(settings, dataset_id)`, returning a
  frozen `DatasetInspection` with dataset ID, row and column counts, immutable
  `DatasetColumnInfo` entries containing names and readable Arrow types, and
  filesystem file size. It looks up records with `load_registry()`, resolves
  paths with `resolve_storage_path()`, and reads schema and row count from
  PyArrow Parquet metadata without loading a pandas DataFrame. Existing
  validation, registry, path, missing-file, and Parquet errors propagate.
- Added tests for successful and zero-row inspections, all invalid ID shapes,
  unknown IDs, missing and invalid Parquet files, malformed registries,
  outside-root symlinks, no DataFrame loading, byte preservation, and no
  unexpected filesystem changes.
- MM-031 is complete, committed as `e1e64ec`, pushed to `main`, and CI-verified; the project owner confirmed the GitHub Actions Tests workflow is green.

### Verification

- MM-031 verification on Python 3.13.7: `python -m compileall -q src app
  tests`, `python -m ruff check .`, and `git diff --check` passed. The focused
  selection `python -m pytest -v tests/test_ingestion.py -k inspect_dataset`
  reported 10 passed, 1 skipped, 0 failed, and 0 errors (11 selected; 19
  deselected). `python -m pytest -v tests/test_ingestion.py` reported 28
  passed and 2 skipped. The full `python -m pytest -v` suite reported 183
  passed, 9 skipped, 0 failed, and 0 errors. All nine skips were symlink tests
  blocked by Windows `WinError 1314` (symlink privilege unavailable). Pytest
  emitted one cache warning because `.pytest_cache` is not writable here.
- Python 3.12 is not installed in this environment and was not runtime-tested.
- No dependencies were added for MM-021, MM-022, or MM-023.
- The presentation-layer Streamlit startup and HTTP health checks were verified
  previously; they were not rerun for MM-023.

### Completed work — latest issues

- **MM-033 — Dataset Schema Validation:** added the standalone
  `marketmind.schema.validate_dataframe_schema(dataframe, expected_schema,
  *, nullable_columns=())` API. It reports missing columns, exact pandas
  dtype mismatches, duplicate names, null counts, and required-column null
  violations through immutable result objects. Unexpected columns remain
  diagnostic-only. Validation is read-only. The GitHub Actions Python 3.12
  suite passed with 224 passed, 0 skipped, 0 failures, and 0 errors.
- MM-033 was merged to `main` via PR #2 as
  `73c17ff90037f97c0000a669f1cc621f69dee15f` on 2026-12-01.
- **MM-034 — Schema Validation in Dataset Ingestion:** integrates the existing
  schema validator into `ingest_dataset()` through optional keyword-only
  `expected_schema` and `nullable_columns` arguments. When a schema is
  supplied, required columns, exact dtypes, duplicate labels, and required
  non-null constraints are checked before the Parquet writer or registry is
  called. Declared nullable columns may contain nulls. Omitting the schema
  preserves the existing call behavior. Validation failures raise
  `DataContractError` and leave the dataset directory, Parquet files, and
  registry untouched. Focused tests cover validation failures, nullability,
  and backward compatibility. GitHub Actions on Python 3.12 passed: compileall,
  Ruff, and the full pytest suite (230 passed, 0 skipped, 0 failures, 0 errors).
  Local execution was not available through the GitHub connector.
- MM-034 was merged to main via PR #3 as
  9969685410a486c709e003d4ce469a52f86920f3 on 2026-12-01; its main-branch
  GitHub Actions workflow passed.
- MM-035 — DataFrame Schema Inference (re-baselined scope): adds
  infer_dataframe_schema(dataframe), returning an immutable mapping of
  DataFrame column names to exact pandas dtype strings. The result is directly
  compatible with expected_schema in the existing validator and ingestion
  API. Non-DataFrame inputs, non-string/blank labels, and duplicate labels are
  rejected with DataContractError. Nullability is deliberately not inferred;
  callers declare nullable columns explicitly. Empty-column DataFrames return
  an empty immutable mapping. Focused tests cover dtype fidelity, direct reuse,
  immutability, invalid labels, empty frames, and input preservation. GitHub
  Actions on Python 3.12 passed: compileall, Ruff, and the full pytest suite
  (240 passed, 0 skipped, 0 failures, 0 errors). The verified test run was
  triggered from the implementation/test commits; the final follow-up commit
  only consolidates imports and formatting.


### MM-036 — Persist Dataset Schema in Registry (re-baselined scope)

- Added optional immutable `DatasetMetadata.schema` metadata containing exact
  pandas dtype strings by column. Invalid schema mappings, blank/non-string
  column names, and blank/non-string dtype values are rejected.
- Registry JSON now serializes and parses schema metadata when present. Existing
  versioned records and legacy records without schema remain readable; absent
  schemas remain absent rather than being fabricated.
- Dataset ingestion validates an explicitly supplied `expected_schema`, or
  falls back to schema already attached to the record metadata. After
  validation, it infers the observed DataFrame schema using
  `infer_dataframe_schema()` and persists that immutable mapping with the
  registered record. Nullability remains an explicit validation input and is
  not inferred.
- Metadata-only registry updates preserve an existing schema when callers
  update the other metadata fields without supplying a replacement schema.
- Added focused tests for schema contract validation/immutability, registry
  round-tripping and backward compatibility, automatic inference/persistence,
  validation-before-write, schema preservation during metadata-only updates,
  and malformed persisted schemas.
- Scope was re-baselined because no original MM-036 requirements were present
  in the repository or GitHub issues. No registry version bump or automatic
  legacy migration was introduced.
- Verification: GitHub Actions on Python 3.12 passed compileall, Ruff, and the full pytest suite (253 passed, 0 skipped, 0 failures, 0 errors). Run: https://github.com/LavishJangid/MarketMind/actions/runs/46702540180.


### MM-037 — Dataset Quality Profiling (re-baselined scope)

- Added `marketmind.quality.profile_dataframe(dataframe)`, returning immutable
  dataset and per-column quality summaries: row/column counts, duplicate-row
  count, null counts and fractions, non-null unique counts, and numeric minimum,
  maximum, mean, median, and sample standard deviation.
- Numeric statistics ignore nulls; unavailable values are represented as
  `None`. Null fractions are zero for empty DataFrames. Boolean columns receive
  cardinality/null diagnostics but no numeric descriptive statistics.
- Invalid DataFrame inputs and duplicate, blank, or non-string column labels
  are rejected through the existing `DataContractError` contract. Profiling is
  read-only and adds no dependencies or registry changes.
- Added focused tests in `tests/test_quality.py` for numeric and categorical
  profiles, null handling, duplicates, empty/all-null data, invalid inputs,
  immutability, and input preservation.
- Scope was re-baselined because original MM-037 requirements were not present
  in the repository or GitHub issues.
- Verification: GitHub Actions on Python 3.12 passed compileall, Ruff, and the full pytest suite. Run: https://github.com/LavishJangid/MarketMind/actions/runs/46703615608. MM-037 was merged to main via PR #6 as `b07ec5c18b8ee947489d8d858974d79c8c52c9b3` on 2026-12-01.


### MM-038 — Configurable Dataset Quality Rules (re-baselined scope)

- Added `marketmind.quality_rules.ColumnQualityRule` and
  `validate_dataframe_quality(dataframe, rules)` for per-column maximum null
  fraction, non-null uniqueness, and inclusive numeric minimum/maximum rules.
- The immutable validation result reports each failed rule with its column,
  observed value/count, and expected threshold. Missing configured columns are
  reported as violations; nulls are evaluated separately and excluded from
  uniqueness and range checks.
- Rule configuration validates finite thresholds, null-fraction bounds,
  boolean uniqueness flags, and ordered finite numeric range bounds. Range
  constraints reject non-numeric and boolean columns. Invalid DataFrames,
  column labels, and rule mappings use the existing `DataContractError`.
- Added focused tests for passing and failing rules, inclusive range bounds,
  null handling, repeated values, missing columns, empty frames, invalid
  configuration/inputs, immutability, and input preservation.
- Scope was re-baselined because original MM-038 requirements were not present
  in the repository or GitHub issues. No new dependencies were added.
- GitHub Actions run #46708700582 passed on Python 3.12: compileall, Ruff, and the full pytest suite (324 passed, 0 skipped, 0 failures, 0 errors). PR #16 was merged to main as b7a600e52a61150022c8c9e0fd28527abddfa625 on 2026-12-01.


- **MM-037 — Dataset Quality Profiling (Re-baselined Scope):** added immutable
  DataFrame quality profiles covering dimensions, duplicate rows, per-column
  null counts/fractions, non-null unique counts, and numeric summary statistics.
  PR #6 is merged as `b07ec5c18b8ee947489d8d858974d79c8c52c9b3`; GitHub Actions
  run #46703615608 passed compileall, Ruff, and the full pytest suite.
- **MM-038 — Dataset Quality Rules (Re-baselined Scope):** added configurable
  null-fraction, uniqueness, and numeric range rules with immutable validation
  diagnostics. PR #7 is merged as `bbb0380c971f3b587ecbf4480858d5226b43ae88`;
  GitHub Actions run #46704072794 passed compileall, Ruff, and the full pytest
  suite.
- **MM-039 — Schema Drift Detection (Re-baselined Scope):** implementation
  compares registry-stored pandas dtype metadata with the actual registered
  Parquet footer schema, reporting missing, unexpected, and type-changed
  columns. It inspects Parquet metadata without loading dataset rows and does
  not modify registry or dataset files. Focused tests cover unchanged schemas,
  missing/unexpected columns, type changes, pandas string dtype compatibility,
  absent baselines, invalid/unknown IDs, immutability, and read-only behavior.
  GitHub Actions run #46704886884 passed compileall, Ruff, and the full pytest suite; run #46704901271 also passed. PR #8 was merged to main as `7ffaa7943e89bfcec6a4ba4ba9132823762e3ff8` on 2026-12-01.


### MM-040 — Dataset Validation Report (Re-baselined Scope)

- Added `marketmind.validation_report.build_dataset_validation_report(settings, dataset_id, rules=None)` and the immutable `DatasetValidationReport` result.
- The report combines the registered Parquet schema-drift result, a dataset-wide quality profile, and configured quality-rule diagnostics. Its `is_valid` property is true only when the stored schema has no drift and every configured quality rule passes.
- Schema comparison reads the Parquet footer; row loading is performed for the profiling and quality-rule checks that require actual values. The report builder is read-only and does not modify registry or dataset files.
- Quality rules are optional. When omitted, the report still profiles the dataset and returns an empty, passing quality-rule result.
- Added focused tests for combined diagnostics, passing and failing reports, schema drift, omitted rules, invalid inputs, unknown datasets, immutability, and persisted data preservation.
- Scope was re-baselined because original MM-040 requirements were not present in the repository or GitHub issues. GitHub Actions run #46709105489 passed on Python 3.12: compileall, Ruff, and the full pytest suite (334 passed, 0 skipped, 0 failures, 0 errors). PR #17 was merged to main as 8864d7d4907d59768f4f7589c3ac5b50968bcd82 on 2026-12-01.


### MM-041 — Retail Transaction Data Preparation (re-baselined scope)

- Added marketmind.retail.prepare_retail_transactions(dataframe) for UCI
  Online Retail-style transaction tables. It normalizes source headers, checks
  required fields, parses transaction dates and numeric values, and returns a
  stable eight-column output without mutating the input.
- Missing descriptions and customer IDs are retained; malformed/non-integral
  customer IDs become missing. Rows with missing transaction/stock identifiers,
  invalid dates or numeric values, non-positive quantities/prices, and
  cancellation invoice numbers (prefix C) are excluded. Optional source
  fields absent from input are represented as missing; extra fields are ignored.
- Added focused tests for header normalization, schema errors, cancellation and
  invalid-row filtering, nullable customer IDs, deterministic output, row
  ordering, and input immutability.
- Scope was re-baselined because an original MM-041 requirement was not present
  in the repository or accessible issue backlog. No dataset files or
  dependencies are added. GitHub Actions run #46707870564 passed on Python 3.12: compileall, Ruff, and the full pytest suite (310 passed, 0 skipped, 0 failures, 0 errors). PR #11 was merged to main as 2cdd6af0ca43d1b7e970860f1df344c54c1a2295 on 2026-12-01.


### MM-042 — Retail Sales KPIs and Revenue Trends (re-baselined scope)

- Added `marketmind.retail_metrics` with immutable headline sales KPIs and
  daily/monthly aggregations. Gross revenue is quantity multiplied by unit
  price; order counts use distinct invoice numbers; average order value is
  revenue divided by distinct invoices.
- Validates prepared transaction columns and rejects missing identifiers,
  invalid timestamps, non-finite/non-positive numeric values, and fractional
  quantities. Empty datasets return zero headline KPIs and stable empty
  aggregation schemas.
- Added tests for headline metrics, multi-line invoices, daily/monthly periods,
  empty input, invalid contracts, deterministic results, and input immutability.
- Scope re-baselined because the original MM-042 backlog description was not
  present in the repository or accessible GitHub issues. No new dependency.
- Verification: GitHub Actions run #46900927328 passed on Python 3.12: compileall, Ruff, and the full pytest suite (358 passed, 0 skipped, 0 failures, 0 errors). PR #21 was merged to main as 4d67bf7e901fa33f3a6a4ead48b74f7715fa7597 on 2026-12-02.


### MM-043 — Retail Product Performance Analytics (re-baselined scope)

- Added marketmind.retail_products.aggregate_product_performance to report
  units sold, gross revenue, distinct invoices, and weighted average selling
  price by stock code.
- Product rows sort by revenue descending, units descending, and stock code
  ascending. The representative description is the most frequent non-empty
  value, with alphabetical tie-breaking; missing descriptions remain missing.
- Extracted shared prepared-sales validation into
  marketmind.retail_validation.validate_retail_sales and reused it in the
  MM-042 metrics module. Validation checks identifiers, timestamps, positive
  finite values, integral quantities, and input immutability.
- Added tests for aggregation, ranking tie-breaks, description selection,
  missing/absent descriptions, empty data, invalid input, determinism, and
  immutability.
- Scope re-baselined because the original MM-043 backlog description was not
  present in the repository or accessible GitHub issues. No new dependency.
- Verification: GitHub Actions run #46901565057 passed on Python 3.12: compileall, Ruff, and the full pytest suite (370 passed, 0 skipped, 0 failures, 0 errors). PR #23 was merged to main as 5426ca7dc7f69120bb725a5d567c99c0bd0d7c87 on 2026-12-02.


### MM-044 — Retail Customer RFM Segmentation (re-baselined scope)

- Added marketmind.retail_customers.calculate_customer_rfm for identified
  customers. It reports first/last purchase timestamps, recency in whole days,
  frequency as distinct invoice count, and monetary value as summed gross
  transaction revenue.
- Missing or invalid customer IDs are excluded, not fabricated. An explicit
  analysis date is supported and cannot precede the latest transaction; when
  omitted, the maximum transaction date is used for deterministic recency.
- Quantile scores are deliberately omitted because small samples and tied
  values can produce unstable or misleading segments; raw RFM metrics are
  exposed for downstream, sample-aware segmentation.
- Added tests for known RFM values, default/explicit dates, missing IDs,
  invalid dates, required customer identifiers, empty data, determinism, and
  input immutability.
- Scope re-baselined because the original MM-044 backlog description was not
  present in the repository or accessible GitHub issues. No new dependency.
- GitHub Actions run #46709466161 passed on Python 3.12: compileall, Ruff, and the full pytest suite (343 passed, 0 skipped, 0 failures, 0 errors). PR #18 was merged to main as 96b89ce1594c0ec457698207300b602cc5dc16b0 on 2026-12-01.


### MM-045 — Retail Customer Cohort and Retention Analysis (re-baselined scope)

- Added marketmind.retail_cohorts.calculate_customer_cohort_retention for
  first-purchase-month cohorts, monthly active distinct customers, cohort size,
  zero-based cohort age, and retention rates.
- Missing activity months within the observed horizon are represented as zero.
  No months beyond the observation month are generated. The final month is
  flagged partial unless the observation cutoff is its calendar month-end.
  Callers may supply observation_end to assert a later data-coverage boundary;
  by default the latest transaction date is used.
- Added build_cohort_retention_matrix; NaN cells represent cohort ages beyond
  that cohort's observed window, not zero retention.
- Missing/invalid customer IDs are excluded without inventing identities.
  Added tests for repeat activity, zero-activity months, year boundaries,
  partial/full observation months, invalid cutoffs, empty data, matrix output,
  determinism, and input immutability.
- Scope re-baselined because the original MM-045 backlog description was not
  present in the repository or accessible GitHub issues. No new dependency.
- GitHub Actions run #46709911955 passed on Python 3.12: compileall, Ruff, and the full pytest suite (354 passed, 0 skipped, 0 failures, 0 errors). PR #19 was merged to main as ee7bdf4ad7386c3a851d15dfb2a3c4c550c9df44 on 2026-12-01.



### MM-046 — Retail Analytics Dashboard: Dataset Selection and Sales Overview (re-baselined scope)

- Replaced the Retail & E-commerce pending placeholder with a registered-data
  dashboard. The view discovers canonical retail records through the backend
  registry, supports dataset selection, and loads the chosen Parquet dataset
  through the existing read-only ingestion API.
- Added headline gross revenue, units sold, distinct invoices, distinct
  products, and average order value using the existing retail metrics module.
  Added a Plotly daily gross-revenue trend using MarketMind layout defaults.
- Empty registries, absent retail datasets, empty transaction tables, registry
  failures, unreadable files, and invalid prepared-retail schemas receive
  explicit UI states; no sample metrics or synthetic charts are generated.
- Banking and hospitality navigation remain unchanged. Product/customer
  drilldowns, date filters, and ingestion UI are outside this issue's scope.
- Added Streamlit AppTest coverage for real KPI calculations, daily chart
  rendering, retail-only dataset selection, empty state, and invalid schemas.
- Scope re-baselined because the original MM-046 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46901084448 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (358 passed, 0 skipped, 0 failures, 0 errors).
  PR #21 was merged to main as 4d67bf7e901fa33f3a6a4ead48b74f7715fa7597 on
  2026-12-02; issue #20 is closed.



### MM-047 — Retail Geographic Sales Performance (re-baselined scope)

- Added `marketmind.retail_geography.aggregate_country_performance` for
  country-level units, gross revenue, distinct invoices, distinct identified
  customers, average order value, and revenue share.
- Country labels are trimmed; missing/blank country values are excluded from
  geographic groups. Revenue share is normalized over included country groups.
  Missing customer IDs do not remove valid sales rows and are excluded from
  distinct-customer counts.
- Results sort by gross revenue descending and country ascending, with stable
  typed empty output. The function reuses prepared-retail validation, is
  deterministic, and does not mutate the input.
- Added tests for country aggregation, missing values, distinct customers,
  deterministic tie-breaking, empty inputs, invalid contracts, and immutability.
- Scope re-baselined because the original MM-047 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46901736730 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (370 passed, 0 skipped, 0 failures, 0 errors).
  PR #23 was merged to main as 5426ca7dc7f69120bb725a5d567c99c0bd0d7c87 on
  2026-12-02; issue #22 is closed.


### MM-048 — Retail Product Performance Dashboard (re-baselined scope)

- Extended the registered-data Retail & E-commerce dashboard with product-level
  performance from `marketmind.retail_products.aggregate_product_performance`.
- Added a revenue-ranked product table with code, description, units, gross
  revenue, invoice count, and weighted average selling price, plus a bounded
  top-N selector and Plotly revenue chart.
- Monetary values remain in the source dataset's currency; no currency symbol
  or conversion is assumed. Empty datasets retain an explicit no-transactions
  state, and no sample/demo values are generated.
- Added Streamlit AppTest coverage for product metrics, ranking, top-N
  interaction, empty datasets, and compatibility with existing dashboard views.
- Scope re-baselined because the original MM-048 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46902370125 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (372 passed, 0 skipped, 0 failures, 0 errors).
  PR #25 was merged to main as 33c867131b9d5a83e7ca8cde3cfb151fbb8c06a6 on
  2026-12-02; issue #24 is closed.


### MM-049 — Retail Customer RFM Dashboard (re-baselined scope)

- Extended the registered-data retail dashboard with customer-level raw RFM
  metrics from `marketmind.retail_customers.calculate_customer_rfm`.
- Added identified-customer count, a monetary-value-ranked customer table,
  bounded top-N selection, and a frequency-versus-monetary scatter plot colored
  by recency. The latest transaction date is shown as the analysis reference.
- Missing/invalid customer IDs are excluded by the existing analytics contract.
  Datasets without customer_id or without identified customers show explicit
  empty states while preserving sales and product analytics. No quantile scores
  or unsupported segment labels are assigned.
- Added AppTest coverage for expected RFM values, ranking, top-N interaction,
  missing customer identifiers, and all-unidentified datasets.
- Scope re-baselined because the original MM-049 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46903199727 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (375 passed, 0 skipped, 0 failures, 0 errors).
  PR #27 was merged to main as 35062391e4a83ac1ec44b46d41a4a9b5b678698f on
  2026-12-02; issue #26 is closed.


### MM-050 — Retail Customer Cohort Retention Dashboard (re-baselined scope)

- Extended the retail dashboard with monthly cohort retention using the
  existing tidy cohort and retention-matrix analytics APIs.
- Added a Plotly heatmap for acquisition month versus months since first
  purchase, plus a detail table with cohort size, active customers, retention
  rate, and partial-month status.
- The latest partial observation month is explicitly flagged. Blank heatmap
  cells remain unobserved cohort ages, not zero retention. Missing/invalid
  customer IDs are excluded; datasets without identified customers show an
  explicit empty state without hiding sales or product analytics.
- Added AppTest coverage for heatmap rendering, expected cohort values,
  partial-month disclosure, missing IDs, and existing dashboard compatibility.
- Scope re-baselined because the original MM-050 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46903997374 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (375 passed, 0 skipped, 0 failures, 0 errors).
  PR #29 was merged to main as 267286e93e931581ac8ecb4d680bd902af396788 on
  2026-12-02; issue #28 is closed.

### MM-051 — Retail Revenue Concentration and Pareto Analysis (re-baselined scope)

- Added `marketmind.retail_concentration.calculate_product_revenue_concentration`
  using the existing deterministic product-performance aggregation.
- Reports product rank, gross revenue, revenue share, cumulative revenue share,
  cumulative catalog share, and membership in the 80% revenue threshold group.
  The first product that reaches or crosses the threshold is included.
- Extended the retail dashboard with the number of products needed to reach
  80% of revenue, their catalog share, a ranked detail table, and a cumulative
  revenue Pareto chart with an 80% reference line.
- Empty input has a stable typed result. Threshold validation, deterministic
  ordering, and input immutability are covered. No currency conversion or new
  dependencies are introduced.
- Scope re-baselined because the original MM-051 requirement was not present
  in the repository or accessible GitHub issue backlog.
- GitHub Actions run #46904797134 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (389 passed, 0 skipped, 0 failures, 0 errors).
  PR #31 was merged to main as 8c572c0d7f7a76d2c30d8c7d99402c53bcb913ab on
  2026-12-02; issue #30 is closed.

### MM-052 — Retail Basket Size and Order Economics (re-baselined scope)

- Added `marketmind.retail_orders.aggregate_invoice_performance` to produce
  deterministic invoice-level gross revenue, units sold, distinct product
  count, line count, and invoice timestamp.
- Added immutable `OrderEconomicsSummary` and
  `summarize_order_economics` for order count, total revenue, average/median
  order value, average units per order, and average distinct products per order.
- Extended the retail dashboard with basket KPIs, an invoice detail table,
  and an order-value distribution histogram. Missing customer IDs do not
  exclude valid invoices.
- Added tests for distinct invoice/product counts, nullable customer IDs,
  empty output, deterministic ordering, and input immutability.
- Scope re-baselined because the original MM-052 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46905761486 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (395 passed, 0 skipped, 0 failures, 0 errors).
  PR #33 was merged to main as 7c77a3acf1f9b7163f2f34a9fb17316bb5b3e6f5 on
  2026-12-02; issue #32 is closed.

### MM-053 — Retail Day-of-Week Sales Patterns (re-baselined scope)

- Added `marketmind.retail_weekdays.aggregate_weekday_sales` for gross revenue,
  units sold, distinct invoices, and average order value by observed weekday.
- Weekday results are ordered Monday through Sunday and include only weekdays
  present in the selected dataset; missing weekdays are not inferred as zero.
- Extended the retail dashboard with a weekday detail table and Plotly gross
  revenue comparison chart.
- Added unit and Streamlit AppTest coverage for calendar ordering, distinct
  invoice counts, missing weekdays, empty data, and dashboard compatibility.
- Scope re-baselined because the original MM-053 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46906575047 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (399 passed, 0 failures).
  PR #35 was merged to main as 94941f6b9068245b1ead6dd6914a5dc4943afd21 on
  2026-12-02; issue #34 is closed.

### MM-054 — Retail Repeat Purchase and Customer Loyalty Metrics (re-baselined scope)

- Added immutable `RepeatPurchaseSummary`,
  `summarize_repeat_purchase_behavior`, and
  `aggregate_customer_purchase_frequency` for identified retail customers.
- Frequency is based on distinct invoice counts, not transaction lines. Summary
  metrics include one-time/repeat customers, repeat-customer rate, average
  invoices per customer, repeat-customer revenue, and repeat-revenue share.
- Extended the retail dashboard with repeat-purchase KPI cards, a frequency
  distribution table, and a Plotly customer-frequency chart.
- Missing/invalid customer IDs are excluded; datasets without identified
  customers show an explicit empty state without hiding sales/order analytics.
- Added tests for repeat and one-time customers, missing IDs, stable empty
  outputs, deterministic results, and input immutability.
- Scope re-baselined because the original MM-054 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46907423236 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (405 passed, 0 failures).
  PR #37 was merged to main as 24d04b814bd7fda37f88a44853565071742cd2e3 on
  2026-12-02; issue #36 is closed.

### MM-055 — Retail Customer Revenue Concentration (re-baselined scope)

- Added `marketmind.retail_customer_concentration.calculate_customer_revenue_concentration`
  to rank identified customers by monetary value and calculate revenue share,
  cumulative revenue share, cumulative customer share, and top-group membership.
- The default top group is 10% of identified customers, using ceiling semantics
  so at least one customer is included when the dataset has identified buyers.
  Ties are resolved by customer ID ascending after revenue descending.
- Extended the retail dashboard with top-10%-customer revenue share, group
  count, a ranked detail table, and a cumulative customer-revenue chart.
- Missing/invalid customer IDs are excluded. Added tests for configurable
  fractions, stable empty output, deterministic ordering, and immutability.
- Scope re-baselined because the original MM-055 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46908417202 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (418 passed, 0 failures).
  PR #39 was merged to main as bcdca0432461a3e7f1f2a4a8435d0e028da857db on
  2026-12-02; issue #38 is closed.

### MM-056 — Bank Marketing Dataset Preparation (re-baselined scope)

- Added `marketmind.banking.prepare_bank_marketing` for the canonical 17-field
  UCI `bank-full.csv` schema, with normalized headers and a stable output
  ending in boolean `subscribed`.
- Validates finite integral numeric fields and business-domain boundaries;
  normalizes categories, preserves explicit unknown values, negative balances,
  and the `pdays=-1` never-contacted sentinel.
- Extra columns are ignored; input row order is preserved and input is never
  mutated. No dataset files are committed and no new dependencies are added.
- Added tests for schema, header normalization, category cleanup, numeric
  boundaries, target validation, empty data, determinism, and immutability.
- Scope re-baselined because the original MM-056 requirement was not present
  in the repository or accessible GitHub issue backlog.
- GitHub Actions run #46909641890 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (437 passed, 0 failures).
  PR #41 was merged to main as 543f053947040330ef3900c428729000886f38ea on
  2026-12-02; issue #40 is closed.

### MM-057 — Banking Campaign Performance Analytics Dashboard (re-baselined scope)

- Added immutable `BankCampaignSummary`, `summarize_bank_campaign`, and
  `aggregate_campaign_by_segment` for prepared Bank Marketing data.
- Reports contacts, subscriptions, conversion rate, average/median call
  duration, average campaign contacts, and segment-level conversion metrics.
- Added the registered-data Banking & Marketing Streamlit page with dataset
  selection, KPI cards, an allowlisted segment selector, detail table, and
  Plotly conversion-rate chart. Navigation now routes to this dashboard.
- Added AppTest coverage for real registered data, segment selection, empty
  registry/dataset states, and invalid prepared data.
- Scope re-baselined because the original MM-057 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46911086548 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (449 passed, 0 failures).
  PR #43 was merged to main as 8571929dc1d0654812c95bfa0ae2de968e9aa4a6 on
  2026-12-02; issue #42 is closed.

### MM-058 — Bank Campaign Contact Frequency Analysis (re-baselined scope)

- Added `marketmind.banking_frequency.aggregate_conversion_by_campaign_contacts`
  to aggregate campaign rows, subscriptions, conversion rate, and average call
  duration by exact current-campaign contact count.
- Contact-count groups are sorted numerically and no arbitrary bins or
  unobserved contact-count groups are generated.
- Extended the Banking & Marketing dashboard with a contact-frequency detail
  table and Plotly conversion trend. The UI explicitly notes that observed
  differences are descriptive and do not establish a causal call effect.
- Added unit and AppTest coverage for exact grouping, ordering, empty data,
  and dashboard rendering.
- Scope re-baselined because the original MM-058 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions run #46911987659 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (452 passed, 0 failures).
  PR #45 was merged to main as 9a65627bf9636e2649388acbc9ff3c08ccab4b40 on
  2026-12-02; issue #44 is closed.

### MM-059 — Bank Marketing Logistic Regression Baseline (re-baselined scope)

- Added `marketmind.banking_model.train_bank_marketing_baseline` with a
  deterministic stratified holdout split and a scikit-learn preprocessing
  pipeline (numeric scaling, categorical one-hot encoding, logistic regression).
- Reports accuracy, precision, recall, F1, ROC-AUC, average precision, a
  fixed-label confusion matrix, split sizes, and holdout positive rate.
- Explicitly excludes `duration`, which is only known after the call and would
  leak post-contact information into a pre-contact subscription model.
- Validates split configuration and minimum class counts; added tests for
  reproducibility, feature leakage exclusion, metrics, and immutability.
- Scope re-baselined because the original MM-059 requirement was not present
  in the repository or accessible GitHub issue backlog. Added runtime dependency
  `scikit-learn>=1.5`.
- GitHub Actions run #46913288887 passed on Python 3.12 after merge: compileall,
  Ruff, and the full pytest suite (466 passed, 0 failures).
  PR #47 was merged to main as 620d1b3d970cd56e977d62d9d67e9e3431f5f9f0 on
  2026-12-02; issue #46 is closed.


### MM-060 — Bank Marketing Model Evaluation Dashboard (re-baselined scope)

- Extended the immutable MM-059 baseline result with holdout labels and
  positive-class probabilities, allowing all diagnostics to use the exact
  stratified test partition.
- Added a registered-data Banking & Marketing model evaluation section with
  accuracy, precision, recall, F1, ROC-AUC, and average precision KPIs; ROC and
  precision-recall curves; and a fixed-label confusion-matrix heatmap.
- The dashboard discloses that `duration` is excluded and that holdout scores
  are split-dependent estimates, not guaranteed production performance.
  Insufficient or single-class datasets show a nonfatal unavailable state while
  existing descriptive campaign analytics remain visible.
- Added model-result and Streamlit AppTest coverage for holdout outputs, plots,
  metrics, small datasets, and single-class datasets.
- Scope re-baselined because the original MM-060 requirement was not present
  in the repository or accessible GitHub issue backlog. No new dependencies.
- GitHub Actions PR runs #46914721557 and #46914793362 passed on Python 3.12:
  compileall, Ruff, and the full pytest suite (468 passed, 0 failures).
- PR #51 was merged to main as 80fd3ac03cca97990f6c99ca852c7060bcebcae4 on
  2026-12-02; issue #50 is closed.


### MM-061 — Dataset Quality & Validation Dashboard (re-baselined scope)

- Added a registered-dataset quality page with row/column/duplicate KPIs and
  column-level null, cardinality, and numeric profiling.
- Integrated existing schema-drift and validation-report APIs, including
  missing/unexpected columns, type mismatches, and optional session-local
  null, uniqueness, and numeric-range rules.
- The dashboard is read-only: it does not modify registered datasets or
  registry metadata, and it does not persist quality rules.
- Added Streamlit AppTest coverage for empty and populated registry states.
- Scope re-baselined because the original MM-061 requirement was not present
  in repository docs or the accessible GitHub issue backlog.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (470 passed, 0 failures). PR #52 was merged to main as
  39aa50ee880e4033a4f2a0ce04a847591b3ad89e on 2026-12-03.

### MM-062 — Bank Marketing Model Feature Importance & Interpretation (re-baselined scope)

- Extended the existing leakage-aware logistic-regression baseline with
  immutable feature-effect diagnostics extracted from the fitted training
  pipeline. Effects are ranked deterministically by absolute coefficient.
- Numeric inputs are standardized and categorical inputs are one-hot encoded.
  The dashboard labels coefficients as model associations, not causal effects;
  the post-contact duration feature remains excluded.
- Added a bounded top-N feature table and horizontal coefficient chart to the
  Banking & Marketing model evaluation section.
- Added deterministic unit tests and Streamlit AppTest coverage while
  preserving existing holdout metrics and descriptive analytics.
- Scope re-baselined because the original MM-062 requirement was not present
  in repository docs or the accessible GitHub issue backlog. No new dependencies.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (472 passed, 13 warnings, 0 failures). PR #54 was merged to main as
  7349cc5fb99a174a15c2047cd2b2239e53aadfb8 on 2026-12-03.


### MM-063 — Bank Marketing Decision Threshold Analysis (re-baselined scope)

- Added the evaluate_classification_threshold API with immutable confusion
  counts, precision, recall, specificity, and F1 at a validated probability
  threshold. Probabilities equal to the threshold are positive; zero-denominator
  metrics are zero.
- Added a Banking dashboard threshold slider and corresponding metrics and
  confusion matrix using the exact existing holdout predictions. The model is
  not retrained and baseline 0.5 evaluation metrics remain unchanged.
- Added focused unit and Streamlit AppTest coverage for boundary thresholds,
  invalid inputs, zero division, input immutability, and slider interaction.
- Scope re-baselined because the original MM-063 requirement was not present
  in repository docs or the accessible GitHub issue backlog. No new dependencies.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (489 passed, 13 warnings, 0 failures). PR #73 was merged to main as
  8ac0cb9fba5777d9c07461d7db15d4bf3b6a0017 on 2026-12-03.

### MM-064 — Bank Marketing Probability Calibration Diagnostics (re-baselined scope)

- Added immutable Brier-score and fixed-width reliability-bin diagnostics
  calculated from the baseline model's holdout labels and probabilities.
- Empty probability bins are omitted rather than represented as zero rates;
  the final interval includes probability 1.0. Bin counts, mean predicted
  probability, and observed subscription rate are exposed.
- Added a Banking dashboard reliability table and plot with a perfect
  calibration reference, plus explicit holdout/sample-size caveats.
- Added tests for Brier score, bin boundaries, empty bins, invalid inputs,
  determinism, and Streamlit rendering.
- Scope re-baselined because the original MM-064 requirement was not present
  in repository docs or the accessible GitHub issue backlog. No new dependencies.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (503 passed, 13 warnings, 0 failures). PR #74 was merged to main as
  a9548796c40c8c95f79f7086e77f7b3287e41179 on 2026-12-03.


### MM-065 — Bank Marketing Previous-Contact Outcome Analysis (re-baselined scope)

- Added aggregate_by_previous_contact_outcome for current-campaign contact and
  conversion metrics grouped by prior campaign history.
- The never-contacted group requires previous=0, pdays=-1, and unknown prior
  outcome. Prior success, failure, other, and unknown outcomes remain separate;
  contradictory history combinations are visible as inconsistent_history.
- Added numeric, finite, integral, and sentinel validation for history fields.
  The analytics function is deterministic and read-only, with stable typed
  empty output.
- Extended the Banking dashboard with a history summary table and conversion
  chart. Added unit and Streamlit AppTest coverage.
- Scope re-baselined because the original MM-065 requirement was not present
  in repository docs or the accessible GitHub issue backlog. No new dependencies.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (508 passed, 13 warnings, 0 failures). PR #75 was merged to main as
  ee29f12c322dc63aa128734c28d83361a38d3dd4 on 2026-12-03.


### MM-066 — Bank Marketing Campaign Timing Patterns (re-baselined scope)

- Added separate deterministic aggregations for calendar month and day of month,
  including contact count, subscriptions, conversion rate, and average call
  duration.
- Calendar months use Jan–Dec ordering; day-of-month values use numeric
  ordering. Only observed periods are included; missing periods are not
  synthesized and no seasonal or causal inference is claimed.
- Added month and day tables/charts to the Banking dashboard and tests for
  calendar ordering, invalid month/day values, and empty data.
- Scope re-baselined because the original MM-066 requirement was not present
  in repository docs or the accessible GitHub issue backlog. No new dependencies.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (514 passed, 13 warnings, 0 failures). PR #76 was merged to main as
  99253e62c0b662beecc01ace49ccab60192a00d1 on 2026-12-03.


### MM-067 — Bank Marketing Age and Balance Segment Analysis (re-baselined scope)

- Added reusable age-band and account-balance-band aggregation APIs with
  configurable, strictly increasing boundaries and explicit labels.
- Default age bands are 18–24, 25–34, 35–44, 45–54, 55–64, and 65+.
  Default balance bands distinguish negative, zero, 1–999, 1,000–4,999,
  and 5,000+ balances.
- Left-closed intervals make boundary handling explicit; out-of-range,
  non-finite, missing, and invalid-boundary inputs raise DataContractError.
- Added age/balance segment tables and conversion charts to the Banking
  dashboard, plus tests for custom bins, boundary behavior, and immutability.
- Scope re-baselined because the original MM-067 requirement was not present
  in repository docs or the accessible GitHub issue backlog. No new dependencies.
- GitHub Actions Python 3.12 passed: compileall, Ruff, and full pytest suite
  (522 passed, 13 warnings, 0 failures). PR #77 was merged to main as
  7fe2da6b71c3b5f1440a456d43107311797f822d on 2026-12-03.


### MM-068 — Banking Dashboard Data Export

- Added in-memory CSV downloads for the selected registered Bank Marketing
  dataset's visible segment, contact-frequency, previous-contact, timing,
  age/balance segment, calibration, and feature-effect summary tables.
- Export filenames include the selected dataset ID and export type. Downloads
  are offered only when the corresponding derived table is available; no raw
  customer records or identifiers are exported.
- No files are written to disk and registry/dataset contents remain unchanged.
- Added Streamlit AppTest coverage for dataset-scoped derived exports.
- Scope follows the approved MM-068 issue; no new dependencies.


### MM-069 — Bank Marketing Registered-Dataset Comparison

- Added an immutable comparison result for every registered Banking dataset,
  with contact counts, subscriptions, and conversion rates.
- Each dataset is loaded and validated independently; incompatible or unreadable
  records remain visible with a per-dataset unavailable reason.
- Optional observation bounds are derived only from a valid date column.
  Month/day fields are not converted into fabricated dates.
- Added a comparison table and multi-dataset conversion chart to the Banking
  dashboard, plus unit and Streamlit AppTest coverage.
- The comparison is read-only and uses only registered Banking datasets.


### MM-070 — Hospitality Booking Dataset Preparation

- Added prepare_hospitality_bookings for the Hotel Booking Demand column
  contract, with normalized headers and stable output column order.
- Validated binary flags, integral non-negative booking/count fields, finite ADR,
  supported arrival months, and real calendar dates.
- Preserved missing guest counts as nullable integers and missing categories as
  the explicit unknown value; invalid records raise DataContractError instead
  of being silently dropped or imputed.
- Empty inputs return typed empty output. Extra columns are ignored and caller
  data is never mutated.
- Added unit coverage for schema, dates, numeric boundaries, empty data,
  missing values, determinism, and immutability.


### MM-071 — Hospitality Booking and Revenue Metrics

- Added immutable headline booking metrics for reservation rows, cancellations,
  cancellation rate, confirmed reservations, guest totals, booked/realized
  room nights, and an ADR-based realized room-revenue proxy.
- Canceled bookings remain in booking counts and booked nights but are excluded
  from realized room nights and revenue proxy.
- Added deterministic monthly and hotel-type aggregations with stable typed
  empty outputs; no occupancy rate or currency assumptions are introduced.
- Added unit tests for metric definitions, cancellation treatment, calendar
  ordering, hotel grouping, empty data, and invalid inputs.


### MM-072 — Hospitality Cancellation Behavior Analytics

- Added observed cancellation breakdowns by configurable lead-time bands,
  deposit type, customer type, and market segment.
- Reports reservation rows, cancellations, and row-denominator cancellation
  rates; preserves unknown categories and does not infer causal explanations.
- Added boundary, missing-category, empty-data, determinism, and immutability tests.

### MM-073 — Hospitality Booking Channel Performance

- Added separate deterministic booking-channel and market-segment aggregations
  for reservations, confirmed bookings, cancellations, realized room nights,
  confirmed-booking ADR, and an ADR-based revenue proxy.
- Unknown channel values remain visible; canceled stays do not contribute to
  realized nights or revenue proxy.
- Added focused unit coverage and stable empty results.

### MM-074 — Hospitality Monthly and Seasonal Demand Patterns

- Added hotel/year/month demand aggregation with reservation, cancellation,
  confirmed-booking, and realized-room-night counts.
- Preserves calendar month ordering and year/month keys; only observed periods
  are returned, with no synthetic months or causal seasonal claims.
- Added year-boundary, cancellation, empty-data, and ordering tests.

### MM-075 — Hospitality Booking Lead-Time Analysis

- Added immutable lead-time summary metrics and configurable, strictly
  increasing non-overlapping lead-time bands.
- Reports reservation counts, cancellation rates, average stay nights, and
  realized room nights; zero-night stays remain valid and explicit.
- Added tests for boundaries, invalid edges, canceled rows, empty data, and
  deterministic output.

### MM-076 — Hospitality Guest and Customer-Type Analytics

- Added guest composition and reservation aggregations by customer type and
  repeated-guest flag, including adults, children, babies, total guests, and
  realized room nights.
- Missing guest counts remain missing when no values are observed; no guest
  identities are created or reconstructed.
- Added aggregation, missing-value, empty-data, and immutability coverage.

### MM-077 — Hospitality Room-Type Demand Analysis

- Added reserved-room-type and assigned-room-type demand tables with booking,
  cancellation, confirmed-reservation, realized-night, ADR, and revenue-proxy
  metrics.
- Reports room-type changes as a count only and does not interpret them as
  service failures or infer room inventory/occupancy.
- Added tests for missing/changed room types, canceled rows, empty data, and
  deterministic aggregation.


### MM-078 — Hospitality Registered-Data Analytics Dashboard

- Replaced the Hospitality navigation placeholder with registered dataset
  discovery and selection using the read-only ingestion API and preparation
  contract.
- Added booking/cancellation KPIs, realized room-night and ADR-proxy disclosure,
  monthly demand, booking channel/market-segment performance, lead-time insights,
  cancellation behavior, guest composition, and room-type demand.
- Invalid, empty, and unavailable datasets show explicit states; no sample data
  or fabricated metrics are displayed.
- Added Streamlit AppTest coverage for empty registry, registered data, and
  invalid prepared data. Retail and Banking routes remain unchanged.


### MM-079 — Hospitality Monthly Demand Baseline Forecast

- Added a pure chronological baseline forecast for monthly confirmed room-night
  demand, choosing seasonal-naive only when the training partition has at least
  13 months and otherwise using the last-observation benchmark.
- Added chronological holdout MAE/RMSE, immutable forecast values and periods,
  and explicit forecast horizon metadata.
- Irregular or insufficient monthly history is rejected; no missing periods are
  synthesized and holdout predictions are generated from training history only.
- Added dashboard disclosure and unit/AppTest coverage for both available and
  unavailable baseline states.


### MM-080 — Cross-Industry Dataset Catalog

- Added a read-only catalog API covering all registered industries, with dataset
  identity, creation metadata, schema availability, Parquet row count/storage
  size, validation state, and per-dataset diagnostic details.
- Reused the existing registry, dataset inspection, and validation-report APIs.
  Storage/validation failures are isolated per record so one broken dataset does
  not hide other entries.
- Added a Dataset Catalog navigation page with industry and validation-state
  filters, plus explicit empty/error states and no sample records.
- Added API and Streamlit AppTest coverage for valid, missing, and filtered
  cross-industry datasets.
---

## MM-081 - Project State Audit & Documentation Re-baseline

### Objective
Audit the existing repository, verify its development baseline, and align project documentation with the implementation completed through MM-080.

### Repository audit
- Active working directory: `C:\MarketMind-MM081`
- Branch: `main`
- Baseline commit: `1e43da6`
- Repository was clean before this documentation update.
- Source package contains 41 Python modules.
- Application contains 13 files across the Streamlit entry point, UI components, and industry views.
- Supported industry areas include Retail, Banking & Marketing, and Hospitality.

### Environment and verification
- Python: 3.13.7
- Dependencies installed using `pip install -e ".[dev]"`.
- `python -m compileall -q src app tests` - passed.
- `python -m ruff check .` - passed.
- `python -m pytest -q` - 556 passed, 9 skipped, 0 failed.

### Verification limitations
- Nine tests were skipped because Windows could not create the required symbolic links (`WinError 1314`).
- Thirteen deprecation warnings were observed in Retail weekday-related tests, originating from `.dt.dayofweek` in `src/marketmind/retail_weekdays.py`.
- This verification represents the local Python 3.13.7 environment; it does not independently confirm a fresh Python 3.12 CI run.

### Documentation findings
- The README describes the implemented multi-industry analytics platform and its current setup instructions.
- The previous current-milestone heading incorrectly referred to Milestone 2.
- The current-milestone heading has been updated to MM-081.
- Future capabilities must not be described as implemented until they have been developed and verified.

### Scope boundary
MM-081 is a repository audit and documentation re-baseline. It does not introduce new analytics, models, APIs, integrations, or dashboard functionality.

### Completion criteria
- [x] Repository structure audited.
- [x] Python configuration and dependencies reviewed.
- [x] Local compile check passed.
- [x] Ruff checks passed.
- [x] Pytest baseline recorded.
- [x] Outdated current-milestone heading corrected.
- [x] MM-081 documentation change reviewed and committed.

---

## MM-082 - Retail Reliability & Pandas Compatibility

### Objective
Remove a deprecated pandas datetime accessor from Retail weekday aggregation while preserving the existing public output schema and Monday-to-Sunday ordering.

### Implementation
- Replaced the deprecated `.dt.dayofweek` accessor with the supported `.dt.day_of_week` accessor in `marketmind.retail_weekdays.aggregate_weekday_sales`.
- Kept aggregation semantics, output columns, dtypes, ordering, and input immutability unchanged.
- Reused the existing weekday unit tests and Retail dashboard AppTest coverage as regression checks; no behavior change or new dependency is intended.

### Platform verification notes
- The local Windows baseline recorded in MM-081 skipped nine symlink-dependent cases because the environment lacked symlink-creation privilege (`WinError 1314`).
- The repository's GitHub Actions workflow runs on `ubuntu-latest`, where these symlink tests are expected to execute; the actual CI result for this milestone must be checked before completion is claimed.
- The Windows skips are environment constraints, not evidence that the symlink protections failed. The tests retain narrow skips for unsupported/permission-restricted environments.

### Scope boundary
MM-082 is a focused compatibility and reliability maintenance change. It does not change Retail metrics, dashboard behavior, storage policy, or supported Python versions.

### Completion criteria
- [x] Deprecated weekday accessor replaced.
- [x] Existing regression coverage identified.
- [x] GitHub Actions compile, Ruff, and pytest checks pass.
- [x] Pull request reviewed and merged.


---

## MM-083 - Cross-Platform Filesystem Verification

### Objective
Run the existing filesystem, registry, and Parquet storage regression suite across supported desktop and Linux operating systems.

### Implementation
- Expanded the GitHub Actions test workflow to run on Ubuntu, Windows, and macOS using Python 3.12.
- Kept the existing narrow symlink skips for operating systems or runner environments that cannot create symbolic links.
- Reused the existing path traversal, trusted-root, symlink containment, Parquet round-trip, and atomic-write tests; no production storage behavior or dependency changed.

### Verification notes
- The workflow matrix must complete successfully on all three operating systems before this milestone is considered complete.
- A symlink-specific test skipped because the runner lacks symlink privilege is reported as a skip, not as a passing symlink execution.
- The existing Windows local baseline includes nine symlink-related skips caused by WinError 1314.

### Scope boundary
MM-083 adds CI platform coverage only. It does not alter the storage API, path policy, registry format, or dataset-writing semantics.

### Completion criteria
- [x] Existing cross-platform storage regression coverage audited.
- [x] CI matrix configured for Ubuntu, Windows, and macOS.
- [x] All platform workflow jobs completed successfully on Ubuntu, Windows, and macOS.
- [x] Pull request reviewed and merged as `1df8624`.


---

## MM-084 — Retail Weekly & Calendar-Month Comparisons

### Objective
Extend Retail time-series summaries with Monday-start weekly aggregation and descriptive month-of-year comparisons across the observed dataset history.

### Implementation
- Added `aggregate_weekly_sales` with explicit Monday week starts, gross revenue, units sold, distinct invoice counts, and average order value.
- Added `aggregate_month_of_year_sales` to compare observed January-to-December totals across all supplied years.
- Only observed periods are returned; missing weeks or months are not synthesized.
- Reused the shared Retail transaction validator. The functions return stable typed empty results and do not mutate caller data.

### Interpretation boundary
- Month-of-year totals are descriptive and are not adjusted for partial years, inflation, promotions, or changing business exposure.
- No causal seasonal effect or forecast is claimed.

### Completion criteria
- [x] Existing Retail time aggregation APIs and validation contract audited.
- [x] Weekly and month-of-year aggregation APIs implemented.
- [x] Focused tests added for calendar boundaries, cross-year grouping, empty data, invalid input, and immutability.
- [x] GitHub Actions checks pass on all supported operating systems.
- [x] Pull request reviewed and merged as `af91ff6`.


---

## MM-085 — Advanced Dataset Quality Profiling

### Objective
Extend the existing read-only dataset quality profile with diagnostics for blank strings, non-finite numeric values, constant columns, and deep memory usage.

### Implementation
- Extended immutable column profiles with blank-string counts, positive/negative infinity counts, per-column deep memory usage, and a constant-column indicator.
- Extended dataset profiles with total deep memory usage (including the index) and a constant-column count.
- Numeric descriptive statistics now exclude positive and negative infinity; non-finite values are counted separately rather than distorting means and ranges.
- Expanded the registered-dataset quality dashboard to show the new dataset- and column-level diagnostics.
- Preserved existing schema validation, configurable quality rules, read-only behavior, and profile fields.

### Interpretation boundary
- Memory usage is pandas deep in-memory usage, not Parquet file size or peak process memory.
- A constant column has exactly one distinct non-null value and at least one row; all-null and empty columns are not classified as constant.
- Blank strings are whitespace-only string values; nulls remain counted separately.
- Infinite values are excluded from numeric descriptive statistics and counted explicitly. No automatic data cleaning or repair is performed.

### Completion criteria
- [x] Existing quality profiling, quality rules, schema drift, and dashboard audited to avoid duplicating existing capabilities.
- [x] Advanced column and dataset diagnostics implemented.
- [x] Dashboard displays new diagnostics without changing stored data.
- [x] Focused regression tests added for blank strings, constant columns, memory usage, and infinite values.
- [ ] Ruff, full pytest suite, and GitHub Actions matrix pass.
- [ ] Pull request reviewed and merged.
