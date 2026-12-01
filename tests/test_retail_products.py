from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_products import aggregate_product_performance


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B", "C", "D", "E", "F"],
            "stock_code": ["P1", "P2", "P1", "P3", "P2", "P4", "P5"],
            "description": [
                "Widget",
                "Thing",
                "Widget",
                "Gadget",
                "Thing",
                "Tie",
                "Tie",
            ],
            "quantity": [2, 1, 3, 4, 2, 1, 1],
            "invoice_date": pd.to_datetime(
                [
                    "2024-01-01",
                    "2024-01-01",
                    "2024-01-02",
                    "2024-02-01",
                    "2024-02-02",
                    "2024-02-03",
                    "2024-02-04",
                ],
                format="mixed",
            ),
            "unit_price": [10.0, 5.0, 8.0, 2.5, 5.0, 10.0, 10.0],
        }
    )


def test_product_performance_aggregates_metrics_by_stock_code() -> None:
    result = aggregate_product_performance(_sales())

    assert result["stock_code"].tolist() == ["P1", "P2", "P3", "P4", "P5"]
    assert result.loc[0, "description"] == "Widget"
    assert result.loc[0, "units_sold"] == 5
    assert result.loc[0, "gross_revenue"] == 44.0
    assert result.loc[0, "invoice_count"] == 2
    assert result.loc[0, "average_selling_price"] == 8.8


def test_product_performance_uses_revenue_then_units_then_code_sorting() -> None:
    result = aggregate_product_performance(_sales())

    assert result["stock_code"].tolist()[-2:] == ["P4", "P5"]


def test_product_performance_resolves_description_ties_alphabetically() -> None:
    dataframe = _sales()
    dataframe.loc[2, "description"] = "Alternate Widget"

    result = aggregate_product_performance(dataframe)

    assert result.loc[result["stock_code"].eq("P1"), "description"].iloc[0] == (
        "Alternate Widget"
    )


def test_product_performance_handles_missing_descriptions_and_absent_column() -> None:
    dataframe = _sales()
    dataframe["description"] = pd.NA

    result = aggregate_product_performance(dataframe)

    assert result["description"].isna().all()
    without_description = aggregate_product_performance(dataframe.drop(columns="description"))
    assert without_description["description"].isna().all()


def test_product_performance_empty_input_has_stable_schema() -> None:
    result = aggregate_product_performance(_sales().iloc[0:0])

    assert list(result.columns) == [
        "stock_code",
        "description",
        "units_sold",
        "gross_revenue",
        "invoice_count",
        "average_selling_price",
    ]
    assert result.empty


@pytest.mark.parametrize(
    "dataframe",
    [
        _sales().drop(columns="stock_code"),
        _sales().assign(unit_price=[1, 1, 1, 1, 1, 1, 0]),
        _sales().assign(invoice_no=["A", None, "B", "C", "D", "E", "F"]),
    ],
)
def test_product_performance_rejects_invalid_transactions(dataframe: pd.DataFrame) -> None:
    with pytest.raises(DataContractError):
        aggregate_product_performance(dataframe)


def test_product_performance_is_deterministic_and_read_only() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = aggregate_product_performance(dataframe)
    second = aggregate_product_performance(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)


def test_product_performance_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        aggregate_product_performance([])  # type: ignore[arg-type]
