from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.banking_metrics import (
    BankCampaignSummary,
    aggregate_campaign_by_segment,
    summarize_bank_campaign,
)
from marketmind.errors import DataContractError


def _campaigns() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "age": [58, 44, 35, 29],
            "job": ["management", "technician", "management", "blue-collar"],
            "marital": ["married", "single", "married", "single"],
            "education": ["tertiary", "secondary", "tertiary", "primary"],
            "default": ["no"] * 4,
            "balance": [100, -20, 500, 0],
            "housing": ["yes", "no", "yes", "no"],
            "loan": ["no", "yes", "no", "no"],
            "contact": ["cellular", "telephone", "cellular", "unknown"],
            "day": [5, 10, 15, 20],
            "month": ["may", "jun", "may", "jul"],
            "duration": [100, 200, 300, 50],
            "campaign": [1, 2, 2, 1],
            "pdays": [-1, 12, -1, 30],
            "previous": [0, 1, 0, 2],
            "poutcome": ["unknown", "failure", "unknown", "success"],
            "subscribed": [True, False, True, False],
        }
    )


def test_bank_campaign_summary_calculates_overall_conversion_and_duration() -> None:
    result = summarize_bank_campaign(_campaigns())

    assert result == BankCampaignSummary(
        contact_count=4,
        subscriptions=2,
        conversion_rate=0.5,
        average_call_duration=162.5,
        median_call_duration=150.0,
        average_campaign_contacts=1.5,
    )


def test_campaign_segment_aggregation_is_deterministic_and_counts_contacts() -> None:
    result = aggregate_campaign_by_segment(_campaigns(), dimension="job")

    assert result["segment"].tolist() == ["management", "blue-collar", "technician"]
    assert result["contact_count"].tolist() == [2, 1, 1]
    assert result["subscriptions"].tolist() == [2, 0, 0]
    assert result["conversion_rate"].tolist() == [1.0, 0.0, 0.0]
    assert result["average_call_duration"].tolist() == [200.0, 50.0, 200.0]


def test_campaign_segment_aggregation_supports_allowlisted_dimensions() -> None:
    result = aggregate_campaign_by_segment(_campaigns(), dimension="month")

    assert set(result["segment"]) == {"may", "jun", "jul"}


def test_campaign_segment_aggregation_rejects_unknown_dimension() -> None:
    with pytest.raises(DataContractError, match="dimension must be one of"):
        aggregate_campaign_by_segment(_campaigns(), dimension="balance")


def test_bank_campaign_empty_input_returns_zero_summary_and_stable_segment_schema() -> None:
    empty = _campaigns().iloc[0:0].copy()

    summary = summarize_bank_campaign(empty)
    segments = aggregate_campaign_by_segment(empty)

    assert summary == BankCampaignSummary(0, 0, 0.0, 0.0, 0.0, 0.0)
    assert segments.empty
    assert list(segments.columns) == [
        "segment",
        "contact_count",
        "subscriptions",
        "conversion_rate",
        "average_call_duration",
    ]


def test_bank_campaign_metrics_require_prepared_boolean_target() -> None:
    dataframe = _campaigns().assign(subscribed=["yes", "no", "yes", "no"])

    with pytest.raises(DataContractError, match="must be boolean"):
        summarize_bank_campaign(dataframe)


def test_bank_campaign_metrics_are_read_only() -> None:
    dataframe = _campaigns()
    original = dataframe.copy(deep=True)

    first = aggregate_campaign_by_segment(dataframe)
    second = aggregate_campaign_by_segment(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
