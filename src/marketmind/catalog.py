"""Read-only cross-industry dataset catalog and validation overview."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pyarrow.parquet as pq

from marketmind.config import Settings
from marketmind.registry import DatasetRecord, load_registry, resolve_storage_path
from marketmind.validation_report import build_dataset_validation_report


@dataclass(frozen=True, slots=True)
class DatasetCatalogEntry:
    """Immutable catalog row with safely inspected metadata and validation state."""

    dataset_id: str
    name: str
    industry: str
    created_at: datetime
    schema_available: bool
    storage_size_bytes: int | None
    row_count: int | None
    validation_state: str
    validation_detail: str | None


def _catalog_entry(settings: Settings, record: DatasetRecord) -> DatasetCatalogEntry:
    metadata = record.metadata
    schema_available = metadata.schema is not None
    storage_size: int | None = None
    row_count: int | None = None
    details: list[str] = []

    try:
        path = resolve_storage_path(settings, record)
        if path.is_file():
            storage_size = int(path.stat().st_size)
            row_count = int(pq.read_metadata(path).num_rows)
        else:
            details.append("Registered dataset file is missing")
    except Exception as exc:
        details.append(f"Storage inspection unavailable: {exc}")

    try:
        report = build_dataset_validation_report(settings, metadata.dataset_id)
    except Exception as exc:
        validation_state = "Unavailable"
        details.append(f"Validation unavailable: {exc}")
    else:
        validation_state = "Valid" if report.is_valid else "Failed"
        if report.schema_drift.is_drifted:
            drift = report.schema_drift
            drift_parts = []
            if drift.missing_columns:
                drift_parts.append("missing columns: " + ", ".join(drift.missing_columns))
            if drift.unexpected_columns:
                drift_parts.append(
                    "unexpected columns: " + ", ".join(drift.unexpected_columns)
                )
            if drift.type_mismatches:
                drift_parts.append(
                    "type mismatches: "
                    + ", ".join(item.column for item in drift.type_mismatches)
                )
            details.append("Schema drift: " + "; ".join(drift_parts))
        if report.quality_validation.violations:
            details.append(
                f"{len(report.quality_validation.violations)} quality rule violation(s)"
            )

    return DatasetCatalogEntry(
        dataset_id=metadata.dataset_id,
        name=metadata.name,
        industry=metadata.industry,
        created_at=metadata.created_at,
        schema_available=schema_available,
        storage_size_bytes=storage_size,
        row_count=row_count,
        validation_state=validation_state,
        validation_detail="; ".join(details) or None,
    )


def build_dataset_catalog(settings: Settings) -> tuple[DatasetCatalogEntry, ...]:
    """Build a cross-industry catalog while isolating per-dataset failures.

    Registry and data files are only read. Storage metadata is inspected from
    Parquet footers and filesystem stats; full dataset rows are loaded only by
    the existing validation-report API. A broken dataset remains visible and
    does not prevent other registered records from appearing.
    """
    records = load_registry(settings)
    entries = [_catalog_entry(settings, record) for record in records]
    return tuple(
        sorted(
            entries,
            key=lambda item: (
                item.industry.casefold(),
                item.name.casefold(),
                item.dataset_id,
            ),
        )
    )
