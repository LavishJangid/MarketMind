"""Configurable DataFrame quality rules and immutable diagnostics."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from numbers import Real
from types import MappingProxyType
from typing import Any

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from marketmind.errors import DataContractError
from marketmind.schema import infer_dataframe_schema


@dataclass(frozen=True, slots=True)
class ColumnQualityRule:
    """Optional quality constraints for one DataFrame column.

    `max_null_fraction` is inclusive and ranges from 0 to 1. Uniqueness
    applies to non-null values; null limits are checked independently.
    Minimum and maximum are inclusive numeric bounds.
    """

    max_null_fraction: float | None = None
    unique: bool = False
    minimum: Real | None = None
    maximum: Real | None = None

    def __post_init__(self) -> None:
        if self.max_null_fraction is not None:
            value = self.max_null_fraction
            if (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not isfinite(float(value))
                or not 0 <= value <= 1
            ):
                raise DataContractError("max_null_fraction must be a finite number from 0 to 1")
        if not isinstance(self.unique, bool):
            raise DataContractError("unique must be a boolean")
        for name in ("minimum", "maximum"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, Real)
                or not isfinite(float(value))
            ):
                raise DataContractError(f"{name} must be a finite numeric value or None")
        if self.minimum is not None and self.maximum is not None:
            if self.minimum > self.maximum:
                raise DataContractError("minimum cannot be greater than maximum")


@dataclass(frozen=True, slots=True)
class QualityRuleViolation:
    """One failed quality constraint, with observed and expected values."""

    column: str
    rule: str
    observed: Any
    expected: Any


@dataclass(frozen=True, slots=True)
class QualityValidationResult:
    """Immutable result of applying configured column quality rules."""

    violations: tuple[QualityRuleViolation, ...]

    @property
    def is_valid(self) -> bool:
        """Whether all configured quality constraints passed."""
        return not self.violations


def validate_dataframe_quality(
    dataframe: pd.DataFrame,
    rules: Mapping[str, ColumnQualityRule],
) -> QualityValidationResult:
    """Apply configured null, uniqueness, and inclusive numeric-range rules.

    Rules are keyed by column name. Missing configured columns are reported as
    violations. Nulls are excluded from uniqueness and range comparisons and
    are governed independently by max_null_fraction. The input is read-only.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if not isinstance(rules, Mapping):
        raise DataContractError("rules must be a mapping of column names to ColumnQualityRule values")

    schema = infer_dataframe_schema(dataframe)
    normalized_rules: dict[str, ColumnQualityRule] = {}
    for column, rule in rules.items():
        if not isinstance(column, str) or not column.strip():
            raise DataContractError("quality rule column names must be non-empty strings")
        if not isinstance(rule, ColumnQualityRule):
            raise DataContractError(f"rule for column {column!r} must be a ColumnQualityRule")
        normalized_rules[column] = rule

    violations: list[QualityRuleViolation] = []
    row_count = len(dataframe)
    for column, rule in normalized_rules.items():
        if column not in schema:
            violations.append(
                QualityRuleViolation(column, "column_exists", "missing", "present")
            )
            continue

        series = dataframe[column]
        null_count = int(series.isna().sum())
        null_fraction = null_count / row_count if row_count else 0.0
        if (
            rule.max_null_fraction is not None
            and null_fraction > rule.max_null_fraction
        ):
            violations.append(
                QualityRuleViolation(
                    column,
                    "max_null_fraction",
                    null_fraction,
                    rule.max_null_fraction,
                )
            )

        non_null = series.dropna()
        if rule.unique:
            duplicate_count = int(len(non_null) - non_null.nunique(dropna=True))
            if duplicate_count:
                violations.append(
                    QualityRuleViolation(column, "unique", duplicate_count, 0)
                )

        if rule.minimum is not None or rule.maximum is not None:
            if not is_numeric_dtype(series.dtype) or is_bool_dtype(series.dtype):
                raise DataContractError(
                    f"range rules require a non-boolean numeric column: {column!r}"
                )
            if rule.minimum is not None:
                count = int((non_null < rule.minimum).sum())
                if count:
                    violations.append(
                        QualityRuleViolation(column, "minimum", count, rule.minimum)
                    )
            if rule.maximum is not None:
                count = int((non_null > rule.maximum).sum())
                if count:
                    violations.append(
                        QualityRuleViolation(column, "maximum", count, rule.maximum)
                    )

    return QualityValidationResult(violations=tuple(violations))
