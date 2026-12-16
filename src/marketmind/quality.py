"""DataFrame quality profiling and immutable diagnostics."""

from __future__ import annotations

from dataclasses import dataclass
from numbers import Real
from typing import Any

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from marketmind.errors import DataContractError
from marketmind.schema import infer_dataframe_schema


@dataclass(frozen=True, slots=True)
class ColumnQualityProfile:
    """Quality metrics and optional descriptive statistics for one column."""

    name: str
    dtype: str
    null_count: int
    null_fraction: float
    unique_count: int
    minimum: Real | None = None
    maximum: Real | None = None
    mean: float | None = None
    median: float | None = None
    standard_deviation: float | None = None
    blank_string_count: int = 0
    non_finite_count: int = 0
    memory_usage_bytes: int = 0
    is_constant: bool = False


@dataclass(frozen=True, slots=True)
class DatasetQualityProfile:
    """Immutable row-level and column-level quality summary."""

    row_count: int
    column_count: int
    duplicate_row_count: int
    columns: tuple[ColumnQualityProfile, ...]
    memory_usage_bytes: int = 0
    constant_column_count: int = 0


def _python_number(value: Any) -> Real | None:
    """Convert a pandas/numpy numeric scalar to a native Python number."""
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    return value if isinstance(value, Real) else None


def profile_dataframe(dataframe: pd.DataFrame) -> DatasetQualityProfile:
    """Profile completeness, cardinality, duplicates, and advanced diagnostics.

    Null fractions use the total row count as denominator and are zero for an
    empty DataFrame. Unique counts exclude null values. Numeric descriptive
    statistics ignore null and infinite values; non-finite values are counted
    separately. Standard deviation uses pandas' sample convention (ddof=1).
    Blank strings are whitespace-only string values. A column is constant when
    it has exactly one distinct non-null value and at least one row.

    Memory metrics use pandas deep in-memory usage, not Parquet file size.
    Column names must be unique, non-empty strings. The input is never modified.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    schema = infer_dataframe_schema(dataframe)
    row_count = len(dataframe)
    profiles: list[ColumnQualityProfile] = []

    for name, dtype in schema.items():
        series = dataframe[name]
        null_count = int(series.isna().sum())
        unique_count = int(series.nunique(dropna=True))
        minimum: Real | None = None
        maximum: Real | None = None
        mean: float | None = None
        median: float | None = None
        standard_deviation: float | None = None
        non_finite_count = 0

        if is_numeric_dtype(series.dtype) and not is_bool_dtype(series.dtype):
            non_finite_mask = series.isin([float("inf"), float("-inf")])
            non_finite_count = int(non_finite_mask.sum())
            finite_values = series.loc[~non_finite_mask].dropna()
            minimum = _python_number(finite_values.min())
            maximum = _python_number(finite_values.max())
            mean_value = _python_number(finite_values.mean())
            median_value = _python_number(finite_values.median())
            std_value = _python_number(finite_values.std())
            mean = float(mean_value) if mean_value is not None else None
            median = float(median_value) if median_value is not None else None
            standard_deviation = float(std_value) if std_value is not None else None

        blank_string_count = 0
        if series.dtype == object or isinstance(series.dtype, pd.StringDtype):
            blank_string_count = int(
                series.map(
                    lambda value: isinstance(value, str) and not value.strip()
                ).sum()
            )

        profiles.append(
            ColumnQualityProfile(
                name=name,
                dtype=dtype,
                null_count=null_count,
                null_fraction=(null_count / row_count) if row_count else 0.0,
                unique_count=unique_count,
                minimum=minimum,
                maximum=maximum,
                mean=mean,
                median=median,
                standard_deviation=standard_deviation,
                blank_string_count=blank_string_count,
                non_finite_count=non_finite_count,
                memory_usage_bytes=int(series.memory_usage(index=False, deep=True)),
                is_constant=(row_count > 0 and unique_count == 1),
            )
        )

    return DatasetQualityProfile(
        row_count=row_count,
        column_count=len(profiles),
        duplicate_row_count=int(dataframe.duplicated().sum()),
        columns=tuple(profiles),
        memory_usage_bytes=int(dataframe.memory_usage(index=True, deep=True).sum()),
        constant_column_count=sum(column.is_constant for column in profiles),
    )
