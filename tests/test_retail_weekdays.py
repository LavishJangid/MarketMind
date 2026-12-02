from __future__ import annotations

import pandas as pd
from pandas.testing import assert_frame_equal

from marketmind.retail_weekdays import aggregate_weekday_sales


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B", "C"],
            "stock_code": ["P1", "P2", "P1", "P3"],
            "quantity": [2, 1, 3, 2],
            "invoice_date": pd.to_datetime(
                ["2024-01-01", "2024-01-01", "2024-01-02", "2024-01-08"]
            ),
            "unit_price": [10.0, 5.0, 10.0, 4.0],
        }
    )


def test_weekday_sales_uses_calendar_order_and_distinct_invoices() -> None:
    result = aggregate_weekday_sales(_sales())

    assert result["weekday_number"].tolist() == [0, 1]
    assert result["weekday_name"].tolist() == ["Monday", "Tuesday"]
    assert result["gross_revenue"].tolist() == [33.0, 30.0]
    assert result["units_sold"].tolist() == [5, 3]
    assert result["invoice_count"].tolist() == [2, 1]
    assert result["average_order_value"].tolist() == [16.5, 30.0]


def test_weekday_sales_does_not_fill_unobserved_weekdays() -> None:
    result = aggregate_weekday_sales(_sales())

    assert "Wednesday" not in result["weekday_name"].tolist()
    assert result["weekday_number"].is_monotonic_increasing


def test_weekday_sales_empty_input_has_stable_schema() -> None:
    result = aggregate_weekday_sales(_sales().iloc[0:0])

    assert list(result.columns) == [
        "weekday_number",
        "weekday_name",
        "gross_revenue",
        "units_sold",
        "invoice_count",
        "average_order_value",
    ]
    assert result.empty
    assert str(result["weekday_number"].dtype) == "int64"
    assert str(result["weekday_name"].dtype) == "string"


def test_weekday_sales_is_deterministic_and_does_not_mutate_input() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = aggregate_weekday_sales(dataframe)
    second = aggregate_weekday_sales(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
