from __future__ import annotations

import pytest

from marketmind.banking_calibration import evaluate_probability_calibration
from marketmind.errors import DataContractError


def test_probability_calibration_returns_brier_score_and_populated_bins() -> None:
    result = evaluate_probability_calibration(
        [True, False, True, False],
        [0.8, 0.2, 0.6, 0.4],
        n_bins=2,
    )

    assert result.sample_size == 4
    assert result.brier_score == pytest.approx(0.1)
    assert len(result.bins) == 2
    assert result.bins[0].lower_bound == 0.0
    assert result.bins[0].upper_bound == 0.5
    assert result.bins[0].sample_count == 2
    assert result.bins[0].mean_probability == pytest.approx(0.3)
    assert result.bins[0].observed_rate == 0.0
    assert result.bins[1].observed_rate == 1.0


def test_probability_calibration_omits_empty_bins_and_includes_probability_one() -> None:
    result = evaluate_probability_calibration(
        [False, True],
        [0.0, 1.0],
        n_bins=5,
    )

    assert len(result.bins) == 2
    assert result.bins[0].lower_bound == 0.0
    assert result.bins[-1].upper_bound == 1.0
    assert [item.sample_count for item in result.bins] == [1, 1]


@pytest.mark.parametrize("n_bins", [1, 21, 2.5, True, 0])
def test_probability_calibration_rejects_invalid_bin_count(n_bins: object) -> None:
    with pytest.raises(DataContractError, match="n_bins"):
        evaluate_probability_calibration([True], [0.5], n_bins)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("actual", "probabilities"),
    [
        ([], []),
        ([True], []),
        ([1], [0.5]),
        ([True], [1.01]),
        ([True], [float("nan")]),
        ([True], [False]),
    ],
)
def test_probability_calibration_rejects_invalid_data(
    actual: list[object],
    probabilities: list[object],
) -> None:
    with pytest.raises(DataContractError):
        evaluate_probability_calibration(
            actual, probabilities  # type: ignore[arg-type]
        )


def test_probability_calibration_is_deterministic_and_does_not_mutate_inputs() -> None:
    actual = [True, False, True]
    probabilities = [0.7, 0.3, 0.9]
    original_actual = actual.copy()
    original_probabilities = probabilities.copy()

    first = evaluate_probability_calibration(actual, probabilities)
    second = evaluate_probability_calibration(actual, probabilities)

    assert first == second
    assert actual == original_actual
    assert probabilities == original_probabilities
