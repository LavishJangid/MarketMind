"""Dataset ingestion orchestration using the existing storage and registry APIs."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.registry import (
    DatasetRecord,
    load_registry,
    register_dataset,
    resolve_storage_path,
    write_dataset_parquet,
)


def ingest_dataset(
    settings: Settings,
    record: DatasetRecord,
    dataframe: pd.DataFrame,
) -> DatasetRecord:
    """Write a DataFrame as Parquet, register its record, and return that record.

    If registration fails after the Parquet file was created, this operation
    attempts to remove that newly written file and re-raises the registration
    exception. Registry and dataset writes are not a multi-process transaction.
    """
    if not isinstance(record, DatasetRecord):
        raise DataContractError("record must be a DatasetRecord instance")
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")

    dataset_path: Path = write_dataset_parquet(
        settings,
        record,
        dataframe,
        overwrite=False,
    )
    try:
        return register_dataset(settings, record)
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
