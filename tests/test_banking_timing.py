from __future__ import annotations

import pandas as pd
import pytest

from marketmind.banking import prepare_bank_marketing
from marketmind.banking_timing import (
    aggregate_campaign_by_day,
    aggregate_campaign_by_month,
)
from marketmind.errors import DataContractError


def _campaigns() -> pd.DataFrame:
    return prepare_bank_marketing(
        pd.DataFrame(
            {
                "age": [25, 35, 45, 55],
                "job": ["admin.", "technician", "management", "blue-collar"],
                "marital": ["single", "married", "single", "married"],
                "education": ["secondary", "tertiary", "primary", "secondary"],
                "default": ["no"] * 4,
                "balance": [10, 20, 30, 40],
                "housing": ["no"] * 4,
                "loan": ["no"] * 4,
                "contact": ["cellular"] * 4,
                "day": [10, 2, 25, 10],
                "month": ["dec", "jan", "may", "jan"],
                "duration": [100, 200, 300, 400],
                "campaign": [1, 1, 2, 2],
                "pdays": [-1, -1, 5, 10],
                "previous": [0, 0, 1, 2],
                "poutcome": ["unknown", "unknown", "success", "failure"],
                "y": ["no", "yes", "yes", "no"],
            }
        )
    )


def test_month_aggregation_uses_calendar_order_and_observed_months_only() -> None:
    result = aggregate_campaign_by_month(_campaigns())

    assert result["month"].tolist() == ["jan", "may", "dec"]
    assert result["contact_count"].tolist() == [2, 1, 1]
    assert result["subscriptions"].tolist() == [1, 1, 0]
    assert result["conversion_rate"].tolist() == [0.5, 1.0, 0.0]


def test_day_aggregation_uses_numeric_order() -> None:
    result = aggregate_campaign_by_day(_campaigns())

    assert result["day_of_month"].tolist() == [2, 10, 25]
    assert result["contact_count"].tolist() == [1, 2, 1]
    assert result["subscriptions"].tolist() == [1, 0, 1]


def test_timing_aggregations_have_stable_empty_results() -> None:
    empty = _campaigns().iloc[0:0]

    assert aggregate_campaign_by_month(empty).empty
    assert aggregate_campaign_by_day(empty).empty
    assert aggregate_campaign_by_month(empty)["contact_count"].dtype == "int64"
    assert aggregate_campaign_by_day(empty)["day_of_month"].dtype == "int64"


def test_day_aggregation_rejects_out_of_range_values() -> None:
    invalid = _campaigns().copy()
    invalid.loc[0, "day"] = 32

    with pytest.raises(DataContractError, match="day values"):
        aggregate_campaign_by_day(invalid)


def test_month_aggregation_rejects_unknown_month() -> None:
    invalid = _campaigns().copy()
    invalid.loc[0, "month"] = "foo"

    with pytest.raises(DataContractError, match="unsupported values"):
        aggregate_campaign_by_month(invalid)
