from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd

from marketmind.banking import prepare_bank_marketing
from marketmind.banking_comparison import compare_registered_bank_datasets
from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord


def _record(dataset_id: str, industry: str = "banking") -> DatasetRecord:
    return DatasetRecord(
        DatasetMetadata(
            dataset_id=dataset_id,
            name=dataset_id.replace("-", " ").title(),
            industry=industry,
            created_at=datetime(2026, 12, 3, tzinfo=UTC),
        ),
        PurePosixPath(f"datasets/{dataset_id}.parquet"),
    )


def _raw_bank_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "age": [58, 44, 35, 29],
            "job": ["management", "technician", "management", "blue-collar"],
            "marital": ["married", "single", "married", "single"],
            "education": ["tertiary", "secondary", "tertiary", "primary"],
            "default": ["no"] * 4,
            "balance": [100, -20, 500, 0],
            "housing": ["yes", "no", "yes", "no"],
            "loan": ["no", "yes", "no", "no"],
            "contact": ["cellular", "telephone", "cellular", "unknown"],
            "day": [5, 10, 15, 20],
            "month": ["may", "jun", "may", "jul"],
            "duration": [100, 200, 300, 50],
            "campaign": [1, 2, 2, 1],
            "pdays": [-1, 12, -1, 30],
            "previous": [0, 1, 0, 2],
            "poutcome": ["unknown", "failure", "unknown", "success"],
            "y": ["yes", "no", "yes", "no"],
        }
    )


def test_comparison_includes_valid_banking_and_isolates_invalid_records(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_raw_bank_data())
    prepared["date"] = ["2026-02-02", "not-a-date", "2026-01-01", "2026-03-01"]
    ingest_dataset(settings, _record("bank-valid"), prepared)
    ingest_dataset(settings, _record("bank-invalid"), pd.DataFrame({"wrong": [1]}))
    ingest_dataset(
        settings,
        _record("retail-excluded", industry="retail"),
        pd.DataFrame({"wrong": [1]}),
    )

    results = compare_registered_bank_datasets(settings)

    assert [item.dataset_id for item in results] == ["bank-invalid", "bank-valid"]
    invalid, valid = results
    assert invalid.contact_count is None
    assert invalid.unavailable_reason
    assert valid.contact_count == 4
    assert valid.subscriptions == 2
    assert valid.conversion_rate == 0.5
    assert valid.observation_start == "2026-01-01"
    assert valid.observation_end == "2026-03-01"
    assert valid.unavailable_reason is None


def test_comparison_does_not_invent_observation_dates(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-no-date"),
        prepare_bank_marketing(_raw_bank_data()),
    )

    result = compare_registered_bank_datasets(settings)[0]

    assert result.observation_start is None
    assert result.observation_end is None


def test_comparison_returns_empty_tuple_without_banking_records(tmp_path: Path) -> None:
    assert compare_registered_bank_datasets(Settings(data_dir=tmp_path)) == ()
