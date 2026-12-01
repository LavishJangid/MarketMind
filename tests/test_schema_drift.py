from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from pathlib import PurePosixPath

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import marketmind.schema_drift as drift_api
from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.errors import DataContractError
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord, register_dataset


def _record(
    dataset_id: str = "dataset-039",
    path: str = "datasets/sample.parquet",
    *,
    schema: dict[str, str] | None = None,
) -> DatasetRecord:
    return DatasetRecord(
        DatasetMetadata(
            dataset_id=dataset_id,
            name="Sample",
            industry="retail",
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
            schema=schema,
        ),
        PurePosixPath(path),
    )


def _ingest(settings: Settings) -> tuple[DatasetRecord, pd.DataFrame]:
    record = _record()
    dataframe = pd.DataFrame(
        {"order_id": pd.Series([1, 2], dtype="int64"), "label": ["one", "two"]}
    )
    ingest_dataset(settings, record, dataframe)
    return record, dataframe


def test_detect_schema_drift_reports_no_drift_for_unchanged_parquet(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)

    result = drift_api.detect_schema_drift(settings, record.metadata.dataset_id)

    assert result.dataset_id == "dataset-039"
    assert result.missing_columns == ()
    assert result.unexpected_columns == ()
    assert result.type_mismatches == ()
    assert result.is_drifted is False


def test_detect_schema_drift_reports_missing_and_unexpected_columns(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)
    path = settings.data_dir / record.storage_path
    pq.write_table(pa.table({"order_id": [1, 2], "extra": ["a", "b"]}), path)

    result = drift_api.detect_schema_drift(settings, record.metadata.dataset_id)

    assert result.missing_columns == ("label",)
    assert result.unexpected_columns == ("extra",)
    assert result.is_drifted is True


def test_detect_schema_drift_reports_type_mismatch(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)
    path = settings.data_dir / record.storage_path
    pq.write_table(
        pa.table({"order_id": pa.array([1, 2], type=pa.string()), "label": ["a", "b"]}),
        path,
    )

    result = drift_api.detect_schema_drift(settings, record.metadata.dataset_id)

    assert len(result.type_mismatches) == 1
    mismatch = result.type_mismatches[0]
    assert mismatch.column == "order_id"
    assert mismatch.expected_dtype == "int64"
    assert mismatch.actual_type == "string"


def test_detect_schema_drift_accepts_pandas_string_dtype(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record(schema={"label": "string"})
    dataframe = pd.DataFrame({"label": pd.Series(["a", "b"], dtype="string")})
    ingest_dataset(settings, record, dataframe)

    result = drift_api.detect_schema_drift(settings, record.metadata.dataset_id)

    assert result.is_drifted is False


def test_detect_schema_drift_requires_stored_schema(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "legacy")
    record = _record("legacy-no-schema", schema=None)
    register_dataset(settings, record)
    legacy_path = settings.data_dir / record.storage_path
    legacy_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table({"value": [1]}), legacy_path)

    with pytest.raises(DataContractError, match="no stored schema"):
        drift_api.detect_schema_drift(settings, record.metadata.dataset_id)
