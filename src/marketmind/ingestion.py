"""Dataset ingestion orchestration using the existing storage and registry APIs."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.registry import (
    DatasetRecord,
    load_registry,
    register_dataset,
    resolve_storage_path,
    write_dataset_parquet,
)
from marketmind.schema import infer_dataframe_schema, validate_dataframe_schema


@dataclass(frozen=True, slots=True)
class DatasetColumnInfo:
    """Name and readable Arrow type for one Parquet column."""

    name: str
    data_type: str


@dataclass(frozen=True, slots=True)
class DatasetInspection:
    """Immutable metadata read from a registered Parquet dataset."""

    dataset_id: str
    row_count: int
    column_count: int
    columns: tuple[DatasetColumnInfo, ...]
    file_size_bytes: int


def ingest_dataset(
    settings: Settings,
    record: DatasetRecord,
    dataframe: pd.DataFrame,
    *,
    expected_schema: Mapping[str, str] | None = None,
    nullable_columns: Iterable[str] = (),
) -> DatasetRecord:
    """Validate, write a DataFrame as Parquet, and register its record.

    When expected_schema is supplied, it is checked before any filesystem write.
    If omitted, an optional schema already attached to the record metadata is
    used for validation. Columns listed in nullable_columns may contain nulls;
    all other required schema columns must be non-null. The exact observed
    pandas dtypes are inferred and persisted in the registered metadata.

    If registration fails after the Parquet file was created, this operation
    attempts to remove that newly written file and re-raises the registration
    exception. Registry and dataset writes are not a multi-process transaction.
    """
    if not isinstance(record, DatasetRecord):
        raise DataContractError("record must be a DatasetRecord instance")
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")

    schema_to_validate = (
        expected_schema if expected_schema is not None else record.metadata.schema
    )
    if schema_to_validate is None:
        try:
            nullable_items = tuple(nullable_columns)
        except TypeError:
            raise DataContractError(
                "nullable_columns must be an iterable of column names"
            ) from None
        if nullable_items:
            raise DataContractError(
                "nullable_columns cannot be supplied without expected_schema"
            )
    else:
        validation = validate_dataframe_schema(
            dataframe,
            schema_to_validate,
            nullable_columns=nullable_columns,
        )
        if not validation.is_valid:
            issues: list[str] = []
            if validation.missing_columns:
                issues.append("missing columns: " + ", ".join(validation.missing_columns))
            if validation.type_mismatches:
                issues.append(
                    "dtype mismatches: "
                    + ", ".join(
                        f"{item.column} expected {item.expected_dtype}, "
                        f"got {item.actual_dtype}"
                        for item in validation.type_mismatches
                    )
                )
            if validation.duplicate_columns:
                issues.append(
                    "duplicate columns: " + ", ".join(validation.duplicate_columns)
                )
            if validation.null_violations:
                issues.append(
                    "null violations: " + ", ".join(validation.null_violations)
                )
            raise DataContractError(
                "DataFrame does not satisfy expected schema (" + "; ".join(issues) + ")"
            )

    inferred_schema = infer_dataframe_schema(dataframe)
    record_with_schema = DatasetRecord(
        replace(record.metadata, schema=inferred_schema),
        record.storage_path,
    )
    dataset_path: Path = write_dataset_parquet(
        settings,
        record_with_schema,
        dataframe,
        overwrite=False,
    )
    try:
        return register_dataset(settings, record_with_schema)
    except Exception as registration_error:
        try:
            dataset_path.unlink()
        except FileNotFoundError:
            pass
        except OSError as cleanup_error:
            registration_error.add_note(
                f"Newly written dataset cleanup also failed: {cleanup_error}"
            )
        raise


def load_dataset(settings: Settings, dataset_id: str) -> pd.DataFrame:
    """Load a registered dataset from its Parquet file without modifying it."""
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise DataContractError("dataset_id must be a non-empty string")

    record = next(
        (
            registered_record
            for registered_record in load_registry(settings)
            if registered_record.metadata.dataset_id == dataset_id
        ),
        None,
    )
    if record is None:
        raise DataContractError(f"dataset_id {dataset_id!r} is not registered")

    dataset_path = resolve_storage_path(settings, record)
    return pd.read_parquet(dataset_path, engine="pyarrow")


def inspect_dataset(settings: Settings, dataset_id: str) -> DatasetInspection:
    """Inspect registered Parquet metadata without loading dataset rows."""
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise DataContractError("dataset_id must be a non-empty string")

    record = next(
        (
            registered_record
            for registered_record in load_registry(settings)
            if registered_record.metadata.dataset_id == dataset_id
        ),
        None,
    )
    if record is None:
        raise DataContractError(f"dataset_id {dataset_id!r} is not registered")

    dataset_path = resolve_storage_path(settings, record)
    parquet_file = pq.ParquetFile(dataset_path)
    columns = tuple(
        DatasetColumnInfo(name=field.name, data_type=str(field.type))
        for field in parquet_file.schema_arrow
    )
    return DatasetInspection(
        dataset_id=dataset_id,
        row_count=parquet_file.metadata.num_rows,
        column_count=len(columns),
        columns=columns,
        file_size_bytes=dataset_path.stat().st_size,
    )


def preview_dataset(
    settings: Settings,
    dataset_id: str,
    *,
    limit: int = 100,
) -> pd.DataFrame:
    """Return at most the first requested rows from a registered Parquet dataset.

    Previewing uses bounded PyArrow record batches rather than loading the full
    dataset through pandas. The operation is read-only.
    """
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise DataContractError("dataset_id must be a non-empty string")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise DataContractError("limit must be an integer between 1 and 1000")

    record = next(
        (
            registered_record
            for registered_record in load_registry(settings)
            if registered_record.metadata.dataset_id == dataset_id
        ),
        None,
    )
    if record is None:
        raise DataContractError(f"dataset_id {dataset_id!r} is not registered")

    dataset_path = resolve_storage_path(settings, record)
    parquet_file = pq.ParquetFile(dataset_path)
    schema = parquet_file.schema_arrow

    batches = []
    rows_collected = 0
    for batch in parquet_file.iter_batches(batch_size=limit):
        remaining = limit - rows_collected
        if remaining <= 0:
            break
        selected_batch = batch.slice(0, remaining)
        batches.append(selected_batch)
        rows_collected += selected_batch.num_rows
        if rows_collected >= limit:
            break

    table = pa.Table.from_batches(batches, schema=schema)
    return table.to_pandas()
