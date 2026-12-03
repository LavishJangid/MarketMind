from __future__ import annotations

import pytest

from marketmind.banking_threshold import evaluate_classification_threshold
from marketmind.errors import DataContractError


def test_threshold_evaluation_calculates_confusion_metrics() -> None:
    result = evaluate_classification_threshold(
        [True, True, False, False],
        [0.9, 0.4, 0.8, 0.1],
        threshold=0.5,
    )

    assert result.sample_size == 4
    assert result.confusion_matrix == ((1, 1), (1, 1))
    assert result.true_positive == 1
    assert result.false_positive == 1
    assert result.true_negative == 1
    assert result.false_negative == 1
    assert result.precision == 0.5
    assert result.recall == 0.5
    assert result.specificity == 0.5
    assert result.f1 == 0.5


def test_threshold_includes_probabilities_equal_to_threshold() -> None:
    result = evaluate_classification_threshold([True, False], [0.5, 0.5], 0.5)

    assert result.confusion_matrix == ((0, 1), (0, 1))


def test_threshold_handles_zero_division_and_endpoints() -> None:
    no_positive_predictions = evaluate_classification_threshold(
        [False, False], [0.2, 0.7], threshold=1.0
    )
    all_positive_predictions = evaluate_classification_threshold(
        [True, False], [0.0, 1.0], threshold=0.0
    )

    assert no_positive_predictions.precision == 0.0
    assert no_positive_predictions.recall == 0.0
    assert no_positive_predictions.f1 == 0.0
    assert all_positive_predictions.confusion_matrix == ((0, 1), (0, 1))


@pytest.mark.parametrize("threshold", [-0.1, 1.1, float("nan"), float("inf"), True, "0.5"])
def test_threshold_rejects_invalid_threshold(threshold: object) -> None:
    with pytest.raises(DataContractError, match="threshold"):
        evaluate_classification_threshold([True], [0.5], threshold)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("actual", "probabilities"),
    [
        ([], []),
        ([True], []),
        ([1], [0.5]),
        ([True], [1.2]),
        ([True], [float("nan")]),
        ([True], [True]),
    ],
)
def test_threshold_rejects_invalid_labels_or_probabilities(
    actual: list[object],
    probabilities: list[object],
) -> None:
    with pytest.raises(DataContractError):
        evaluate_classification_threshold(
            actual, probabilities  # type: ignore[arg-type]
        )


def test_threshold_evaluation_does_not_mutate_inputs() -> None:
    actual = [True, False, True]
    probabilities = [0.8, 0.2, 0.6]
    original_actual = actual.copy()
    original_probabilities = probabilities.copy()

    evaluate_classification_threshold(actual, probabilities)

    assert actual == original_actual
    assert probabilities == original_probabilities
