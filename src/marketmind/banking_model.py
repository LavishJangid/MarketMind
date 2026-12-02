"""Leakage-aware logistic-regression baseline for Bank Marketing."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from marketmind.errors import DataContractError

_NUMERIC_FEATURES = (
    "age",
    "balance",
    "day",
    "campaign",
    "pdays",
    "previous",
)
_CATEGORICAL_FEATURES = (
    "job",
    "marital",
    "education",
    "default",
    "housing",
    "loan",
    "contact",
    "month",
    "poutcome",
)
_EXCLUDED_FEATURES = ("duration",)
_REQUIRED_COLUMNS = (
    *_NUMERIC_FEATURES,
    *_CATEGORICAL_FEATURES,
    *_EXCLUDED_FEATURES,
    "subscribed",
)
_FEATURE_COLUMNS = (*_NUMERIC_FEATURES, *_CATEGORICAL_FEATURES)


@dataclass(frozen=True, slots=True)
class BankLogisticRegressionResult:
    """Immutable summary of a fitted baseline and its held-out evaluation."""

    pipeline: Pipeline
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    average_precision: float
    confusion_matrix: tuple[tuple[int, int], tuple[int, int]]
    train_size: int
    test_size: int
    feature_columns: tuple[str, ...]
    excluded_features: tuple[str, ...]


def _validate_prepared_data(dataframe: pd.DataFrame) -> None:
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if not dataframe.columns.is_unique:
        raise DataContractError("Prepared Bank Marketing columns must be unique")

    missing = [column for column in _REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing:
        raise DataContractError(
            "Prepared Bank Marketing DataFrame is missing required columns: "
            + ", ".join(missing)
        )

    if not is_bool_dtype(dataframe["subscribed"].dtype):
        raise DataContractError("Prepared Bank Marketing subscribed column must be boolean")
    if dataframe["subscribed"].isna().any():
        raise DataContractError("Prepared Bank Marketing subscribed values cannot be null")

    for column in (*_NUMERIC_FEATURES, *_EXCLUDED_FEATURES):
        values = dataframe[column]
        if not is_numeric_dtype(values.dtype) or is_bool_dtype(values.dtype):
            raise DataContractError(
                f"Prepared Bank Marketing column {column!r} must be numeric"
            )
        if values.isna().any() or not values.map(isfinite).all():
            raise DataContractError(
                f"Prepared Bank Marketing column {column!r} must contain finite values"
            )
    if dataframe["duration"].lt(0).any():
        raise DataContractError("Prepared Bank Marketing duration cannot be negative")

    for column in _CATEGORICAL_FEATURES:
        values = dataframe[column]
        if values.isna().any() or not values.map(lambda value: isinstance(value, str)).all():
            raise DataContractError(
                f"Prepared Bank Marketing column {column!r} must contain non-null strings"
            )


def _validate_split_options(test_size: float | int, random_state: int) -> None:
    if isinstance(test_size, bool) or not isinstance(test_size, Real):
        raise DataContractError("test_size must be a finite float in (0, 1) or an integer")
    if isinstance(test_size, Integral):
        if test_size < 1:
            raise DataContractError("integer test_size must be at least 1")
    elif not isfinite(float(test_size)) or not 0 < float(test_size) < 1:
        raise DataContractError("float test_size must be finite and between 0 and 1")

    if isinstance(random_state, bool) or not isinstance(random_state, Integral):
        raise DataContractError("random_state must be a non-negative integer")
    if random_state < 0:
        raise DataContractError("random_state must be a non-negative integer")


def train_bank_logistic_regression(
    dataframe: pd.DataFrame,
    *,
    test_size: float | int = 0.2,
    random_state: int = 42,
) -> BankLogisticRegressionResult:
    """Fit and evaluate a stratified logistic-regression baseline.

    The post-contact ``duration`` field is validated but deliberately excluded
    from predictors to prevent target leakage in a pre-contact prediction task.
    """
    _validate_prepared_data(dataframe)
    _validate_split_options(test_size, random_state)

    target = dataframe["subscribed"]
    class_counts = target.value_counts()
    if len(dataframe) < 4 or len(class_counts) != 2 or class_counts.min() < 2:
        raise DataContractError(
            "Bank Marketing data must contain at least two examples of each target class"
        )

    features = dataframe.loc[:, list(_FEATURE_COLUMNS)]
    try:
        x_train, x_test, y_train, y_test = train_test_split(
            features,
            target,
            test_size=test_size,
            random_state=int(random_state),
            stratify=target,
        )
    except ValueError as exc:
        raise DataContractError(f"Unable to create a stratified train/test split: {exc}") from exc

    if y_train.nunique() != 2 or y_test.nunique() != 2:
        raise DataContractError("Both target classes must be present in train and test splits")

    preprocessing = ColumnTransformer(
        transformers=[
            ("numeric", StandardScaler(), list(_NUMERIC_FEATURES)),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                list(_CATEGORICAL_FEATURES),
            ),
        ],
        remainder="drop",
    )
    pipeline = Pipeline(
        steps=[
            ("preprocessing", preprocessing),
            (
                "classifier",
                LogisticRegression(max_iter=1000, random_state=int(random_state)),
            ),
        ]
    )
    pipeline.fit(x_train, y_train)

    predictions = pipeline.predict(x_test)
    probabilities = pipeline.predict_proba(x_test)[:, 1]
    matrix = confusion_matrix(y_test, predictions, labels=[False, True])
    metrics = (
        float(accuracy_score(y_test, predictions)),
        float(precision_score(y_test, predictions, zero_division=0)),
        float(recall_score(y_test, predictions, zero_division=0)),
        float(f1_score(y_test, predictions, zero_division=0)),
        float(roc_auc_score(y_test, probabilities)),
        float(average_precision_score(y_test, probabilities)),
    )
    if not all(isfinite(value) for value in metrics):
        raise DataContractError("Logistic-regression evaluation produced non-finite metrics")

    return BankLogisticRegressionResult(
        pipeline=pipeline,
        accuracy=metrics[0],
        precision=metrics[1],
        recall=metrics[2],
        f1=metrics[3],
        roc_auc=metrics[4],
        average_precision=metrics[5],
        confusion_matrix=(
            (int(matrix[0, 0]), int(matrix[0, 1])),
            (int(matrix[1, 0]), int(matrix[1, 1])),
        ),
        train_size=len(x_train),
        test_size=len(x_test),
        feature_columns=_FEATURE_COLUMNS,
        excluded_features=_EXCLUDED_FEATURES,
    )
