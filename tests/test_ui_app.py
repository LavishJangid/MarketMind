from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import plotly.graph_objects as go
import pytest
from streamlit.testing.v1 import AppTest

import pandas as pd

from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord

from app.ui.theme import plotly_layout_defaults

APP_PATH = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


def test_overview_renders_empty_state_without_registry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path / "missing_data"))
    monkeypatch.setenv("MARKETMIND_ENVIRONMENT", "testing")

    at = AppTest.from_file(APP_PATH).run()

    assert not at.exception
    assert any("Platform Overview" in title.value for title in at.title)
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Registered Datasets"] == "0"
    assert metrics["Active Industries"] == "0 / 3"
    assert metrics["Registry Status"] == "Not Initialized"

    subheaders = {s.value for s in at.subheader}
    assert {"Retail & E-commerce", "Banking & Marketing", "Hospitality"}.issubset(subheaders)


def test_overview_renders_registered_datasets_from_registry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    registry_file = tmp_path / "registry.json"
    registry_file.write_text(
        json.dumps(
            [
                {
                    "dataset_id": "hosp-2026",
                    "name": "Resort Bookings",
                    "industry": "hospitality",
                    "created_at": "2026-03-01T12:00:00+00:00",
                    "source": "pms",
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    at = AppTest.from_file(APP_PATH).run()

    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Registered Datasets"] == "1"
    assert metrics["Active Industries"] == "1 / 3"
    assert metrics["Registry Status"] == "Ready"
    assert any("Resort Bookings" in md.value for md in at.markdown)


def test_overview_renders_registry_error_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "registry.json").write_text("{malformed", encoding="utf-8")
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    at = AppTest.from_file(APP_PATH).run()

    assert not at.exception
    metrics = {metric.label: metric.value for metric in at.metric}
    assert metrics["Registry Status"] == "Error"
    assert any("Dataset Registry Could Not Be Loaded" in error.value for error in at.error)


def test_sidebar_navigation_opens_retail_dashboard_empty_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    at = AppTest.from_file(APP_PATH).run()
    at.sidebar.radio(key="marketmind_navigation_page").set_value("Retail & E-commerce").run()

    assert not at.exception
    assert any("Retail & E-commerce" in title.value for title in at.title)
    assert any("No Retail Datasets Registered" in md.value for md in at.markdown)


def test_invalid_configuration_renders_error_component(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MARKETMIND_LOG_LEVEL", "TRACE")

    at = AppTest.from_file(APP_PATH).run()

    assert not at.exception
    assert len(at.error) == 1
    assert "Invalid Application Configuration" in at.error[0].value


def test_plotly_layout_defaults_build_valid_figure() -> None:
    fig = go.Figure(layout=plotly_layout_defaults(title="MarketMind Chart"))
    assert fig.layout.title.text == "MarketMind Chart"
    assert len(fig.layout.colorway) >= 3



def test_quality_dashboard_renders_empty_state_without_registered_datasets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path / "empty_data"))

    at = AppTest.from_file(APP_PATH).run()
    at.sidebar.radio(key="marketmind_navigation_page").set_value("Dataset Quality").run()

    assert not at.exception
    assert any("Dataset Quality & Validation" in title.value for title in at.title)
    assert any("No Registered Datasets" in md.value for md in at.markdown)


def test_quality_dashboard_profiles_registered_dataset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    record = DatasetRecord(
        DatasetMetadata(
            dataset_id="quality-ui-001",
            name="Quality UI sample",
            industry="retail",
            created_at=datetime(2026, 12, 3, tzinfo=UTC),
        ),
        PurePosixPath("datasets/quality-ui.parquet"),
    )
    ingest_dataset(
        settings,
        record,
        pd.DataFrame(
            {
                "order_id": [1, 2, 3],
                "amount": [10.0, None, 30.0],
            }
        ),
    )
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    at = AppTest.from_file(APP_PATH).run()
    at.sidebar.radio(key="marketmind_navigation_page").set_value("Dataset Quality").run()

    assert not at.exception
    assert any("Dataset Quality & Validation" in title.value for title in at.title)
    assert {metric.label for metric in at.metric} >= {
        "Rows",
        "Columns",
        "Duplicate rows",
        "Quality violations",
        "Validation status",
    }
    assert any("Column quality profile" in item.value for item in at.subheader)
    assert any("Schema drift" in item.value for item in at.subheader)
