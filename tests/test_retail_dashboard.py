from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.ingestion import ingest_dataset
from marketmind.registry import DatasetRecord, register_dataset

APP_PATH = str(Path(__file__).resolve().parents[1] / "app" / "main.py")


def _record(
    dataset_id: str,
    industry: str = "retail",
    *,
    name: str = "Online Retail",
) -> DatasetRecord:
    return DatasetRecord(
        metadata=DatasetMetadata(
            dataset_id=dataset_id,
            name=name,
            industry=industry,
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        storage_path=PurePosixPath(f"datasets/{dataset_id}.parquet"),
    )


def _transactions() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["10001", "10001", "10002"],
            "stock_code": ["A", "B", "A"],
            "description": ["Widget A", "Widget B", "Widget A"],
            "quantity": [2, 1, 3],
            "invoice_date": pd.to_datetime(
                ["2026-01-01", "2026-01-01", "2026-01-02"]
            ),
            "unit_price": [10.0, 5.0, 10.0],
            "customer_id": pd.Series([1, 1, 2], dtype="Int64"),
            "country": ["United Kingdom"] * 3,
        }
    )


def _repeat_transactions() -> pd.DataFrame:
    additional = pd.DataFrame(
        {
            "invoice_no": ["10003", "10004"],
            "stock_code": ["A", "C"],
            "description": ["Widget A", "Widget C"],
            "quantity": [1, 2],
            "invoice_date": pd.to_datetime(["2026-01-03", "2026-01-04"]),
            "unit_price": [10.0, 10.0],
            "customer_id": pd.Series([1, 3], dtype="Int64"),
            "country": ["United Kingdom", "United Kingdom"],
        }
    )
    return pd.concat([_transactions(), additional], ignore_index=True)


def _open_retail_page() -> AppTest:
    app = AppTest.from_file(APP_PATH).run()
    app.sidebar.radio(key="marketmind_navigation_page").set_value(
        "Retail & E-commerce"
    ).run()
    return app


def test_retail_dashboard_renders_real_sales_and_product_analytics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("retail-001"), _transactions())
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert any("Retail & E-commerce" in title.value for title in app.title)
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Gross Revenue"] == "55.00"
    assert metrics["Units Sold"] == "6"
    assert metrics["Invoices"] == "2"
    assert metrics["Products"] == "2"
    assert metrics["Average Order Value"] == "27.50"
    assert len(app.get("plotly_chart")) == 9
    assert {metric.label: metric.value for metric in app.metric}["Identified Customers"] == "2"

    product_table = app.dataframe[0].value
    assert product_table["stock_code"].tolist() == ["A", "B"]
    assert product_table["gross_revenue"].tolist() == [50.0, 5.0]
    assert product_table["units_sold"].tolist() == [5, 1]
    assert product_table["invoice_count"].tolist() == [2, 1]
    assert product_table["average_selling_price"].tolist() == [10.0, 5.0]

    customer_table = app.dataframe[1].value
    assert customer_table["customer_id"].tolist() == [2, 1]
    assert customer_table["recency_days"].tolist() == [0, 1]
    assert customer_table["frequency"].tolist() == [1, 1]
    assert customer_table["monetary_value"].tolist() == [30.0, 25.0]

    cohort_table = app.dataframe[2].value
    assert cohort_table["cohort_size"].tolist() == [2]
    assert cohort_table["active_customers"].tolist() == [2]
    assert cohort_table["retention_rate"].tolist() == [1.0]
    assert cohort_table["is_partial_month"].tolist() == [True]
    assert any("partial observation month" in item.value.lower() for item in app.warning)

    concentration_table = app.dataframe[3].value
    assert concentration_table["stock_code"].tolist() == ["A", "B"]
    assert concentration_table["is_within_threshold"].tolist() == [True, False]
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Products to 80% Revenue"] == "1"
    assert metrics["Catalog Share for 80% Revenue"] == "50.0%"

    order_table = app.dataframe[4].value
    assert order_table["invoice_no"].tolist() == ["10001", "10002"]
    assert order_table["gross_revenue"].tolist() == [25.0, 30.0]
    assert order_table["units_sold"].tolist() == [3, 3]
    assert order_table["product_count"].tolist() == [2, 1]
    order_metrics = {metric.label: metric.value for metric in app.metric}
    assert order_metrics["Median Order Value"] == "27.50"
    assert order_metrics["Average Units per Order"] == "3.00"
    assert order_metrics["Average Products per Order"] == "1.50"
    assert order_metrics["Orders Analysed"] == "2"

    weekday_table = app.dataframe[5].value
    assert weekday_table["weekday_name"].tolist() == ["Thursday", "Friday"]
    assert weekday_table["gross_revenue"].tolist() == [25.0, 30.0]
    assert weekday_table["invoice_count"].tolist() == [1, 1]


