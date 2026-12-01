from __future__ import annotations

from dataclasses import FrozenInstanceError

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.quality_rules import (
    ColumnQualityRule,
    QualityRuleViolation,
    QualityValidationResult,
    validate_dataframe_quality,
)


def test_quality_rules_report_null_uniqueness_and_range_violations() -> None:
    dataframe = pd.DataFrame(
        {
            "customer_id": [1, 1, 3, 4],
            "age": [17, 25, 81, None],
            "segment": ["a", None, "c", "d"],
        }
    )
    rules = {
        "customer_id": ColumnQualityRule(unique=True),
        "age": ColumnQualityRule(max_null_fraction=0.0, minimum=18, maximum=80),
        "segment": ColumnQualityRule(max_null_fraction=0.2),
    }

    result = validate_dataframe_quality(dataframe, rules)

    assert isinstance(result, QualityValidationResult)
    assert result.is_valid is False
    assert result.violations == (
        QualityRuleViolation("customer_id", "unique", 1, 0),
        QualityRuleViolation("age", "max_null_fraction", 0.25, 0.0),
        QualityRuleViolation("age", "minimum", 1, 18),
        QualityRuleViolation("age", "maximum", 1, 80),
        QualityRuleViolation("segment", "max_null_fraction", 0.25, 0.2),
    )


def test_quality_rules_pass_for_inclusive_bounds_and_null_threshold() -> None:
    dataframe = pd.DataFrame({"score": [0, 5, 10, None], "code": ["a", "b", None, "c"]})
    result = validate_dataframe_quality(
        dataframe,
        {
            "score": ColumnQualityRule(max_null_fraction=0.25, minimum=0, maximum=10),
            "code": ColumnQualityRule(max_null_fraction=0.25, unique=True),
        },
    )

    assert result.is_valid
    assert result.violations == ()


def test_uniqueness_ignores_nulls_and_counts_extra_repeated_values() -> None:
    result = validate_dataframe_quality(
        pd.DataFrame({"key": ["x", "x", "x", None, None]}),
        {"key": ColumnQualityRule(unique=True)},
    )

    assert result.violations == (
        QualityRuleViolation("key", "unique", 2, 0),
    )


def test_missing_rule_columns_are_reported() -> None:
    result = validate_dataframe_quality(
        pd.DataFrame({"present": [1]}),
        {"missing": ColumnQualityRule(unique=True)},
    )

    assert result.violations == (
        QualityRuleViolation("missing", "column_exists", "missing", "present"),
    )


def test_empty_dataframe_has_zero_null_fraction() -> None:
    result = validate_dataframe_quality(
        pd.DataFrame({"value": pd.Series(dtype="float64")}),
        {"value": ColumnQualityRule(max_null_fraction=0.0, minimum=0)},
    )

    assert result.is_valid


def test_range_rules_reject_non_numeric_and_boolean_columns() -> None:
    for dataframe in (
        pd.DataFrame({"value": ["1", "2"]}),
        pd.DataFrame({"value": [True, False]}),
    ):
        with pytest.raises(DataContractError, match="range rules require"):
            validate_dataframe_quality(
                dataframe, {"value": ColumnQualityRule(minimum=0)}
            )


@pytest.mark.parametrize(
    "rule",
    [
        ColumnQualityRule(max_null_fraction=-0.1),
        ColumnQualityRule(max_null_fraction=1.1),
        ColumnQualityRule(max_null_fraction=float("nan")),
        ColumnQualityRule(max_null_fraction=True),
        ColumnQualityRule(unique=1),  # type: ignore[arg-type]
        ColumnQualityRule(minimum=5, maximum=1),
        ColumnQualityRule(minimum=float("inf")),
        ColumnQualityRule(maximum=True),
    ],
)
def test_invalid_rule_configuration_is_rejected(rule: ColumnQualityRule) -> None:
    with pytest.raises(DataContractError):
        validate_dataframe_quality(pd.DataFrame({"value": [1]}), {"value": rule})


@pytest.mark.parametrize(
    ("dataframe", "rules"),
    [
        ({"value": [1]}, {}),
        (pd.DataFrame([[1, 2]], columns=["value", "value"]), {}),
        (pd.DataFrame({"value": [1]}), {"value": object()}),
        (pd.DataFrame({"value": [1]}), {"": ColumnQualityRule()}),
        (pd.DataFrame({"value": [1]}), []),
    ],
)
def test_invalid_dataframe_or_rule_mapping_is_rejected(
    dataframe: object, rules: object
) -> None:
    with pytest.raises(DataContractError):
        validate_dataframe_quality(dataframe, rules)  # type: ignore[arg-type]


def test_quality_rule_results_are_immutable_and_input_is_unchanged() -> None:
    dataframe = pd.DataFrame({"value": [1, 1, None]})
    original = dataframe.copy(deep=True)
    result = validate_dataframe_quality(
        dataframe, {"value": ColumnQualityRule(unique=True)}
    )

    pd.testing.assert_frame_equal(dataframe, original)
    with pytest.raises(FrozenInstanceError):
        result.violations = ()  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.violations[0].rule = "changed"  # type: ignore[misc]
