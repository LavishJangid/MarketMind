from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.banking import prepare_bank_marketing
from marketmind.banking_model import train_bank_marketing_baseline
from marketmind.errors import DataContractError


def _prepared_campaigns(rows: int = 60) -> pd.DataFrame:
    jobs = ["admin.", "technician", "management", "blue-collar"]
    marital = ["married", "single", "divorced"]
    education = ["primary", "secondary", "tertiary"]
    contacts = ["cellular", "telephone", "unknown"]
    months = ["jan", "may", "sep", "nov"]
    outcomes = ["unknown", "failure", "success", "other"]
    raw = pd.DataFrame(
        {
            "age": [20 + index % 50 for index in range(rows)],
            "job": [jobs[index % len(jobs)] for index in range(rows)],
            "marital": [marital[index % len(marital)] for index in range(rows)],
            "education": [education[index % len(education)] for index in range(rows)],
            "default": ["no" if index % 5 else "yes" for index in range(rows)],
            "balance": [index * 10 - 100 for index in range(rows)],
            "housing": ["yes" if index % 3 else "no" for index in range(rows)],
            "loan": ["yes" if index % 4 else "no" for index in range(rows)],
            "contact": [contacts[index % len(contacts)] for index in range(rows)],
            "day": [index % 28 + 1 for index in range(rows)],
            "month": [months[index % len(months)] for index in range(rows)],
            "duration": [30 + index * 3 for index in range(rows)],
            "campaign": [index % 4 + 1 for index in range(rows)],
            "pdays": [-1 if index % 2 else index for index in range(rows)],
            "previous": [index % 3 for index in range(rows)],
            "poutcome": [outcomes[index % len(outcomes)] for index in range(rows)],
            "y": ["yes" if index % 2 == 0 else "no" for index in range(rows)],
        }
    )
    return prepare_bank_marketing(raw)


def test_bank_marketing_baseline_returns_stratified_holdout_metrics() -> None:
    result = train_bank_marketing_baseline(_prepared_campaigns())

    assert result.train_size == 48
    assert result.test_size == 12
    assert result.holdout_positive_rate == 0.5
    assert len(result.holdout_actual) == result.test_size
    assert len(result.holdout_probabilities) == result.test_size
    assert set(result.holdout_actual) == {False, True}
    assert all(0.0 <= value <= 1.0 for value in result.holdout_probabilities)
    assert len(result.confusion_matrix) == 2
    assert all(len(row) == 2 for row in result.confusion_matrix)
    for metric in (
        result.metrics.accuracy,
        result.metrics.precision,
        result.metrics.recall,
        result.metrics.f1,
        result.metrics.roc_auc,
        result.metrics.average_precision,
    ):
        assert 0.0 <= metric <= 1.0


def test_bank_marketing_baseline_excludes_post_contact_duration_feature() -> None:
    result = train_bank_marketing_baseline(_prepared_campaigns())

    assert "duration" not in result.feature_columns
    assert result.excluded_features == ("duration",)
    assert "duration" not in result.pipeline.feature_names_in_.tolist()


def test_bank_marketing_baseline_is_reproducible_and_does_not_mutate_input() -> None:
    dataframe = _prepared_campaigns()
    original = dataframe.copy(deep=True)

    first = train_bank_marketing_baseline(dataframe)
    second = train_bank_marketing_baseline(dataframe)

    assert_frame_equal(dataframe, original)
    assert first.metrics == second.metrics
    assert first.confusion_matrix == second.confusion_matrix
    assert first.feature_columns == second.feature_columns


@pytest.mark.parametrize("test_size", [0, -0.1, 0.6, float("inf"), float("nan"), True])
def test_bank_marketing_baseline_rejects_invalid_test_size(test_size) -> None:
    with pytest.raises(DataContractError, match="test_size"):
        train_bank_marketing_baseline(_prepared_campaigns(), test_size=test_size)


@pytest.mark.parametrize("random_state", [-1, True, "42"])
def test_bank_marketing_baseline_rejects_invalid_random_state(random_state) -> None:
    with pytest.raises(DataContractError, match="random_state"):
        train_bank_marketing_baseline(
            _prepared_campaigns(), random_state=random_state
        )


def test_bank_marketing_baseline_rejects_single_class_and_insufficient_rows() -> None:
    single_class = _prepared_campaigns().assign(subscribed=False)
    too_small = _prepared_campaigns(rows=3)

    with pytest.raises(DataContractError, match="two rows from each target class"):
        train_bank_marketing_baseline(single_class)
    with pytest.raises(DataContractError, match="two rows from each target class"):
        train_bank_marketing_baseline(too_small)


def test_bank_marketing_baseline_rejects_unprepared_schema() -> None:
    with pytest.raises(DataContractError, match="missing required columns"):
        train_bank_marketing_baseline(pd.DataFrame({"age": [30]}))


def test_bank_marketing_baseline_exposes_deterministic_training_feature_effects() -> None:
    dataframe = _prepared_campaigns()
    original = dataframe.copy(deep=True)

    first = train_bank_marketing_baseline(dataframe)
    second = train_bank_marketing_baseline(dataframe)

    assert first.feature_effects == second.feature_effects
    assert len(first.feature_effects) > 0
    assert [item.rank for item in first.feature_effects] == list(
        range(1, len(first.feature_effects) + 1)
    )
    assert [item.absolute_coefficient for item in first.feature_effects] == sorted(
        (item.absolute_coefficient for item in first.feature_effects), reverse=True
    )
    assert all(
        item.direction in {"positive", "negative", "neutral"}
        for item in first.feature_effects
    )
    assert all(item.feature != "duration" for item in first.feature_effects)
    assert_frame_equal(dataframe, original)
