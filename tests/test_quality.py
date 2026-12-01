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
            "amount": pd.Series([10.0, None, 10.0, 30.0], dtype="float64"),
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
            null_count=1,
            null_fraction=0.25,
            unique_count=2,
            minimum=10.0,
            maximum=30.0,
            mean=16.666666666666668,
            median=10.0,
            standard_deviation=11.547005383792516,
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
    dataframe = pd.DataFrame(
        {
            "all_null": pd.Series([None, None], dtype="float64"),
            "empty": pd.Series(dtype="int64"),
        }
    )

    result = profile_dataframe(dataframe)

    assert result.row_count == 2
    assert result.columns[0].null_count == 2
    assert result.columns[0].unique_count == 0
    assert result.columns[0].minimum is None
    assert result.columns[0].mean is None
    assert result.columns[1].null_fraction == 0.0
    assert result.columns[1].unique_count == 0
    assert result.columns[1].minimum is None


def test_profile_dataframe_supports_zero_column_dataframe() -> None:
    result = profile_dataframe(pd.DataFrame(index=[0, 1, 2]))

    assert result.row_count == 3
    assert result.column_count == 0
    assert result.duplicate_row_count == 2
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
