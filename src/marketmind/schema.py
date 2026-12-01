"""Explicit DataFrame schema validation contracts and diagnostics."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

import pandas as pd

from marketmind.errors import DataContractError


@dataclass(frozen=True, slots=True)
class ColumnTypeMismatch:
    """Expected and observed pandas dtype for one required column."""

    column: str
    expected_dtype: str
    actual_dtype: str


@dataclass(frozen=True, slots=True)
class SchemaValidationResult:
    """Immutable diagnostics produced by DataFrame schema validation.

    Null counts are reported for every observed column. Nulls make validation
    fail only for required columns not explicitly listed as nullable.
    """

    missing_columns: tuple[str, ...]
    type_mismatches: tuple[ColumnTypeMismatch, ...]
    duplicate_columns: tuple[str, ...]
    null_violations: tuple[str, ...]
    null_counts: Mapping[str, int]
    observed_columns: tuple[str, ...]

    @property
    def is_valid(self) -> bool:
        """Whether the DataFrame satisfies all required schema constraints."""
        return not (
            self.missing_columns
            or self.type_mismatches
            or self.duplicate_columns
            or self.null_violations
        )


def validate_dataframe_schema(
    dataframe: pd.DataFrame,
    expected_schema: Mapping[str, str],
    *,
    nullable_columns: Iterable[str] = (),
) -> SchemaValidationResult:
    """Validate required columns, pandas dtypes, duplicate labels, and nulls.

    expected_schema maps required column names to exact pandas dtype strings.
    Null counts are informational for nullable and unexpected columns.
    The input DataFrame is never modified.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if not isinstance(expected_schema, Mapping):
        raise DataContractError("expected_schema must be a mapping of column names to dtypes")

    normalized_schema: dict[str, str] = {}
    for column, dtype in expected_schema.items():
        if not isinstance(column, str) or not column.strip():
            raise DataContractError("schema column names must be non-empty strings")
        if not isinstance(dtype, str) or not dtype.strip():
            raise DataContractError(
                f"expected dtype for column {column!r} must be a non-empty string"
            )
        normalized_schema[column] = dtype

    if any(not isinstance(column, str) for column in dataframe.columns):
        raise DataContractError("DataFrame column labels must be strings")

    try:
        nullable = frozenset(nullable_columns)
    except TypeError:
        raise DataContractError(
            "nullable_columns must be an iterable of column names"
        ) from None
    if any(not isinstance(column, str) or not column.strip() for column in nullable):
        raise DataContractError("nullable_columns must contain non-empty string names")
    unknown_nullable = nullable.difference(normalized_schema)
    if unknown_nullable:
        raise DataContractError(
            "nullable_columns must be declared in expected_schema: "
            + ", ".join(sorted(unknown_nullable))
        )

    observed_columns = tuple(dataframe.columns)
    positions_by_name: dict[str, list[int]] = {}
    null_counts: dict[str, int] = {}
    for position, column in enumerate(observed_columns):
        positions_by_name.setdefault(column, []).append(position)
        count = int(dataframe.iloc[:, position].isna().sum())
        null_counts[column] = null_counts.get(column, 0) + count

    missing_columns = tuple(
        column for column in normalized_schema if column not in positions_by_name
    )
    duplicate_columns = tuple(
        column
        for column in dict.fromkeys(observed_columns)
        if len(positions_by_name[column]) > 1
    )

    type_mismatches: list[ColumnTypeMismatch] = []
    null_violations: list[str] = []
    for column, expected_dtype in normalized_schema.items():
        positions = positions_by_name.get(column)
        if not positions:
            continue

        actual_dtype = str(dataframe.iloc[:, positions[0]].dtype)
        if actual_dtype != expected_dtype:
            type_mismatches.append(
                ColumnTypeMismatch(
                    column=column,
                    expected_dtype=expected_dtype,
                    actual_dtype=actual_dtype,
                )
            )

        if column not in nullable and any(
            int(dataframe.iloc[:, position].isna().sum()) > 0
            for position in positions
        ):
            null_violations.append(column)

    return SchemaValidationResult(
        missing_columns=missing_columns,
        type_mismatches=tuple(type_mismatches),
        duplicate_columns=duplicate_columns,
        null_violations=tuple(null_violations),
        null_counts=MappingProxyType(null_counts),
        observed_columns=observed_columns,
    )


def infer_dataframe_schema(dataframe: pd.DataFrame) -> Mapping[str, str]:
    """Infer an immutable column-to-pandas-dtype mapping from a DataFrame.

    Dtype strings use the same representation as str(series.dtype), so
    the returned mapping can be passed directly as expected_schema to
    validate_dataframe_schema or ingest_dataset. This function does
    not infer nullability: callers must explicitly declare nullable columns
    when validating or ingesting.

    DataFrames with no columns produce an empty immutable mapping. Column
    labels must otherwise be unique, non-empty strings. The input is never
    modified.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")

    columns = tuple(dataframe.columns)
    if any(not isinstance(column, str) or not column.strip() for column in columns):
        raise DataContractError(
            "DataFrame column labels must be non-empty strings"
        )

    seen: set[str] = set()
    duplicates: list[str] = []
    for column in columns:
        if column in seen and column not in duplicates:
            duplicates.append(column)
        seen.add(column)
    if duplicates:
        raise DataContractError(
            "DataFrame column labels must be unique: " + ", ".join(duplicates)
        )

    inferred = {
        column: str(dataframe.iloc[:, position].dtype)
        for position, column in enumerate(columns)
    }
    return MappingProxyType(inferred)

