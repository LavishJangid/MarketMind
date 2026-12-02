from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.retail_repeat import (
    RepeatPurchaseSummary,
    aggregate_customer_purchase_frequency,
    summarize_repeat_purchase_behavior,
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


def test_purchase_frequency_counts_distinct_invoices_per_identified_customer() -> None:
    result = aggregate_customer_purchase_frequency(_sales())

    assert result["invoice_frequency"].tolist() == [1, 2]
    assert result["customer_count"].tolist() == [2, 1]
    assert result["customer_share"].tolist() == pytest.approx([2 / 3, 1 / 3])


def test_repeat_purchase_summary_uses_identified_customers_only() -> None:
    result = summarize_repeat_purchase_behavior(_sales())

    assert result == RepeatPurchaseSummary(
        identified_customer_count=3,
        one_time_customer_count=2,
        repeat_customer_count=1,
        repeat_customer_rate=1 / 3,
        average_invoices_per_customer=4 / 3,
        repeat_customer_revenue=35.0,
        repeat_revenue_share=35 / 85,
    )


def test_repeat_purchase_empty_or_unidentified_data_has_zero_summary() -> None:
    empty = _sales().iloc[0:0]
    anonymous = _sales().assign(customer_id=pd.NA)

    assert aggregate_customer_purchase_frequency(empty).empty
    assert aggregate_customer_purchase_frequency(anonymous).empty
    assert summarize_repeat_purchase_behavior(empty) == RepeatPurchaseSummary(
        0, 0, 0, 0.0, 0.0, 0.0, 0.0
    )
    assert summarize_repeat_purchase_behavior(anonymous) == RepeatPurchaseSummary(
        0, 0, 0, 0.0, 0.0, 0.0, 0.0
    )


def test_repeat_purchase_requires_customer_id_column() -> None:
    with pytest.raises(DataContractError, match="customer_id"):
        summarize_repeat_purchase_behavior(_sales().drop(columns="customer_id"))


def test_repeat_purchase_is_deterministic_and_does_not_mutate_input() -> None:
    dataframe = _sales()
    original = dataframe.copy(deep=True)

    first = aggregate_customer_purchase_frequency(dataframe)
    second = aggregate_customer_purchase_frequency(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
