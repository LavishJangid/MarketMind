from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_orders import (
    OrderEconomicsSummary,
    aggregate_invoice_performance,
    summarize_order_economics,
)


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["100", "100", "101", "102"],
            "stock_code": ["A", "B", "A", "C"],
            "quantity": [2, 1, 3, 2],
            "invoice_date": pd.to_datetime(
                ["2024-01-01 10:00", "2024-01-01 10:05", "2024-01-02 00:00", "2024-01-03 00:00"]
            ),
            "unit_price": [10.0, 5.0, 10.0, 4.0],
            "customer_id": [pd.NA, 1, 1, pd.NA],
        }
    )


def test_invoice_performance_aggregates_distinct_orders_and_basket_sizes() -> None:
    result = aggregate_invoice_performance(_sales())

    assert result["invoice_no"].tolist() == ["100", "101", "102"]
    assert result["gross_revenue"].tolist() == [25.0, 30.0, 8.0]
    assert result["units_sold"].tolist() == [3, 3, 2]
    assert result["product_count"].tolist() == [2, 1, 1]
    assert result["line_count"].tolist() == [2, 1, 1]
    assert result["invoice_date"].tolist() == list(
        pd.to_datetime(["2024-01-01 10:00", "2024-01-02 00:00", "2024-01-03 00:00"])
    )


def test_order_economics_summarizes_invoice_value_and_basket_size() -> None:
    result = summarize_order_economics(_sales())

    assert result == OrderEconomicsSummary(
        order_count=3,
        total_gross_revenue=63.0,
        average_order_value=21.0,
        median_order_value=25.0,
        average_units_per_order=8 / 3,
        average_products_per_order=4 / 3,
    )


def test_order_economics_empty_input_returns_zero_summary_and_stable_schema() -> None:
    empty = _sales().iloc[0:0]

    invoices = aggregate_invoice_performance(empty)
    summary = summarize_order_economics(empty)

    assert list(invoices.columns) == [
        "invoice_no",
        "invoice_date",
        "gross_revenue",
        "units_sold",
        "product_count",
        "line_count",
    ]
    assert invoices.empty
    assert summary == OrderEconomicsSummary(0, 0.0, 0.0, 0.0, 0.0, 0.0)


def test_order_economics_does_not_require_customer_ids() -> None:
    result = aggregate_invoice_performance(_sales().drop(columns="customer_id"))

    assert len(result) == 3
    assert result["gross_revenue"].sum() == 63.0


def test_order_economics_is_deterministic_and_read_only() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = aggregate_invoice_performance(dataframe)
    second = aggregate_invoice_performance(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)


def test_order_economics_rejects_invalid_prepared_transactions() -> None:
    with pytest.raises(DataContractError, match="missing"):
        aggregate_invoice_performance(pd.DataFrame({"order_id": [1]}))