def test_retail_dashboard_product_limit_controls_table_and_chart(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    transactions = pd.concat(
        [
            _transactions(),
            pd.DataFrame(
                {
                    "invoice_no": ["10003"],
                    "stock_code": ["C"],
                    "description": ["Widget C"],
                    "quantity": [1],
                    "invoice_date": pd.to_datetime(["2026-01-03"]),
                    "unit_price": [4.0],
                    "customer_id": pd.Series([3], dtype="Int64"),
                    "country": ["United Kingdom"],
                }
            ),
        ],
        ignore_index=True,
    )
    ingest_dataset(settings, _record("retail-002"), transactions)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()
    assert not app.exception
    assert app.slider[0].max == 3
    assert app.dataframe[0].value["stock_code"].tolist() == ["A", "B", "C"]

    app.slider[0].set_value(1).run()

    assert not app.exception
    assert app.dataframe[0].value["stock_code"].tolist() == ["A"]
    assert len(app.get("plotly_chart")) == 9


def test_retail_dashboard_customer_limit_controls_rfm_table(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("retail-rfm"), _transactions())
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert app.slider[1].max == 2
    assert app.dataframe[1].value["customer_id"].tolist() == [2, 1]

    app.slider[1].set_value(1).run()

    assert not app.exception
    assert app.dataframe[1].value["customer_id"].tolist() == [2]
    assert len(app.get("plotly_chart")) == 9


def test_retail_dashboard_keeps_sales_views_when_customer_ids_are_missing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    transactions = _transactions().drop(columns="customer_id")
    ingest_dataset(settings, _record("retail-no-customer-ids"), transactions)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert any("Customer IDs Unavailable" in item.value for item in app.markdown)
    assert len(app.get("plotly_chart")) == 5
    assert len(app.dataframe) == 4
    assert any("Customer IDs Unavailable" in item.value for item in app.markdown)
    assert any(
        "Repeat-purchase metrics require customer identifiers" in item.value
        for item in app.markdown
    )
    assert {metric.label for metric in app.metric} >= {"Gross Revenue", "Products"}


def test_retail_dashboard_handles_datasets_without_identified_customers(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    transactions = _transactions()
    transactions["customer_id"] = pd.Series([pd.NA] * len(transactions), dtype="Int64")
    ingest_dataset(settings, _record("retail-anonymous"), transactions)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert any("No Identified Customers" in item.value for item in app.markdown)
    assert len(app.get("plotly_chart")) == 5
    assert len(app.dataframe) == 4
    assert any("No Customer Cohort Data" in item.value for item in app.markdown)
    assert any("No Identified Customers for Repeat Analysis" in item.value for item in app.markdown)
    assert any("Customer Revenue Concentration Unavailable" in item.value for item in app.markdown)


def test_retail_dashboard_renders_repeat_purchase_metrics_and_distribution(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("retail-repeat"), _repeat_transactions())
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    metrics = {metric.label: metric.value for metric in app.metric}
    assert metrics["Repeat Customers"] == "1"
    assert metrics["Repeat Customer Rate"] == "33.3%"
    assert metrics["Avg Invoices per Customer"] == "1.33"
    assert metrics["Repeat Revenue Share"] == "41.2%"
    frequency_table = app.dataframe[6].value
    assert frequency_table["invoice_frequency"].tolist() == [1, 2]
    assert frequency_table["customer_count"].tolist() == [2, 1]

    customer_concentration_table = app.dataframe[7].value
    assert customer_concentration_table["customer_id"].tolist() == [1, 2, 3]
    assert customer_concentration_table["is_in_top_group"].tolist() == [True, False, False]
    concentration_metrics = {metric.label: metric.value for metric in app.metric}
    assert concentration_metrics["Top 10% Customer Revenue Share"] == "41.2%"
    assert concentration_metrics["Customers in Top 10% Group"] == "1"
    assert len(app.get("plotly_chart")) == 9


def test_retail_dashboard_only_offers_registered_retail_datasets(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    ingest_dataset(settings, _record("retail-001"), _transactions())
    register_dataset(settings, _record("bank-001", "banking", name="Bank Campaigns"))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert len(app.selectbox) == 1
    assert app.selectbox[0].options == ["Online Retail · retail-001"]


def test_retail_dashboard_shows_empty_state_without_retail_data(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    register_dataset(settings, _record("bank-001", "banking", name="Bank Campaigns"))
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert any("No Retail Datasets Registered" in item.value for item in app.markdown)
    assert not app.metric
    assert not app.get("plotly_chart")
    assert not app.dataframe


def test_retail_dashboard_shows_empty_state_for_empty_retail_dataset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    empty_transactions = _transactions().iloc[0:0].copy()
    ingest_dataset(settings, _record("retail-empty"), empty_transactions)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert any(
        "Retail Dataset Contains No Transactions" in item.value
        for item in app.markdown
    )
    assert not app.dataframe
    assert not app.get("plotly_chart")


def test_retail_dashboard_reports_invalid_prepared_transaction_schema(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    invalid_data = pd.DataFrame({"order_id": [1], "amount": [20.0]})
    ingest_dataset(settings, _record("retail-invalid"), invalid_data)
    monkeypatch.setenv("MARKETMIND_DATA_DIR", str(tmp_path))

    app = _open_retail_page()

    assert not app.exception
    assert any(
        "Retail Dataset Could Not Be Analyzed" in item.value for item in app.error
    )
    assert not app.metric
    assert not app.get("plotly_chart")
    assert not app.dataframe
