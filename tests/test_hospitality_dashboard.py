from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.hospitality import prepare_hospitality_bookings
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord

APP_PATH = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


def _record(dataset_id: str) -> DatasetRecord:
    return DatasetRecord(
        DatasetMetadata(
            dataset_id=dataset_id,
            name="Hotel Booking Sample",
            industry="hospitality",
            created_at=datetime(2026, 12, 3, tzinfo=UTC),
        ),
        PurePosixPath(f"datasets/{dataset_id}.parquet"),
    )


def _raw_bookings() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "hotel": ["Resort Hotel", "City Hotel", "Resort Hotel"],
            "is_canceled": [0, 1, 0],
            "lead_time": [2, 10, 200],
            "arrival_date_year": [2017, 2017, 2018],
            "arrival_date_month": ["March", "January", "February"],
            "arrival_date_day_of_month": [3, 4, 5],
            "stays_in_weekend_nights": [1, 2, 0],
            "stays_in_week_nights": [2, 3, 4],
            "adults": [2, 1, 2],
            "children": [0, 1, None],
            "babies": [0, 0, 0],
            "meal": ["BB"] * 3,
            "market_segment": ["Online TA", "Direct", "Direct"],
            "distribution_channel": ["TA/TO", "Direct", "TA/TO"],
            "is_repeated_guest": [0, 0, 1],
            "previous_cancellations": [0, 0, 1],
            "previous_bookings_not_canceled": [0, 0, 2],
            "reserved_room_type": ["A", "A", "D"],
            "assigned_room_type": ["A", "D", "D"],
            "deposit_type": ["No Deposit", "Non Refund", "No Deposit"],
            "customer_type": ["Transient", "Contract", "Transient"],
            "adr": [100.0, 200.0, 150.0],
        }
    )


def _open_page() -> AppTest:
    app = AppTest.from_file(APP_PATH).run()
    app.sidebar.radio(key="marketmind_navigation_page").set_value("Hospitality").run()
    return app


def test_hospitality_dashboard_shows_empty_state_without_registered_data(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path / "empty"))
    app = _open_page()

    assert not app.exception
    assert any("Hospitality" in title.value for title in app.title)
    assert any("No Hospitality Datasets Registered" in item.value for item in app.markdown)
    assert not app.metric


def test_hospitality_dashboard_renders_registered_booking_analytics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("hotel-001"), prepare_hospitality_bookings(_raw_bookings()))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_page()

    assert not app.exception
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Reservations"] == "3"
    assert metrics["Cancellations"] == "1"
    assert metrics["Cancellation Rate"] == "33.3%"
    assert metrics["Realized Room Nights"] == "7"
    assert metrics["Reserved/Assigned Room-Type Changes"] == "1"
    assert any("Monthly Booking Demand" in item.value for item in app.subheader)
    assert any("Lead-Time Insights" in item.value for item in app.subheader)
    assert len(app.get("plotly_chart")) == 2


def test_hospitality_dashboard_reports_invalid_registered_data(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("hotel-invalid"), pd.DataFrame({"wrong": [1]}))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_page()

    assert not app.exception
    assert any(
        "Hospitality Dataset Could Not Be Analyzed" in item.value
        for item in app.error
    )
    assert not app.metric
    assert not app.dataframe


def test_hospitality_dashboard_shows_baseline_forecast_for_sufficient_history(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    source = pd.concat([_raw_bookings().iloc[[0]].copy() for _ in range(8)], ignore_index=True)
    months = [
        ("January", 1), ("February", 2), ("March", 3), ("April", 4),
        ("May", 5), ("June", 6), ("July", 7), ("August", 8),
    ]
    source["arrival_date_year"] = [2024] * 8
    source["arrival_date_month"] = [month for month, _ in months]
    source["arrival_date_day_of_month"] = [day for _, day in months]
    ingest_dataset(
        settings,
        _record("hotel-forecast"),
        prepare_hospitality_bookings(source),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_page()

    assert not app.exception
    assert any("Monthly Demand Baseline Forecast" in item.value for item in app.subheader)
    assert any(metric.label == "Holdout MAE" for metric in app.metric)
    assert any(metric.label == "Holdout RMSE" for metric in app.metric)
    assert any(
        "Chronological holdout diagnostics" in item.value
        for item in app.caption
    )
