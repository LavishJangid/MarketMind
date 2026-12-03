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



def _large_raw_bank_data() -> pd.DataFrame:
    return pd.concat([_raw_bank_data()] * 15, ignore_index=True)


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
    assert len(app.get("plotly_chart")) == 7
    assert any("Model Evaluation Unavailable" in item.value for item in app.markdown)


def test_banking_dashboard_renders_holdout_model_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_large_raw_bank_data())
    ingest_dataset(settings, _record("bank-model"), prepared)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Subscription Model Evaluation" in item.value for item in app.subheader)
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Accuracy"]
    assert metrics["Precision"]
    assert metrics["Recall"]
    assert metrics["F1 Score"]
    assert metrics["ROC-AUC"]
    assert metrics["Average Precision"]
    assert len(app.get("plotly_chart")) == 13
    assert any("duration feature is excluded" in item.value for item in app.caption)


def test_banking_dashboard_keeps_campaign_analytics_when_model_has_one_class(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    raw = _large_raw_bank_data()
    raw["y"] = "yes"
    ingest_dataset(settings, _record("bank-one-class"), prepare_bank_marketing(raw))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Model Evaluation Unavailable" in item.value for item in app.markdown)
    assert any(metric.label == "Contacts" for metric in app.metric)
    assert len(app.get("plotly_chart")) == 7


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
    assert len(app.get("plotly_chart")) == 7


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
    assert not app.get("download_button")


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


def test_banking_dashboard_renders_model_feature_effects(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-effects"),
        prepare_bank_marketing(_large_raw_bank_data()),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Model Feature Effects" in item.value for item in app.subheader)
    assert any("Feature" in frame.value.columns for frame in app.dataframe)
    assert len(app.get("plotly_chart")) == 13


def test_banking_dashboard_threshold_slider_updates_metrics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-threshold"),
        prepare_bank_marketing(_large_raw_bank_data()),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Decision Threshold Explorer" in item.value for item in app.subheader)
    assert any("Probability Calibration" in item.value for item in app.subheader)
    assert any(metric.label == "F1 at threshold" for metric in app.metric)
    assert len(app.get("plotly_chart")) == 13

    app.slider(key="marketmind_banking_decision_threshold").set_value(0.75).run()

    assert not app.exception
    assert any(metric.label == "Threshold" and metric.value == "0.75" for metric in app.metric)


def test_banking_dashboard_renders_previous_contact_history(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-history"),
        prepare_bank_marketing(_large_raw_bank_data()),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Previous Campaign Contact History" in item.value for item in app.subheader)
    assert any(
        "previous_contact_status" in frame.value.columns
        for frame in app.dataframe
    )
    assert len(app.get("plotly_chart")) == 13


def test_banking_dashboard_renders_calendar_timing_patterns(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-timing"),
        prepare_bank_marketing(_large_raw_bank_data()),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Campaign Timing Patterns" in item.value for item in app.subheader)
    assert len(app.get("plotly_chart")) == 13


def test_banking_dashboard_renders_age_and_balance_segments(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-age-balance"),
        prepare_bank_marketing(_large_raw_bank_data()),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any("Age and Account-Balance Segments" in item.value for item in app.subheader)
    assert any("age_band" in frame.value.columns for frame in app.dataframe)
    assert any("balance_band" in frame.value.columns for frame in app.dataframe)
    assert len(app.get("plotly_chart")) == 13


def test_banking_dashboard_exposes_selected_dataset_csv_exports(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(
        settings,
        _record("bank-export"),
        prepare_bank_marketing(_large_raw_bank_data()),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    filenames = {button.proto.file_name for button in app.get("download_button")}
    assert "bank-export-segment-performance.csv" in filenames
    assert "bank-export-contact-frequency.csv" in filenames
    assert "bank-export-previous-contact-history.csv" in filenames
    assert "bank-export-age-segments.csv" in filenames
    assert "bank-export-balance-segments.csv" in filenames
    assert "bank-export-model-calibration.csv" in filenames
    assert "bank-export-model-feature-effects.csv" in filenames
    assert not any("raw" in filename.lower() for filename in filenames)


def test_banking_dashboard_compares_multiple_registered_datasets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    prepared = prepare_bank_marketing(_raw_bank_data())
    ingest_dataset(settings, _record("bank-compare-a"), prepared)
    second = prepared.copy(deep=True)
    second["subscribed"] = ~second["subscribed"]
    ingest_dataset(settings, _record("bank-compare-b"), second)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_banking_page()

    assert not app.exception
    assert any(
        "Registered Banking Dataset Comparison" in item.value
        for item in app.subheader
    )
    comparison = app.dataframe[-1].value
    assert set(comparison["Dataset ID"]) == {"bank-compare-a", "bank-compare-b"}
    assert len(app.get("plotly_chart")) == 14
