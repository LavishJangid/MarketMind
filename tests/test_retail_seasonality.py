from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.retail_seasonality import (
    aggregate_month_of_year_sales,
    aggregate_weekly_sales,
)


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B", "C"],
            "stock_code": ["X", "Y", "X", "Z"],
            "quantity": [2, 1, 3, 1],
            "invoice_date": pd.to_datetime(
                ["2025-12-29", "2025-12-30", "2026-01-04", "2026-02-02"]
            ),
            "unit_price": [10.0, 5.0, 10.0, 8.0],
        }
    )


def test_weekly_sales_uses_monday_start_and_distinct_invoices() -> None:
    result = aggregate_weekly_sales(_sales())

    assert result["week_start"].tolist() == [
        datetime(2025, 12, 29),
        datetime(2026, 2, 2),
    ]
    assert result["gross_revenue"].tolist() == [55.0, 8.0]
    assert result["units_sold"].tolist() == [6, 1]
    assert result["invoice_count"].tolist() == [2, 1]
    assert result["average_order_value"].tolist() == [27.5, 8.0]


def test_month_of_year_sales_combines_years_and_orders_calendar_months() -> None:
    dataframe = pd.concat(
        [
            _sales(),
            pd.DataFrame(
                {
                    "invoice_no": ["D"],
                    "stock_code": ["Q"],
                    "quantity": [2],
                    "invoice_date": pd.to_datetime(["2026-12-15"]),
                    "unit_price": [10.0],
                }
            ),
        ],
        ignore_index=True,
    )

    result = aggregate_month_of_year_sales(dataframe)

    assert result["month"].tolist() == [1, 2, 12]
    assert result["month_name"].tolist() == ["January", "February", "December"]
    assert result["gross_revenue"].tolist() == [30.0, 8.0, 45.0]
    assert result["invoice_count"].tolist() == [1, 1, 2]


def test_empty_weekly_and_month_of_year_results_have_stable_dtypes() -> None:
    empty = _sales().iloc[0:0].copy()

    weekly = aggregate_weekly_sales(empty)
    monthly = aggregate_month_of_year_sales(empty)

    assert weekly.empty
    assert str(weekly["week_start"].dtype) == "datetime64[ns]"
    assert str(weekly["units_sold"].dtype) == "int64"
    assert monthly.empty
    assert str(monthly["month_name"].dtype) == "string"
    assert str(monthly["month"].dtype) == "int64"


def test_retail_period_aggregations_reject_invalid_transactions() -> None:
    invalid = _sales()
    invalid["quantity"] = invalid["quantity"].astype("float64")
    invalid.loc[0, "quantity"] = 1.5

    with pytest.raises(DataContractError, match="whole numbers"):
        aggregate_weekly_sales(invalid)

    with pytest.raises(DataContractError, match="whole numbers"):
        aggregate_month_of_year_sales(invalid)


def test_retail_period_aggregations_do_not_modify_input() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    aggregate_weekly_sales(dataframe)
    aggregate_month_of_year_sales(dataframe)

    pd.testing.assert_frame_equal(dataframe, original)
