from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.banking import prepare_bank_marketing
from marketmind.banking_segments import (
    aggregate_by_age_band,
    aggregate_by_balance_band,
)
from marketmind.errors import DataContractError


def _prepared() -> pd.DataFrame:
    raw = pd.DataFrame(
        {
            "age": [18, 24, 25, 35, 65, 75],
            "job": ["admin.", "technician", "management", "blue-collar", "retired", "services"],
            "marital": ["single", "married", "single", "married", "married", "single"],
            "education": ["secondary", "tertiary", "primary", "secondary", "primary", "tertiary"],
            "default": ["no"] * 6,
            "balance": [-50, 0, 999, 1000, 4999, 5000],
            "housing": ["no"] * 6,
            "loan": ["no"] * 6,
            "contact": ["cellular"] * 6,
            "day": [1] * 6,
            "month": ["may"] * 6,
            "duration": [100] * 6,
            "campaign": [1] * 6,
            "pdays": [-1, -1, 2, 3, 4, 5],
            "previous": [0, 0, 1, 1, 2, 2],
            "poutcome": ["unknown", "unknown", "success", "failure", "other", "success"],
            "y": ["no", "yes", "no", "yes", "no", "yes"],
        }
    )
    return prepare_bank_marketing(raw)


def test_age_bands_use_expected_left_closed_boundaries() -> None:
    result = aggregate_by_age_band(_prepared())

    assert result["age_band"].tolist() == ["18–24", "25–34", "35–44", "65+"]
    assert result["contact_count"].tolist() == [2, 1, 1, 2]


def test_balance_bands_keep_negative_zero_and_positive_ranges_distinct() -> None:
    result = aggregate_by_balance_band(_prepared())

    assert result["balance_band"].tolist() == [
        "Negative",
        "Zero",
        "1–999",
        "1,000–4,999",
        "5,000+",
    ]
    assert result["contact_count"].tolist() == [1, 1, 1, 2, 1]


def test_age_and_balance_bands_accept_custom_non_overlapping_boundaries() -> None:
    result = aggregate_by_age_band(
        _prepared(),
        bins=(18, 30, 60, float("inf")),
        labels=("18–29", "30–59", "60+"),
    )

    assert result["age_band"].tolist() == ["18–29", "30–59", "60+"]


@pytest.mark.parametrize(
    ("bins", "labels"),
    [
        ((18, 25, 25), ("A", "B")),
        ((18, 25), ("A", "B")),
        ((18, float("nan")), ("A",)),
    ],
)
def test_age_bands_reject_invalid_boundaries(
    bins: tuple[float, ...],
    labels: tuple[str, ...],
) -> None:
    with pytest.raises(DataContractError, match="boundaries|one label"):
        aggregate_by_age_band(_prepared(), bins=bins, labels=labels)


def test_segment_bands_are_deterministic_and_do_not_mutate_input() -> None:
    dataframe = _prepared()
    original = dataframe.copy(deep=True)

    first = aggregate_by_balance_band(dataframe)
    second = aggregate_by_balance_band(dataframe)

    assert_frame_equal(first, second)
    assert_frame_equal(dataframe, original)
