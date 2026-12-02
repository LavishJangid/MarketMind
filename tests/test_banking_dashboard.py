from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from marketmind.banking import prepare_bank_marketing
from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord, register_dataset

APP_PATH = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


def _record(dataset_id: str, industry: str = "banking") -> DatasetRecord:
    return DatasetRecord(
        metadata=DatasetMetadata(
            dataset_id=dataset_id,
            name="Bank Marketing",
            industry=industry,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        storage_path=PurePosixPath(f"datasets/{dataset_id}.parquet"),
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


def _model_raw_bank_data(rows: int = 60) -> pd.DataFrame:
    jobs = ["admin.", "technician", "management", "blue-collar"]
    marital = ["married", "single", "divorced"]
    education = ["primary", "secondary", "tertiary"]
    contacts = ["cellular", "telephone", "unknown"]
    months = ["jan", "may", "sep", "nov"]
    outcomes = ["unknown", "failure", "success", "other"]
    return pd.DataFrame(
        {
            "age": [20 + index % 50 for index in range(rows)],
            "job": [jobs[index % len(jobs)] for index in range(rows)],
            "marital": [marital[index % len(marital)] for index in range(rows)],
            "education": [education[index % len(education)] for index in range(rows)],
            "default": ["no" if index % 5 else "yes" for index in range(rows)],
            "balance": [index * 10 - 100 for index in range(rows)],
            "housing": ["yes" if index % 3 else "no" for index in range(rows)],
            "loan": ["yes" if index % 4 else "no" for index in range(rows)],
            "contact": [contacts[index % len(contacts)] for index in range(rows)],
            "day": [index % 28 + 1 for index in range(rows)],
            "month": [months[index % len(months)] for index in range(rows)],
            "duration": [30 + index * 3 for index in range(rows)],
            "campaign": [index % 4 + 1 for index in range(rows)],
            "pdays": [-1 if index % 2 else index for index in range(rows)],
            "previous": [index % 3 for index in range(rows)],
            "poutcome": [outcomes[index % len(outcomes)] for index in range(rows)],
            "y": ["yes" if index % 2 == 0 else "no" for index in range(rows)],
        }
    )


def _open_banking_page() -> AppTest:
    app = AppTest.from_file(APP_PATH).run()
    app.sidebar.radio(key="marketmind_navigation_page").set_value(
        "Banking & Marketing"
    ).run()
    return app


def test_banking_dashboard_renders_registered_campaign_metrics_and_segments(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_raw_bank_data())
    ingest_dataset(settings, _record("bank-001"), prepared)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Banking & Marketing" in title.value for title in app.title)
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Contacts"] == "4"
    assert metrics["Subscriptions"] == "2"
    assert metrics["Conversion Rate"] == "50.0%"
    assert metrics["Avg Call Duration"] == "162.5 sec"
    assert metrics["Median Call Duration"] == "150.0 sec"
    assert metrics["Avg Campaign Contacts"] == "1.50"
    segment_table = app.dataframe[0].value
    assert segment_table["segment"].tolist() == [
        "management",
        "blue-collar",
        "technician",
    ]
    assert segment_table["contact_count"].tolist() == [2, 1, 1]
    assert segment_table["subscriptions"].tolist() == [2, 0, 0]
    assert segment_table["conversion_rate"].tolist() == [1.0, 0.0, 0.0]
    frequency_table = app.dataframe[1].value
    assert frequency_table["campaign_contacts"].tolist() == [1, 2]
    assert frequency_table["contact_count"].tolist() == [2, 2]
    assert frequency_table["subscriptions"].tolist() == [1, 1]
    assert frequency_table["conversion_rate"].tolist() == [0.5, 0.5]
    assert len(app.get("plotly_chart")) == 2


def test_banking_dashboard_segment_selector_updates_aggregation(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("bank-002"), prepare_bank_marketing(_raw_bank_data()))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()
    assert not app.exception
    assert app.selectbox[1].value == "job"

    app.selectbox[1].set_value("month").run()

    assert not app.exception
    assert set(app.dataframe[0].value["segment"]) == {"may", "jun", "jul"}
    assert len(app.get("plotly_chart")) == 2


def test_banking_dashboard_shows_empty_state_without_banking_datasets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    register_dataset(settings, _record("retail-001", industry="retail"))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("No Banking Datasets Registered" in item.value for item in app.markdown)
    assert not app.metric
    assert not app.dataframe
    assert not app.get("plotly_chart")


def test_banking_dashboard_shows_empty_state_for_empty_registered_dataset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_raw_bank_data().iloc[0:0])
    ingest_dataset(settings, _record("bank-empty"), prepared)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Banking Dataset Contains No Campaigns" in item.value for item in app.markdown)
    assert not app.metric
    assert not app.dataframe
    assert not app.get("plotly_chart")


def test_banking_dashboard_trains_baseline_on_demand_and_persists_result(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_model_raw_bank_data())
    ingest_dataset(settings, _record("bank-model"), prepared)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert not any(metric.label == "Model Accuracy" for metric in app.metric)
    assert "marketmind_banking_baseline_bank-model" not in app.session_state

    app.button[0].click().run()

    assert not app.exception
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Model Accuracy"].endswith("%")
    assert metrics["Model Precision"].endswith("%")
    assert metrics["Model Recall"].endswith("%")
    assert metrics["Model F1"].endswith("%")
    assert metrics["Model ROC-AUC"]
    assert metrics["Model Avg Precision"]
    assert "marketmind_banking_baseline_bank-model" in app.session_state
    assert any(
        "Excluded post-contact feature(s): duration" in item.value
        for item in app.caption
    )

    confusion = app.dataframe[2].value
    assert confusion.index.tolist() == [
        "Actual: Not Subscribed",
        "Actual: Subscribed",
    ]
    assert confusion.columns.tolist() == [
        "Predicted: Not Subscribed",
        "Predicted: Subscribed",
    ]
    assert int(confusion.to_numpy().sum()) == 12

    app.selectbox[1].set_value("month").run()

    assert not app.exception
    assert any(metric.label == "Model Accuracy" for metric in app.metric)
    assert "marketmind_banking_baseline_bank-model" in app.session_state


def test_banking_dashboard_reports_insufficient_data_when_training_requested(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_raw_bank_data())
    ingest_dataset(settings, _record("bank-small"), prepared)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()
    app.button[0].click().run()

    assert not app.exception
    assert any(
        "Bank Marketing Baseline Could Not Be Trained" in item.value
        for item in app.error
    )
    assert not any(metric.label == "Model Accuracy" for metric in app.metric)


def test_banking_dashboard_reports_invalid_prepared_dataset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    invalid = pd.DataFrame({"age": [30], "y": ["yes"]})
    ingest_dataset(settings, _record("bank-invalid"), invalid)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Banking Dataset Could Not Be Analyzed" in item.value for item in app.error)
    assert not app.metric
    assert not app.dataframe
    assert not app.get("plotly_chart")
