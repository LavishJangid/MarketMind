from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_cohorts import (
    build_cohort_retention_matrix,
    calculate_customer_cohort_retention,
)


def _sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": ["A", "B", "C", "D", "E", "F", "G"],
            "stock_code": ["P1"] * 7,
            "quantity": [1] * 7,
            "invoice_date": pd.to_datetime(
                [
                    "2024-01-05",
                    "2024-01-15",
                    "2024-03-10",
                    "2024-01-20",
                    "2024-02-05",
                    "2024-02-15",
                    "2024-03-18",
                ]
            ),
            "unit_price": [10.0] * 7,
            "customer_id": [1, 1, 1, 2, 2, 3, pd.NA],
        }
    )


def test_cohort_retention_calculates_cohorts_and_monthly_activity() -> None:
    result = calculate_customer_cohort_retention(_sales())

    january = result.loc[result["cohort_month"].eq(pd.Timestamp("2024-01-01"))]
    february = result.loc[result["cohort_month"].eq(pd.Timestamp("2024-02-01"))]

    assert january["cohort_index"].tolist() == [0, 1, 2]
    assert january["cohort_size"].tolist() == [2, 2, 2]
    assert january["active_customers"].tolist() == [2, 1, 1]
    assert january["retention_rate"].tolist() == [1.0, 0.5, 0.5]
    assert february["cohort_index"].tolist() == [0, 1]
    assert february["cohort_size"].tolist() == [1, 1]
    assert february["active_customers"].tolist() == [1, 0]
    assert february["retention_rate"].tolist() == [1.0, 0.0]


def test_cohort_retention_flags_partial_observation_month() -> None:
    result = calculate_customer_cohort_retention(_sales())

    march = result.loc[result["activity_month"].eq(pd.Timestamp("2024-03-01"))]
    assert march["is_partial_month"].all()
    assert not result.loc[
        result["activity_month"].eq(pd.Timestamp("2024-02-01")), "is_partial_month"
    ].any()


def test_explicit_month_end_observation_marks_period_complete() -> None:
    result = calculate_customer_cohort_retention(_sales(), observation_end="2024-03-31")

    march = result.loc[result["activity_month"].eq(pd.Timestamp("2024-03-01"))]
    assert not march["is_partial_month"].any()


def test_cohort_retention_rejects_observation_end_before_latest_transaction() -> None:
    with pytest.raises(DataContractError, match="earlier"):
        calculate_customer_cohort_retention(_sales(), observation_end="2024-03-01")


def test_cohort_retention_rejects_invalid_observation_end() -> None:
    with pytest.raises(DataContractError, match="observation_end"):
        calculate_customer_cohort_retention(_sales(), observation_end="not-a-date")


def test_cohort_retention_requires_customer_id_column() -> None:
    with pytest.raises(DataContractError, match="customer_id"):
        calculate_customer_cohort_retention(_sales().drop(columns="customer_id"))


def test_cohort_retention_handles_year_boundary() -> None:
    dataframe = pd.DataFrame(
        {
            "invoice_no": ["A", "B"],
            "stock_code": ["P1", "P1"],
            "quantity": [1, 1],
            "invoice_date": pd.to_datetime(["2023-12-15", "2024-01-10"]),
            "unit_price": [10.0, 10.0],
            "customer_id": [9, 9],
        }
    )

    result = calculate_customer_cohort_retention(dataframe)

    assert result["cohort_month"].tolist() == [
        pd.Timestamp("2023-12-01"),
        pd.Timestamp("2023-12-01"),
    ]
    assert result["cohort_index"].tolist() == [0, 1]
    assert result["retention_rate"].tolist() == [1.0, 1.0]


def test_cohort_retention_matrix_has_nan_only_beyond_observed_cohort_window() -> None:
    result = build_cohort_retention_matrix(_sales())

    assert result.loc[pd.Timestamp("2024-01-01"), 0] == 1.0
    assert result.loc[pd.Timestamp("2024-01-01"), 1] == 0.5
    assert result.loc[pd.Timestamp("2024-01-01"), 2] == 0.5
    assert result.loc[pd.Timestamp("2024-02-01"), 0] == 1.0
    assert result.loc[pd.Timestamp("2024-02-01"), 1] == 0.0
    assert pd.isna(result.loc[pd.Timestamp("2024-02-01"), 2])


def test_empty_cohort_outputs_have_stable_shapes() -> None:
    empty = _sales().iloc[0:0]

    tidy = calculate_customer_cohort_retention(empty)
    matrix = build_cohort_retention_matrix(empty)

    assert list(tidy.columns) == [
        "cohort_month",
        "activity_month",
        "cohort_index",
        "cohort_size",
        "active_customers",
        "retention_rate",
        "is_partial_month",
    ]
    assert tidy.empty
    assert matrix.empty
    assert matrix.index.name == "cohort_month"
    assert matrix.columns.name == "cohort_index"


def test_cohort_retention_is_deterministic_and_read_only() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = calculate_customer_cohort_retention(dataframe)
    second = calculate_customer_cohort_retention(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)


def test_cohort_retention_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        calculate_customer_cohort_retention([])  # type: ignore[arg-type]
