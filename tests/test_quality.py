from __future__ import annotations

from dataclasses import FrozenInstanceError

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.quality import (
    ColumnQualityProfile,
    DatasetQualityProfile,
    profile_dataframe,
)


def test_profile_dataframe_reports_dataset_and_column_quality() -> None:
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2, 2, 4], dtype="int64"),
            "amount": pd.Series([10.0, None, None, 30.0], dtype="float64"),
            "category": pd.Series(["a", "b", "b", None], dtype="object"),
        }
    )

    result = profile_dataframe(dataframe)

    assert isinstance(result, DatasetQualityProfile)
    assert (result.row_count, result.column_count, result.duplicate_row_count) == (4, 3, 1)
    assert result.columns == (
        ColumnQualityProfile(
            name="order_id",
            dtype="int64",
            null_count=0,
            null_fraction=0.0,
            unique_count=3,
            minimum=1,
            maximum=4,
            mean=2.25,
            median=2.0,
            standard_deviation=1.2583057392117916,
        ),
        ColumnQualityProfile(
            name="amount",
            dtype="float64",
            null_count=2,
            null_fraction=0.5,
            unique_count=2,
            minimum=10.0,
            maximum=30.0,
            mean=20.0,
            median=20.0,
            standard_deviation=14.142135623730951,
        ),
        ColumnQualityProfile(
            name="category",
            dtype="object",
            null_count=1,
            null_fraction=0.25,
            unique_count=2,
        ),
    )


def test_profile_dataframe_excludes_nulls_from_unique_count() -> None:
    result = profile_dataframe(pd.DataFrame({"value": ["x", None, "x", "y"]}))
    column = result.columns[0]

    assert column.null_count == 1
    assert column.unique_count == 2
    assert column.null_fraction == 0.25
    assert column.minimum is None


def test_profile_dataframe_handles_all_null_and_empty_numeric_columns() -> None:
    all_null = profile_dataframe(
        pd.DataFrame({"all_null": pd.Series([None, None], dtype="float64")})
    ).columns[0]
    empty = profile_dataframe(
        pd.DataFrame({"empty": pd.Series(dtype="int64")})
    ).columns[0]

    assert all_null.null_count == 2
    assert all_null.unique_count == 0
    assert all_null.minimum is None
    assert all_null.mean is None
    assert empty.null_count == 0
    assert empty.null_fraction == 0.0
    assert empty.unique_count == 0
    assert empty.minimum is None


def test_profile_dataframe_supports_zero_column_dataframe() -> None:
    result = profile_dataframe(pd.DataFrame(index=[0, 1, 2]))

    assert result.row_count == 3
    assert result.column_count == 0
    assert result.duplicate_row_count == 0
    assert result.columns == ()


def test_profile_dataframe_counts_duplicate_rows_including_nulls() -> None:
    dataframe = pd.DataFrame({"value": [1, 1, None, None]})

    result = profile_dataframe(dataframe)

    assert result.duplicate_row_count == 2


def test_profile_dataframe_excludes_boolean_columns_from_numeric_statistics() -> None:
    column = profile_dataframe(pd.DataFrame({"flag": [True, False]})).columns[0]

    assert column.unique_count == 2
    assert column.minimum is None
    assert column.mean is None


@pytest.mark.parametrize(
    "dataframe",
    [
        {"value": [1]},
        pd.DataFrame([[1, 2]], columns=["value", "value"]),
        pd.DataFrame([[1, 2]], columns=["value", ""]),
        pd.DataFrame([[1, 2]], columns=["value", 2]),
    ],
    ids=["not-dataframe", "duplicate-label", "blank-label", "non-string-label"],
)
def test_profile_dataframe_rejects_invalid_inputs(dataframe: object) -> None:
    with pytest.raises(DataContractError):
        profile_dataframe(dataframe)  # type: ignore[arg-type]


def test_profile_dataframe_is_immutable_and_does_not_modify_input() -> None:
    dataframe = pd.DataFrame({"value": [1.0, None, 3.0]})
    original = dataframe.copy(deep=True)

    result = profile_dataframe(dataframe)

    pd.testing.assert_frame_equal(dataframe, original)
    with pytest.raises(FrozenInstanceError):
        result.row_count = 100  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        result.columns[0].null_count = 100  # type: ignore[misc]


def test_profile_dataframe_counts_blank_strings_and_constant_columns() -> None:
    result = profile_dataframe(
        pd.DataFrame(
            {
                "status": ["active", "active", "active"],
                "comment": ["", "   ", None],
                "varying": [1, 2, 3],
            }
        )
    )

    assert result.constant_column_count == 1
    assert result.columns[0].is_constant is True
    assert result.columns[1].blank_string_count == 2
    assert result.columns[1].is_constant is False
    assert result.columns[2].memory_usage_bytes > 0
    assert result.memory_usage_bytes >= sum(
        column.memory_usage_bytes for column in result.columns
    )


def test_profile_dataframe_counts_infinities_and_excludes_them_from_statistics() -> None:
    column = profile_dataframe(
        pd.DataFrame({"measurement": [1.0, float("inf"), -float("inf"), 3.0, None]})
    ).columns[0]

    assert column.non_finite_count == 2
    assert column.minimum == 1.0
    assert column.maximum == 3.0
    assert column.mean == 2.0
    assert column.median == 2.0


def test_profile_dataframe_handles_only_non_finite_numeric_values() -> None:
    column = profile_dataframe(
        pd.DataFrame({"measurement": [float("inf"), -float("inf")]})
    ).columns[0]

    assert column.non_finite_count == 2
    assert column.minimum is None
    assert column.maximum is None
    assert column.mean is None
    assert column.standard_deviation is None
