"""Compare a registered dataset's stored schema with its Parquet schema."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.registry import load_registry, resolve_storage_path


@dataclass(frozen=True, slots=True)
class ColumnSchemaMismatch:
    """Stored pandas dtype and actual Parquet type for one changed column."""

    column: str
    expected_dtype: str
    actual_type: str


@dataclass(frozen=True, slots=True)
class SchemaDriftResult:
    """Immutable comparison between registry schema metadata and Parquet schema."""

    dataset_id: str
    missing_columns: tuple[str, ...]
    unexpected_columns: tuple[str, ...]
    type_mismatches: tuple[ColumnSchemaMismatch, ...]

    @property
    def is_drifted(self) -> bool:
        """Whether any column is missing, unexpected, or has a changed type."""
        return bool(
            self.missing_columns or self.unexpected_columns or self.type_mismatches
        )


def _arrow_type_matches_dtype(arrow_type: pa.DataType, expected_dtype: str) -> bool:
    """Compare Arrow storage types with the pandas dtype strings saved at ingestion."""
    try:
        actual_dtype = str(np.dtype(arrow_type.to_pandas_dtype()))
    except (NotImplementedError, TypeError, ValueError):
        return False

    if actual_dtype == expected_dtype:
        return True

    # Pandas object and StringDtype columns both use Arrow string storage.
    return (
        expected_dtype in {"object", "str", "string"}
        and (pa.types.is_string(arrow_type) or pa.types.is_large_string(arrow_type))
    ) or (
        expected_dtype == "object" and (
            pa.types.is_string(arrow_type) or pa.types.is_large_string(arrow_type)
        )
    )


def detect_schema_drift(settings: Settings, dataset_id: str) -> SchemaDriftResult:
    """Compare stored ingestion schema metadata with the registered Parquet schema.

    The Parquet footer is inspected without loading dataset rows. A dataset
    without stored schema metadata cannot be compared and raises DataContractError.
    The registry and dataset file are never modified.
    """
    if not isinstance(settings, Settings):
        raise DataContractError("settings must be a Settings instance")
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise DataContractError("dataset_id must be a non-empty string")

    record = next(
        (
            item
            for item in load_registry(settings)
            if item.metadata.dataset_id == dataset_id
        ),
        None,
    )
    if record is None:
        raise DataContractError(f"dataset_id {dataset_id!r} is not registered")
    stored_schema = record.metadata.schema
    if stored_schema is None:
        raise DataContractError(
            f"dataset_id {dataset_id!r} has no stored schema to compare"
        )

    dataset_path = resolve_storage_path(settings, record)
    actual_schema = pq.read_schema(dataset_path)
    actual_fields = {field.name: field for field in actual_schema}

    missing_columns = tuple(
        column for column in stored_schema if column not in actual_fields
    )
    unexpected_columns = tuple(
        field.name for field in actual_schema if field.name not in stored_schema
    )
    type_mismatches = tuple(
        ColumnSchemaMismatch(
            column=column,
            expected_dtype=expected_dtype,
            actual_type=str(actual_fields[column].type),
        )
        for column, expected_dtype in stored_schema.items()
        if column in actual_fields
        and not _arrow_type_matches_dtype(actual_fields[column].type, expected_dtype)
    )

    return SchemaDriftResult(
        dataset_id=dataset_id,
        missing_columns=missing_columns,
        unexpected_columns=unexpected_columns,
        type_mismatches=type_mismatches,
    )
