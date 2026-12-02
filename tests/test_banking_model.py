from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.banking_model import train_bank_logistic_regression
from marketmind.errors import DataContractError


def _bank_data(rows: int = 100) -> pd.DataFrame:
    index = np.arange(rows)
    return pd.DataFrame(
        {
            "age": 25 + index % 45,
            "job": np.where(index % 3 == 0, "admin.", "technician"),
            "marital": np.where(index % 2 == 0, "single", "married"),
            "education": np.where(index % 3 == 0, "tertiary", "secondary"),
            "default": np.where(index % 5 == 0, "yes", "no"),
            "balance": index * 17 - 300,
            "housing": np.where(index % 2 == 0, "yes", "no"),
            "loan": np.where(index % 4 == 0, "yes", "no"),
            "contact": np.where(index % 2 == 0, "cellular", "telephone"),
            "day": 1 + index % 28,
            "month": np.where(index % 2 == 0, "may", "jun"),
            "duration": index * 11,
            "campaign": 1 + index % 5,
            "pdays": np.where(index % 3 == 0, -1, index % 30),
            "previous": index % 4,
            "poutcome": np.where(index % 2 == 0, "unknown", "failure"),
            "subscribed": index % 3 == 0,
        }
    )


def test_logistic_baseline_is_reproducible_and_reports_finite_metrics() -> None:
    dataframe = _bank_data()

    first = train_bank_logistic_regression(dataframe)
    second = train_bank_logistic_regression(dataframe)

    metric_names = (
        "accuracy",
        "precision",
        "recall",
        "f1",
        "roc_auc",
        "average_precision",
    )
    assert all(np.isfinite(getattr(first, name)) for name in metric_names)
    assert [getattr(first, name) for name in metric_names] == [
        getattr(second, name) for name in metric_names
    ]
    assert first.confusion_matrix == second.confusion_matrix
    assert first.train_size == 80
    assert first.test_size == 20
    assert sum(map(sum, first.confusion_matrix)) == first.test_size


def test_logistic_baseline_excludes_duration_from_every_predictor_stage() -> None:
    result = train_bank_logistic_regression(_bank_data())

    assert "duration" not in result.feature_columns
    assert result.excluded_features == ("duration",)
    fitted_transformer = result.pipeline.named_steps["preprocessing"]
    assert "duration" not in fitted_transformer.feature_names_in_


def test_logistic_baseline_uses_fixed_negative_positive_confusion_labels() -> None:
    result = train_bank_logistic_regression(_bank_data())

    assert len(result.confusion_matrix) == 2
    assert all(len(row) == 2 for row in result.confusion_matrix)
    assert all(isinstance(value, int) for row in result.confusion_matrix for value in row)


def test_logistic_baseline_ignores_unseen_categories_at_prediction_time() -> None:
    result = train_bank_logistic_regression(_bank_data())
    unseen = _bank_data(1).copy()
    unseen.loc[0, "job"] = "previously-unseen-job"

    prediction = result.pipeline.predict(unseen.loc[:, list(result.feature_columns)])

    assert prediction.shape == (1,)


def test_logistic_baseline_does_not_mutate_input() -> None:
    dataframe = _bank_data()
    original = dataframe.copy(deep=True)

    train_bank_logistic_regression(dataframe)

    assert_frame_equal(dataframe, original)


@pytest.mark.parametrize(
    ("test_size", "random_state"),
    [
        (0, 42),
        (1.0, 42),
        (float("nan"), 42),
        (True, 42),
        (0.2, -1),
        (0.2, True),
        (0.2, 42.5),
    ],
)
def test_logistic_baseline_rejects_invalid_split_options(
    test_size: float | int, random_state: int
) -> None:
    with pytest.raises(DataContractError):
        train_bank_logistic_regression(
            _bank_data(),
            test_size=test_size,
            random_state=random_state,
        )


def test_logistic_baseline_rejects_too_small_class_counts() -> None:
    dataframe = _bank_data(10)
    dataframe["subscribed"] = [True] * 9 + [False]

    with pytest.raises(DataContractError, match="at least two examples"):
        train_bank_logistic_regression(dataframe)


def test_logistic_baseline_rejects_single_class_target() -> None:
    dataframe = _bank_data()
    dataframe["subscribed"] = True

    with pytest.raises(DataContractError, match="at least two examples"):
        train_bank_logistic_regression(dataframe)


def test_logistic_baseline_rejects_missing_columns_and_null_predictors() -> None:
    with pytest.raises(DataContractError, match="missing required columns"):
        train_bank_logistic_regression(_bank_data().drop(columns="balance"))

    dataframe = _bank_data()
    dataframe.loc[0, "job"] = None
    with pytest.raises(DataContractError, match="non-null strings"):
        train_bank_logistic_regression(dataframe)


def test_logistic_baseline_rejects_non_boolean_target_and_non_numeric_feature() -> None:
    dataframe = _bank_data()
    dataframe["subscribed"] = dataframe["subscribed"].astype("int64")
    with pytest.raises(DataContractError, match="must be boolean"):
        train_bank_logistic_regression(dataframe)

    dataframe = _bank_data()
    dataframe["age"] = "unknown"
    with pytest.raises(DataContractError, match="must be numeric"):
        train_bank_logistic_regression(dataframe)


def test_logistic_baseline_rejects_invalid_duration_even_though_it_is_excluded() -> None:
    dataframe = _bank_data()
    dataframe.loc[0, "duration"] = -1

    with pytest.raises(DataContractError, match="duration cannot be negative"):
        train_bank_logistic_regression(dataframe)
