from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.banking import prepare_bank_marketing
from marketmind.banking_history import aggregate_by_previous_contact_outcome
from marketmind.errors import DataContractError


def _prepared_history() -> pd.DataFrame:
    rows = 6
    raw = pd.DataFrame(
        {
            "age": [30] * rows,
            "job": ["admin."] * rows,
            "marital": ["single"] * rows,
            "education": ["tertiary"] * rows,
            "default": ["no"] * rows,
            "balance": [100] * rows,
            "housing": ["no"] * rows,
            "loan": ["no"] * rows,
            "contact": ["cellular"] * rows,
            "day": [1] * rows,
            "month": ["may"] * rows,
            "duration": [10] * rows,
            "campaign": [1, 2, 3, 4, 5, 6],
            "pdays": [-1, 10, 20, 30, 40, -1],
            "previous": [0, 1, 2, 3, 4, 0],
            "poutcome": ["unknown", "success", "failure", "other", "unknown", "success"],
            "y": ["no", "yes", "no", "yes", "no", "yes"],
        }
    )
    return prepare_bank_marketing(raw)


def test_previous_contact_analysis_groups_history_with_explicit_order() -> None:
    result = aggregate_by_previous_contact_outcome(_prepared_history())

    assert result["previous_contact_status"].tolist() == [
        "never_contacted",
        "previous_success",
        "previous_failure",
        "previous_other",
        "previous_unknown",
        "inconsistent_history",
    ]
    assert result["contact_count"].tolist() == [1, 1, 1, 1, 1, 1]
    assert result["subscriptions"].tolist() == [0, 1, 0, 1, 0, 1]
    assert result["conversion_rate"].tolist() == [0.0, 1.0, 0.0, 1.0, 0.0, 1.0]


def test_previous_contact_analysis_is_read_only_and_deterministic() -> None:
    dataframe = _prepared_history()
    original = dataframe.copy(deep=True)

    first = aggregate_by_previous_contact_outcome(dataframe)
    second = aggregate_by_previous_contact_outcome(dataframe)

    assert_frame_equal(first, second)
    assert_frame_equal(dataframe, original)


def test_previous_contact_analysis_has_stable_empty_result() -> None:
    result = aggregate_by_previous_contact_outcome(_prepared_history().iloc[0:0])

    assert result.empty
    assert result.columns.tolist() == [
        "previous_contact_status",
        "contact_count",
        "subscriptions",
        "conversion_rate",
        "average_campaign_contacts",
    ]
    assert str(result["contact_count"].dtype) == "int64"


def test_previous_contact_analysis_rejects_unprepared_data() -> None:
    with pytest.raises(DataContractError, match="missing required columns"):
        aggregate_by_previous_contact_outcome(pd.DataFrame({"previous": [0]}))
