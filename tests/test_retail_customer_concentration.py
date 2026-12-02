from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_customer_concentration import (
    calculate_customer_revenue_concentration,
)


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B", "C", "D", "E"],
            "stock_code": ["P1", "P2", "P1", "P3", "P4", "P5"],
            "quantity": [2, 1, 1, 3, 2, 1],
            "invoice_date": pd.to_datetime(
                [
                    "2024-01-01",
                    "2024-01-01",
                    "2024-01-02",
                    "2024-01-03",
                    "2024-01-04",
                    "2024-01-05",
                ]
            ),
            "unit_price": [10.0, 5.0, 10.0, 10.0, 10.0, 50.0],
            "customer_id": [1, 1, 1, 2, 3, pd.NA],
        }
    )


def test_customer_revenue_concentration_ranks_identified_customers() -> None:
    result = calculate_customer_revenue_concentration(_sales())

    assert result["customer_id"].tolist() == [1, 2, 3]
    assert result["customer_rank"].tolist() == [1, 2, 3]
    assert result["monetary_value"].tolist() == [35.0, 30.0, 20.0]
    assert result["revenue_share"].tolist() == pytest.approx(
        [35 / 85, 30 / 85, 20 / 85]
    )
    assert result["cumulative_revenue_share"].tolist() == pytest.approx(
        [35 / 85, 65 / 85, 1.0]
    )
    assert result["cumulative_customer_share"].tolist() == [1 / 3, 2 / 3, 1.0]
    assert result["is_in_top_group"].tolist() == [True, False, False]


def test_customer_revenue_concentration_uses_ceiling_for_top_group_size() -> None:
    result = calculate_customer_revenue_concentration(
        _sales(), top_customer_fraction=0.34
    )

    assert result["is_in_top_group"].tolist() == [True, True, False]


def test_customer_revenue_concentration_supports_full_customer_group() -> None:
    result = calculate_customer_revenue_concentration(
        _sales(), top_customer_fraction=1.0
    )

    assert result["is_in_top_group"].all()


def test_customer_revenue_concentration_empty_and_anonymous_data_are_stable() -> None:
    empty = calculate_customer_revenue_concentration(_sales().iloc[0:0])
    anonymous = calculate_customer_revenue_concentration(
        _sales().assign(customer_id=pd.NA)
    )

    assert empty.empty
    assert anonymous.empty
    assert list(empty.columns) == [
        "customer_rank",
        "customer_id",
        "monetary_value",
        "revenue_share",
        "cumulative_revenue_share",
        "cumulative_customer_share",
        "is_in_top_group",
    ]
    assert str(empty["customer_id"].dtype) == "Int64"


@pytest.mark.parametrize(
    "fraction",
    [0, -0.1, 1.1, float("inf"), float("nan"), True, "0.1", None],
)
def test_customer_revenue_concentration_rejects_invalid_fraction(fraction) -> None:
    with pytest.raises(DataContractError, match="top_customer_fraction"):
        calculate_customer_revenue_concentration(
            _sales(), top_customer_fraction=fraction
        )


def test_customer_revenue_concentration_is_deterministic_and_read_only() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = calculate_customer_revenue_concentration(dataframe)
    second = calculate_customer_revenue_concentration(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
