from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from marketmind.catalog import build_dataset_catalog
from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord, register_dataset

APP_PATH = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


def _record(
    dataset_id: str,
    industry: str,
    *,
    schema: dict[str, str] | None = None,
) -> DatasetRecord:
    return DatasetRecord(
        DatasetMetadata(
            dataset_id=dataset_id,
            name=dataset_id.replace("-", " ").title(),
            industry=industry,
            created_at=datetime(2026, 12, 3, tzinfo=UTC),
            schema=schema,
        ),
        PurePosixPath(f"datasets/{dataset_id}.parquet"),
    )


def _open_catalog() -> AppTest:
    app = AppTest.from_file(APP_PATH).run()
    app.sidebar.radio(key="marketmind_navigation_page").set_value("Dataset Catalog").run()
    return app


def test_catalog_reports_valid_and_unavailable_datasets_independently(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("retail-valid", "retail"),
        pd.DataFrame({"amount": [10.0, 20.0, 30.0]}),
    )
    register_dataset(settings, _record("banking-missing", "banking"))

    entries = build_dataset_catalog(settings)

    assert [item.dataset_id for item in entries] == [
        "banking-missing",
        "retail-valid",
    ]
    missing, valid = entries
    assert missing.validation_state == "Unavailable"
    assert missing.schema_available is False
    assert missing.row_count is None
    assert missing.validation_detail
    assert valid.validation_state == "Valid"
    assert valid.schema_available is True
    assert valid.row_count == 3
    assert valid.storage_size_bytes is not None and valid.storage_size_bytes > 0


def test_catalog_page_shows_empty_state_without_registered_datasets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path / "empty"))
    app = _open_catalog()

    assert not app.exception
    assert any("No Datasets Registered" in item.value for item in app.markdown)
    assert not app.dataframe


def test_catalog_page_filters_by_industry_and_validation_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("retail-valid", "retail"),
        pd.DataFrame({"amount": [10.0, 20.0]}),
    )
    register_dataset(settings, _record("banking-missing", "banking"))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_catalog()

    assert not app.exception
    assert {metric.label: metric.value for metric in app.metric} == {
        "Registered Datasets": "2",
        "Valid Datasets": "1",
        "Validation Unavailable": "1",
    }
    assert len(app.dataframe[0].value) == 2

    app.selectbox(key="marketmind_catalog_industry").set_value("retail").run()
    assert app.dataframe[0].value["Dataset ID"].tolist() == ["retail-valid"]

    app.selectbox(key="marketmind_catalog_industry").set_value("All").run()
    app.selectbox(key="marketmind_catalog_validation").set_value("Unavailable").run()
    assert app.dataframe[0].value["Dataset ID"].tolist() == ["banking-missing"]
