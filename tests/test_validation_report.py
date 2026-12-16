from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.errors import DataContractError
from marketmind.ingestion import ingest_dataset
from marketmind.quality import DatasetQualityProfile
from marketmind.quality_rules import ColumnQualityRule, QualityValidationResult
from marketmind.registry import DatasetRecord
from marketmind.schema_drift import SchemaDriftResult
from marketmind.validation_report import (
    DatasetValidationReport,
    build_dataset_validation_report,
)


def _ingest(settings: Settings) -> tuple[DatasetRecord, pd.DataFrame]:
    record = DatasetRecord(
        DatasetMetadata(
            dataset_id="dataset-040",
            name="Validation sample",
            industry="retail",
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        PurePosixPath("datasets/sample.parquet"),
    )
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2, 3], dtype="int64"),
            "amount": pd.Series([10.0, None, 30.0], dtype="float64"),
            "segment": ["retail", "online", "retail"],
        }
    )
    ingest_dataset(settings, record, dataframe)
    return record, dataframe


def test_report_combines_schema_profile_and_quality_rule_results(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, dataframe = _ingest(settings)

    report = build_dataset_validation_report(
        settings,
        record.metadata.dataset_id,
        {
            "amount": ColumnQualityRule(max_null_fraction=0.2, minimum=0, maximum=25),
            "order_id": ColumnQualityRule(unique=True),
        },
    )

    assert isinstance(report, DatasetValidationReport)
    assert report.dataset_id == "dataset-040"
    assert report.schema_drift == SchemaDriftResult("dataset-040", (), (), ())
    assert report.schema_drift.is_drifted is False
    assert (
        report.quality_profile.row_count,
        report.quality_profile.column_count,
        report.quality_profile.duplicate_row_count,
    ) == (3, 3, 0)
    assert report.quality_profile.memory_usage_bytes > 0
    assert report.quality_profile.columns[1].null_count == 1
    assert report.quality_validation.is_valid is False
    assert report.quality_validation.violations[0].rule == "max_null_fraction"
    assert report.quality_validation.violations[1].rule == "maximum"
    assert report.is_valid is False
    stored = pd.read_parquet(settings.data_dir / record.storage_path)
    pd.testing.assert_frame_equal(stored, dataframe)


def test_report_is_valid_when_schema_and_configured_rules_pass(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)

    report = build_dataset_validation_report(
        settings,
        record.metadata.dataset_id,
        {
            "order_id": ColumnQualityRule(unique=True, minimum=1, maximum=3),
            "amount": ColumnQualityRule(max_null_fraction=1 / 3, minimum=10, maximum=30),
        },
    )

    assert report.schema_drift.is_drifted is False
    assert report.quality_validation.is_valid is True
    assert report.is_valid is True


def test_report_marks_schema_drift_as_invalid_even_when_quality_rules_pass(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)
    parquet_path = settings.data_dir / record.storage_path
    pq.write_table(
        pa.table(
            {
                "order_id": pa.array([1, 2, 3], type=pa.int64()),
                "unexpected": ["a", "b", "c"],
            }
        ),
        parquet_path,
    )

    report = build_dataset_validation_report(
        settings,
        record.metadata.dataset_id,
        {"order_id": ColumnQualityRule(unique=True)},
    )

    assert report.schema_drift.missing_columns == ("amount", "segment")
    assert report.schema_drift.unexpected_columns == ("unexpected",)
    assert report.quality_validation.is_valid is True
    assert report.is_valid is False


def test_report_without_rules_still_profiles_and_passes_quality_validation(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)

    report = build_dataset_validation_report(settings, record.metadata.dataset_id)

    assert report.quality_profile.row_count == 3
    assert report.quality_validation == QualityValidationResult(())
    assert report.is_valid is True


@pytest.mark.parametrize("dataset_id", ["", "   ", None, 42])
def test_report_rejects_invalid_dataset_ids(tmp_path: Path, dataset_id: object) -> None:
    with pytest.raises(DataContractError, match="dataset_id"):
        build_dataset_validation_report(
            Settings(data_dir=tmp_path / "data"), dataset_id  # type: ignore[arg-type]
        )


def test_report_rejects_invalid_settings_and_rules(tmp_path: Path) -> None:
    with pytest.raises(DataContractError, match="settings"):
        build_dataset_validation_report(
            object(), "dataset-040"  # type: ignore[arg-type]
        )
    with pytest.raises(DataContractError, match="rules"):
        build_dataset_validation_report(
            Settings(data_dir=tmp_path / "data"),
            "dataset-040",
            [],  # type: ignore[arg-type]
        )


def test_report_rejects_unknown_dataset(tmp_path: Path) -> None:
    with pytest.raises(DataContractError, match="not registered"):
        build_dataset_validation_report(
            Settings(data_dir=tmp_path / "data"), "unknown"
        )


def test_report_and_nested_diagnostics_are_immutable(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record, _ = _ingest(settings)

    report = build_dataset_validation_report(settings, record.metadata.dataset_id)

    with pytest.raises(FrozenInstanceError):
        report.dataset_id = "changed"  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        report.quality_profile.row_count = 100  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        report.schema_drift.dataset_id = "changed"  # type: ignore[misc]
