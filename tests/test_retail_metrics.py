from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_metrics import (
    RetailSalesSummary,
    aggregate_daily_sales,
    aggregate_monthly_sales,
    summarize_retail_sales,
)


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B", "C"],
            "stock_code": ["P1", "P2", "P1", "P3"],
            "quantity": [2, 1, 3, 4],
            "invoice_date": pd.to_datetime(
                ["2024-01-01 10:00", "2024-01-01 11:00", "2024-01-02 00:00", "2024-02-01 00:00"]
            ),
            "unit_price": [10.0, 5.0, 10.0, 2.5],
        }
    )


def test_summarize_retail_sales_calculates_headline_kpis() -> None:
    result = summarize_retail_sales(_sales())

    assert result == RetailSalesSummary(
        gross_revenue=65.0,
        units_sold=10,
        invoice_count=3,
        product_count=3,
        average_order_value=65.0 / 3,
    )


def test_summarize_retail_sales_empty_input_returns_zero_metrics() -> None:
    result = summarize_retail_sales(_sales().iloc[0:0])

    assert result == RetailSalesSummary(0.0, 0, 0, 0, 0.0)


def test_daily_sales_aggregates_lines_and_distinct_invoices() -> None:
    result = aggregate_daily_sales(_sales())

    assert result["date"].tolist() == [
        pd.Timestamp("2024-01-01"),
        pd.Timestamp("2024-01-02"),
        pd.Timestamp("2024-02-01"),
    ]
    assert result["gross_revenue"].tolist() == [25.0, 30.0, 10.0]
    assert result["units_sold"].tolist() == [3, 3, 4]
    assert result["invoice_count"].tolist() == [1, 1, 1]
    assert result["average_order_value"].tolist() == [25.0, 30.0, 10.0]


def test_monthly_sales_aggregates_across_days() -> None:
    result = aggregate_monthly_sales(_sales())

    assert result["month"].tolist() == [
        pd.Timestamp("2024-01-01"),
        pd.Timestamp("2024-02-01"),
    ]
    assert result["gross_revenue"].tolist() == [55.0, 10.0]
    assert result["units_sold"].tolist() == [6, 4]
    assert result["invoice_count"].tolist() == [2, 1]


def test_period_aggregations_return_stable_empty_schema() -> None:
    empty = _sales().iloc[0:0]

    daily = aggregate_daily_sales(empty)
    monthly = aggregate_monthly_sales(empty)

    assert list(daily.columns) == [
        "date", "gross_revenue", "units_sold", "invoice_count", "average_order_value"
    ]
    assert list(monthly.columns) == [
        "month", "gross_revenue", "units_sold", "invoice_count", "average_order_value"
    ]
    assert daily.empty and monthly.empty


@pytest.mark.parametrize(
    "mutate",
    [
        lambda frame: frame.drop(columns="invoice_no"),
        lambda frame: frame.assign(invoice_no=["A", None, "B", "C"]),
        lambda frame: frame.assign(invoice_date=["bad"] * 4),
        lambda frame: frame.assign(quantity=[1, 1, 1, 0]),
        lambda frame: frame.assign(quantity=[1, 1, 1, 1.5]),
        lambda frame: frame.assign(unit_price=[1, 1, float("inf"), 1]),
        lambda frame: frame.assign(stock_code=["P", "", "P", "P"]),
    ],
)
def test_sales_metrics_reject_invalid_transaction_data(mutate) -> None:
    dataframe = mutate(_sales())

    with pytest.raises(DataContractError):
        summarize_retail_sales(dataframe)


def test_sales_metrics_reject_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        summarize_retail_sales([{"invoice_no": "A"}])  # type: ignore[arg-type]


def test_sales_metrics_are_deterministic_and_do_not_mutate_input() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = aggregate_monthly_sales(dataframe)
    second = aggregate_monthly_sales(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
