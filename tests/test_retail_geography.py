from __future__ import annotations

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.retail_geography import aggregate_country_performance


def _transactions() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["10001", "10001", "10002", "10003", "10004"],
            "stock_code": ["A", "B", "A", "C", "D"],
            "quantity": [2, 1, 3, 1, 2],
            "invoice_date": pd.to_datetime(
                ["2026-01-01", "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
            ),
            "unit_price": [10.0, 5.0, 10.0, 20.0, 5.0],
            "customer_id": pd.Series([1, 1, 2, pd.NA, 3], dtype="Int64"),
            "country": [" United Kingdom ", "United Kingdom", "France", "France", None],
        }
    )


def test_country_performance_calculates_metrics_and_revenue_share() -> None:
    result = aggregate_country_performance(_transactions())

    assert result["country"].tolist() == ["United Kingdom", "France"]
    assert result["units_sold"].tolist() == [6, 4]
    assert result["gross_revenue"].tolist() == [35.0, 50.0]
    assert result["invoice_count"].tolist() == [2, 2]
    assert result["customer_count"].tolist() == [2, 0]
    assert result["average_order_value"].tolist() == [17.5, 25.0]
    assert result["revenue_share"].sum() == pytest.approx(1.0)
    assert result["revenue_share"].tolist() == pytest.approx([35 / 85, 50 / 85])


def test_country_performance_excludes_missing_and_blank_country_without_losing_other_rows() -> None:
    dataframe = _transactions()
    dataframe.loc[4, "country"] = "   "

    result = aggregate_country_performance(dataframe)

    assert result["gross_revenue"].sum() == pytest.approx(85.0)
    assert result["country"].tolist() == ["United Kingdom", "France"]


def test_country_performance_counts_distinct_customers_and_ignores_missing_ids() -> None:
    dataframe = _transactions()
    dataframe.loc[3, "customer_id"] = 2

    result = aggregate_country_performance(dataframe)
    france = result.loc[result["country"].eq("France")].iloc[0]

    assert france["customer_count"] == 1
    assert france["invoice_count"] == 2


def test_country_performance_uses_country_name_as_deterministic_tie_breaker() -> None:
    dataframe = _transactions()
    dataframe.loc[2, "unit_price"] = 5.0
    dataframe.loc[3, "unit_price"] = 10.0

    result = aggregate_country_performance(dataframe)

    assert result["gross_revenue"].tolist() == [35.0, 35.0]
    assert result["country"].tolist() == ["France", "United Kingdom"]


def test_country_performance_empty_input_has_stable_schema() -> None:
    dataframe = _transactions().iloc[0:0]

    result = aggregate_country_performance(dataframe)

    assert result.empty
    assert result.columns.tolist() == [
        "country",
        "units_sold",
        "gross_revenue",
        "invoice_count",
        "customer_count",
        "average_order_value",
        "revenue_share",
    ]
    assert str(result["country"].dtype) == "string"
    assert str(result["units_sold"].dtype) == "int64"
    assert str(result["revenue_share"].dtype) == "float64"


def test_country_performance_empty_after_country_filter_has_stable_schema() -> None:
    dataframe = _transactions()
    dataframe["country"] = pd.NA

    result = aggregate_country_performance(dataframe)

    assert result.empty
    assert result.columns.tolist()[0] == "country"
    assert str(result["gross_revenue"].dtype) == "float64"


@pytest.mark.parametrize(
    "dataframe",
    [
        pd.DataFrame({"invoice_no": ["1"]}),
        _transactions().assign(quantity=[1, 1, 1, 1, 1]).drop(columns="country"),
        _transactions().assign(unit_price=[1.0, 1.0, -1.0, 1.0, 1.0]),
        _transactions().assign(invoice_no=["", "1", "2", "3", "4"]),
    ],
)
def test_country_performance_rejects_invalid_transactions(dataframe: pd.DataFrame) -> None:
    with pytest.raises(DataContractError):
        aggregate_country_performance(dataframe)


def test_country_performance_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        aggregate_country_performance([{"country": "France"}])  # type: ignore[arg-type]


def test_country_performance_is_deterministic_and_does_not_modify_input() -> None:
    dataframe = _transactions()
    original = dataframe.copy(deep=True)

    first = aggregate_country_performance(dataframe)
    second = aggregate_country_performance(dataframe)

    pd.testing.assert_frame_equal(first, second)
    pd.testing.assert_frame_equal(dataframe, original)
