"""Reproducible logistic-regression baseline for bank subscription prediction."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from numbers import Real

import pandas as pd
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

from marketmind.banking_metrics import _validate_prepared_bank_data
from marketmind.errors import DataContractError

_NUMERIC_FEATURES = ("age", "balance", "day", "campaign", "pdays", "previous")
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


@dataclass(frozen=True, slots=True)
class BankMarketingModelMetrics:
    """Immutable binary-classification metrics for the holdout partition."""

    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    average_precision: float


@dataclass(frozen=True, slots=True)
class BankMarketingFeatureEffect:
    """One fitted logistic-regression coefficient, ranked by absolute magnitude."""

    rank: int
    feature: str
    coefficient: float
    absolute_coefficient: float
    direction: str


@dataclass(frozen=True, slots=True)
class BankMarketingBaselineResult:
    """Fitted baseline pipeline and immutable holdout evaluation details."""

    pipeline: Pipeline
    metrics: BankMarketingModelMetrics
    confusion_matrix: tuple[tuple[int, int], tuple[int, int]]
    train_size: int
    test_size: int
    holdout_actual: tuple[bool, ...]
    holdout_probabilities: tuple[float, ...]
    holdout_positive_rate: float
    feature_columns: tuple[str, ...]
    excluded_features: tuple[str, ...]
    feature_effects: tuple[BankMarketingFeatureEffect, ...]
    random_state: int


def _extract_feature_effects(pipeline: Pipeline) -> tuple[BankMarketingFeatureEffect, ...]:
    """Extract standardized numeric and one-hot categorical coefficients."""
    preprocessor = pipeline.named_steps["preprocessor"]
    classifier = pipeline.named_steps["classifier"]
    names = preprocessor.get_feature_names_out()
    coefficients = classifier.coef_[0]
    if len(names) != len(coefficients):
        raise DataContractError("Fitted model feature names do not match coefficient count")

    normalized = [
        (str(name).replace("numeric__", "").replace("categorical__", ""), float(value))
        for name, value in zip(names, coefficients, strict=True)
    ]
    normalized.sort(key=lambda item: (-abs(item[1]), item[0]))
    return tuple(
        BankMarketingFeatureEffect(
            rank=index,
            feature=name,
            coefficient=coefficient,
            absolute_coefficient=abs(coefficient),
            direction=(
                "positive" if coefficient > 0 else "negative" if coefficient < 0 else "neutral"
            ),
        )
        for index, (name, coefficient) in enumerate(normalized, start=1)
    )


def train_bank_marketing_baseline(
    dataframe: pd.DataFrame,
    test_size: float = 0.2,
    random_state: int = 42,
) -> BankMarketingBaselineResult:
    """Fit a stratified logistic-regression baseline without post-call leakage.

    The duration feature is deliberately excluded because it is only known
    after a campaign contact and would leak post-contact information into a
    model intended to score customers before the call.
    """
    _validate_prepared_bank_data(dataframe)
    if (
        isinstance(test_size, bool)
        or not isinstance(test_size, Real)
        or not isfinite(float(test_size))
        or not 0 < test_size <= 0.5
    ):
        raise DataContractError("test_size must be a finite number in (0, 0.5]")
    if (
        isinstance(random_state, bool)
        or not isinstance(random_state, int)
        or random_state < 0
    ):
        raise DataContractError("random_state must be a non-negative integer")

    target = dataframe["subscribed"].astype("bool")
    class_counts = target.value_counts()
    if len(class_counts) != 2 or class_counts.min() < 2:
        raise DataContractError(
            "Bank Marketing baseline requires at least two rows from each target class"
        )

    feature_columns = (*_NUMERIC_FEATURES, *_CATEGORICAL_FEATURES)
    features = dataframe.loc[:, list(feature_columns)].copy()
    if len(features) < 4:
        raise DataContractError("Bank Marketing baseline requires at least four rows")

    try:
        x_train, x_test, y_train, y_test = train_test_split(
            features,
            target,
            test_size=float(test_size),
            random_state=random_state,
            stratify=target,
        )
    except ValueError as exc:
        raise DataContractError(
            "Bank Marketing data is too small for a stratified train/test split"
        ) from exc

    preprocessor = ColumnTransformer(
        transformers=(
            ("numeric", StandardScaler(), list(_NUMERIC_FEATURES)),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                list(_CATEGORICAL_FEATURES),
            ),
        )
    )
    pipeline = Pipeline(
        steps=(
            ("preprocessor", preprocessor),
            ("classifier", LogisticRegression(max_iter=1000, random_state=random_state)),
        )
    )
    pipeline.fit(x_train, y_train)
    predictions = pipeline.predict(x_test)
    probabilities = pipeline.predict_proba(x_test)[:, 1]
    matrix = confusion_matrix(y_test, predictions, labels=[False, True])

    metrics = BankMarketingModelMetrics(
        accuracy=float(accuracy_score(y_test, predictions)),
        precision=float(precision_score(y_test, predictions, zero_division=0)),
        recall=float(recall_score(y_test, predictions, zero_division=0)),
        f1=float(f1_score(y_test, predictions, zero_division=0)),
        roc_auc=float(roc_auc_score(y_test, probabilities)),
        average_precision=float(average_precision_score(y_test, probabilities)),
    )
    return BankMarketingBaselineResult(
        pipeline=pipeline,
        metrics=metrics,
        confusion_matrix=tuple(tuple(int(value) for value in row) for row in matrix),
        train_size=len(x_train),
        test_size=len(x_test),
        holdout_actual=tuple(bool(value) for value in y_test.tolist()),
        holdout_probabilities=tuple(float(value) for value in probabilities),
        holdout_positive_rate=float(y_test.mean()),
        feature_columns=tuple(feature_columns),
        excluded_features=_EXCLUDED_FEATURES,
        feature_effects=_extract_feature_effects(pipeline),
        random_state=random_state,
    )
