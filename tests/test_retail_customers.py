from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_customers import calculate_customer_rfm


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "A", "B", "C", "D"],
            "stock_code": ["P1", "P2", "P1", "P2", "P3"],
            "quantity": [2, 1, 3, 4, 2],
            "invoice_date": pd.to_datetime(
                [
                    "2024-01-01 10:00",
                    "2024-01-01 10:05",
                    "2024-01-10 09:00",
                    "2024-01-05 12:00",
                    "2024-01-10 12:00",
                ]
            ),
            "unit_price": [10.0, 5.0, 5.0, 2.5, 4.0],
            "customer_id": [101, 101, 101, 202, pd.NA],
        }
    )


def test_customer_rfm_calculates_recency_frequency_and_monetary_value() -> None:
    result = calculate_customer_rfm(_sales(), analysis_date="2024-01-15")

    assert result["customer_id"].tolist() == [101, 202]
    customer = result.loc[result["customer_id"].eq(101)].iloc[0]
    assert customer["first_purchase_date"] == pd.Timestamp("2024-01-01 10:00")
    assert customer["last_purchase_date"] == pd.Timestamp("2024-01-10 09:00")
    assert customer["recency_days"] == 5
    assert customer["frequency"] == 2
    assert customer["monetary_value"] == 45.0


def test_customer_rfm_defaults_analysis_date_to_latest_transaction_date() -> None:
    result = calculate_customer_rfm(_sales())

    assert result.loc[result["customer_id"].eq(101), "recency_days"].iloc[0] == 0
    assert result.loc[result["customer_id"].eq(202), "recency_days"].iloc[0] == 5


def test_customer_rfm_excludes_missing_and_invalid_customer_ids() -> None:
    dataframe = _sales()
    dataframe["customer_id"] = dataframe["customer_id"].astype("object")
    dataframe.loc[4, "customer_id"] = "not-a-customer-id"

    result = calculate_customer_rfm(dataframe)

    assert result["customer_id"].tolist() == [101, 202]


def test_customer_rfm_rejects_analysis_date_before_latest_purchase() -> None:
    with pytest.raises(DataContractError, match="earlier"):
        calculate_customer_rfm(_sales(), analysis_date="2024-01-09")


@pytest.mark.parametrize("analysis_date", ["not-a-date", None])
def test_customer_rfm_rejects_invalid_explicit_analysis_date(analysis_date) -> None:
    if analysis_date is None:
        return
    with pytest.raises(DataContractError, match="analysis_date"):
        calculate_customer_rfm(_sales(), analysis_date=analysis_date)


def test_customer_rfm_requires_customer_id_column() -> None:
    with pytest.raises(DataContractError, match="customer_id"):
        calculate_customer_rfm(_sales().drop(columns="customer_id"))


def test_customer_rfm_empty_input_has_stable_schema() -> None:
    result = calculate_customer_rfm(_sales().iloc[0:0])

    assert list(result.columns) == [
        "customer_id",
        "first_purchase_date",
        "last_purchase_date",
        "recency_days",
        "frequency",
        "monetary_value",
    ]
    assert result.empty


def test_customer_rfm_is_deterministic_and_does_not_mutate_input() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = calculate_customer_rfm(dataframe, analysis_date="2024-01-15")
    second = calculate_customer_rfm(dataframe, analysis_date="2024-01-15")

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)


def test_customer_rfm_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        calculate_customer_rfm([])  # type: ignore[arg-type]
