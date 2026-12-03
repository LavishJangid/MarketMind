"""Decision-threshold metrics for binary classification holdout predictions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from numbers import Real

from marketmind.errors import DataContractError


@dataclass(frozen=True, slots=True)
class ThresholdEvaluation:
    """Immutable confusion-matrix and classification metrics at one threshold."""

    threshold: float
    sample_size: int
    true_positive: int
    false_positive: int
    true_negative: int
    false_negative: int
    precision: float
    recall: float
    specificity: float
    f1: float

    @property
    def confusion_matrix(self) -> tuple[tuple[int, int], tuple[int, int]]:
        """Return rows as actual [negative, positive] and columns as predicted."""
        return (
            (self.true_negative, self.false_positive),
            (self.false_negative, self.true_positive),
        )


def evaluate_classification_threshold(
    actual: Sequence[bool],
    probabilities: Sequence[Real],
    threshold: Real = 0.5,
) -> ThresholdEvaluation:
    """Evaluate binary predictions at a probability threshold in [0, 1].

    Probabilities equal to the threshold are classified as positive. Metrics
    with a zero denominator are returned as 0.0. Inputs are never mutated.
    """
    if not isinstance(actual, Sequence) or isinstance(actual, (str, bytes)):
        raise DataContractError("actual must be a sequence of boolean labels")
    if not isinstance(probabilities, Sequence) or isinstance(probabilities, (str, bytes)):
        raise DataContractError("probabilities must be a sequence of numeric values")
    if len(actual) == 0 or len(actual) != len(probabilities):
        raise DataContractError("actual and probabilities must have the same non-zero length")
    if any(type(value) is not bool for value in actual):
        raise DataContractError("actual values must be booleans")
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, Real)
        or not isfinite(float(threshold))
        or not 0 <= threshold <= 1
    ):
        raise DataContractError("threshold must be a finite number from 0 to 1")

    normalized_probabilities: list[float] = []
    for value in probabilities:
        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not isfinite(float(value))
            or not 0 <= value <= 1
        ):
            raise DataContractError("probabilities must be finite numeric values from 0 to 1")
        normalized_probabilities.append(float(value))

    predicted = [value >= float(threshold) for value in normalized_probabilities]
    true_positive = sum(expected and observed for expected, observed in zip(actual, predicted, strict=True))
    false_positive = sum((not expected) and observed for expected, observed in zip(actual, predicted, strict=True))
    true_negative = sum((not expected) and (not observed) for expected, observed in zip(actual, predicted, strict=True))
    false_negative = sum(expected and (not observed) for expected, observed in zip(actual, predicted, strict=True))

    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    specificity = true_negative / (true_negative + false_positive) if true_negative + false_positive else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return ThresholdEvaluation(
        threshold=float(threshold),
        sample_size=len(actual),
        true_positive=int(true_positive),
        false_positive=int(false_positive),
        true_negative=int(true_negative),
        false_negative=int(false_negative),
        precision=float(precision),
        recall=float(recall),
        specificity=float(specificity),
        f1=float(f1),
    )
