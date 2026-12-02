from __future__ import annotations

import pandas as pd
from pandas.testing import assert_frame_equal

from marketmind.banking_frequency import aggregate_conversion_by_campaign_contacts


def _campaigns() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "duration": [100, 200, 300, 50],
            "campaign": [1, 2, 2, 1],
            "subscribed": [True, False, True, False],
            "job": ["management", "technician", "management", "blue-collar"],
            "marital": ["married", "single", "married", "single"],
            "education": ["tertiary", "secondary", "tertiary", "primary"],
            "contact": ["cellular", "telephone", "cellular", "unknown"],
            "month": ["may", "jun", "may", "jul"],
            "poutcome": ["unknown", "failure", "unknown", "success"],
            "default": ["no"] * 4,
            "housing": ["yes", "no", "yes", "no"],
            "loan": ["no", "yes", "no", "no"],
        }
    )


def test_campaign_contact_frequency_uses_exact_sorted_counts() -> None:
    result = aggregate_conversion_by_campaign_contacts(_campaigns())

    assert result["campaign_contacts"].tolist() == [1, 2]
    assert result["contact_count"].tolist() == [2, 2]
    assert result["subscriptions"].tolist() == [1, 1]
    assert result["conversion_rate"].tolist() == [0.5, 0.5]
    assert result["average_call_duration"].tolist() == [75.0, 250.0]


def test_campaign_contact_frequency_empty_input_has_stable_schema() -> None:
    result = aggregate_conversion_by_campaign_contacts(_campaigns().iloc[0:0])

    assert result.empty
    assert list(result.columns) == [
        "campaign_contacts",
        "contact_count",
        "subscriptions",
        "conversion_rate",
        "average_call_duration",
    ]


def test_campaign_contact_frequency_does_not_mutate_input() -> None:
    dataframe = _campaigns()
    original = dataframe.copy(deep=True)

    first = aggregate_conversion_by_campaign_contacts(dataframe)
    second = aggregate_conversion_by_campaign_contacts(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
