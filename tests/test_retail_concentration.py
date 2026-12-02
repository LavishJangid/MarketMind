from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_concentration import calculate_product_revenue_concentration


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B"],
            "stock_code": ["P1", "P2", "P1"],
            "quantity": [2, 1, 3],
            "invoice_date": pd.to_datetime(
                ["2024-01-01", "2024-01-01", "2024-01-02"]
            ),
            "unit_price": [10.0, 5.0, 10.0],
            "description": ["Widget A", "Widget B", "Widget A"],
        }
    )


def test_revenue_concentration_calculates_ranked_cumulative_shares() -> None:
    result = calculate_product_revenue_concentration(_sales())

    assert result["product_rank"].tolist() == [1, 2]
    assert result["stock_code"].tolist() == ["P1", "P2"]
    assert result["gross_revenue"].tolist() == [50.0, 5.0]
    assert result["revenue_share"].tolist() == pytest.approx([50 / 55, 5 / 55])
    assert result["cumulative_revenue_share"].tolist() == pytest.approx(
        [50 / 55, 1.0]
    )
    assert result["cumulative_product_share"].tolist() == [0.5, 1.0]
    assert result["is_within_threshold"].tolist() == [True, False]


def test_revenue_concentration_includes_first_product_crossing_threshold() -> None:
    result = calculate_product_revenue_concentration(_sales(), revenue_threshold=0.95)

    assert result["is_within_threshold"].tolist() == [True, True]


def test_revenue_concentration_supports_full_revenue_threshold() -> None:
    result = calculate_product_revenue_concentration(_sales(), revenue_threshold=1.0)

    assert result["is_within_threshold"].all()


def test_revenue_concentration_empty_input_has_stable_schema() -> None:
    result = calculate_product_revenue_concentration(_sales().iloc[0:0])

    assert list(result.columns) == [
        "product_rank",
        "stock_code",
        "description",
        "gross_revenue",
        "revenue_share",
        "cumulative_revenue_share",
        "cumulative_product_share",
        "is_within_threshold",
    ]
    assert result.empty
    assert str(result["product_rank"].dtype) == "int64"
    assert str(result["is_within_threshold"].dtype) == "bool"


@pytest.mark.parametrize(
    "threshold",
    [0, -0.1, 1.1, float("inf"), float("nan"), True, "0.8", None],
)
def test_revenue_concentration_rejects_invalid_thresholds(threshold) -> None:
    with pytest.raises(DataContractError, match="revenue_threshold"):
        calculate_product_revenue_concentration(_sales(), revenue_threshold=threshold)


def test_revenue_concentration_is_deterministic_and_does_not_mutate_input() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = calculate_product_revenue_concentration(dataframe)
    second = calculate_product_revenue_concentration(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)


def test_revenue_concentration_rejects_invalid_retail_contract() -> None:
    with pytest.raises(DataContractError, match="missing"):
        calculate_product_revenue_concentration(pd.DataFrame({"order_id": [1]}))
