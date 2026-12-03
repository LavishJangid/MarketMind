"""Probability calibration diagnostics for binary classification holdout outputs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from numbers import Real

from marketmind.errors import DataContractError


@dataclass(frozen=True, slots=True)
class CalibrationBin:
    """Observed calibration for one populated fixed-width probability interval."""

    lower_bound: float
    upper_bound: float
    sample_count: int
    mean_probability: float
    observed_rate: float


@dataclass(frozen=True, slots=True)
class ProbabilityCalibration:
    """Immutable holdout probability-calibration summary."""

    sample_size: int
    brier_score: float
    bins: tuple[CalibrationBin, ...]


def evaluate_probability_calibration(
    actual: Sequence[bool],
    probabilities: Sequence[Real],
    n_bins: int = 10,
) -> ProbabilityCalibration:
    """Calculate Brier score and populated equal-width probability bins.

    Bins are left-closed and right-open except the final bin, which includes 1.0.
    Empty bins are omitted rather than represented as zero observed conversion.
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
        isinstance(n_bins, bool)
        or not isinstance(n_bins, int)
        or not 2 <= n_bins <= 20
    ):
        raise DataContractError("n_bins must be an integer from 2 to 20")

    values: list[float] = []
    for value in probabilities:
        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not isfinite(float(value))
            or not 0 <= value <= 1
        ):
            raise DataContractError("probabilities must be finite numbers from 0 to 1")
        values.append(float(value))

    brier_score = sum(
        (probability - float(label)) ** 2
        for label, probability in zip(actual, values, strict=True)
    ) / len(actual)

    grouped: list[list[tuple[bool, float]]] = [[] for _ in range(n_bins)]
    for label, probability in zip(actual, values, strict=True):
        index = min(int(probability * n_bins), n_bins - 1)
        grouped[index].append((label, probability))

    bins = tuple(
        CalibrationBin(
            lower_bound=index / n_bins,
            upper_bound=(index + 1) / n_bins,
            sample_count=len(items),
            mean_probability=sum(probability for _, probability in items) / len(items),
            observed_rate=sum(label for label, _ in items) / len(items),
        )
        for index, items in enumerate(grouped)
        if items
    )
    return ProbabilityCalibration(
        sample_size=len(actual),
        brier_score=float(brier_score),
        bins=bins,
    )
