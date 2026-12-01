from __future__ import annotations

from dataclasses import FrozenInstanceError

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.schema import (
    ColumnTypeMismatch,
    SchemaValidationResult,
    validate_dataframe_schema,
)


def test_valid_dataframe_matches_required_schema() -> None:
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2], dtype="int64"),
            "amount": pd.Series([10.5, 12.0], dtype="float64"),
        }
    )

    result = validate_dataframe_schema(
        dataframe, {"order_id": "int64", "amount": "float64"}
    )

    assert result.is_valid
    assert result.missing_columns == ()
    assert result.type_mismatches == ()
    assert result.duplicate_columns == ()
    assert result.null_violations == ()
    assert dict(result.null_counts) == {"order_id": 0, "amount": 0}


def test_reports_missing_required_columns() -> None:
    result = validate_dataframe_schema(
        pd.DataFrame({"order_id": [1]}),
        {"order_id": "int64", "amount": "float64"},
    )

    assert not result.is_valid
    assert result.missing_columns == ("amount",)


def test_reports_expected_and_actual_dtype_for_mismatch() -> None:
    result = validate_dataframe_schema(
        pd.DataFrame({"order_id": pd.Series([1], dtype="int64")}),
        {"order_id": "float64"},
    )

    assert result.type_mismatches == (
        ColumnTypeMismatch(
            column="order_id", expected_dtype="float64", actual_dtype="int64"
        ),
    )
    assert not result.is_valid


def test_reports_duplicate_column_names() -> None:
    dataframe = pd.DataFrame([[1, 2]], columns=["order_id", "order_id"])

    result = validate_dataframe_schema(dataframe, {"order_id": "int64"})

    assert result.duplicate_columns == ("order_id",)
    assert not result.is_valid


def test_reports_null_counts_and_rejects_nulls_in_non_nullable_columns() -> None:
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, None], dtype="Int64"),
            "comment": ["ok", None],
        }
    )

    result = validate_dataframe_schema(
        dataframe,
        {"order_id": "Int64", "comment": "object"},
        nullable_columns=("comment",),
    )

    assert dict(result.null_counts) == {"order_id": 1, "comment": 1}
    assert result.null_violations == ("order_id",)
    assert not result.is_valid


def test_nullable_required_column_may_contain_nulls() -> None:
    dataframe = pd.DataFrame({"comment": pd.Series(["ok", None], dtype="object")})

    result = validate_dataframe_schema(
        dataframe, {"comment": "object"}, nullable_columns=("comment",)
    )

    assert dict(result.null_counts) == {"comment": 1}
    assert result.null_violations == ()
    assert result.is_valid


def test_reports_null_counts_for_unexpected_columns_too() -> None:
    dataframe = pd.DataFrame(
        {"order_id": pd.Series([1], dtype="int64"), "extra": [None]}
    )

    result = validate_dataframe_schema(dataframe, {"order_id": "int64"})

    assert result.is_valid
    assert dict(result.null_counts) == {"order_id": 0, "extra": 1}


def test_duplicate_column_null_counts_are_aggregated_and_violation_detected() -> None:
    dataframe = pd.DataFrame([[1, None]], columns=["order_id", "order_id"])

    result = validate_dataframe_schema(dataframe, {"order_id": "int64"})

    assert dict(result.null_counts) == {"order_id": 1}
    assert result.null_violations == ("order_id",)
    assert result.duplicate_columns == ("order_id",)


@pytest.mark.parametrize(
    ("dataframe", "schema", "nullable"),
    [
        ({"order_id": [1]}, {"order_id": "int64"}, ()),
        (pd.DataFrame({"order_id": [1]}), [], ()),
        (pd.DataFrame({"order_id": [1]}), {"": "int64"}, ()),
        (pd.DataFrame({"order_id": [1]}), {"order_id": ""}, ()),
        (pd.DataFrame({"order_id": [1]}), {"order_id": "int64"}, ("unknown",)),
        (pd.DataFrame({"order_id": [1]}), {"order_id": "int64"}, (1,)),
    ],
)
def test_rejects_malformed_validation_inputs(
    dataframe: object, schema: object, nullable: tuple[object, ...]
) -> None:
    with pytest.raises(DataContractError):
        validate_dataframe_schema(
            dataframe, schema, nullable_columns=nullable  # type: ignore[arg-type]
        )


def test_result_is_immutable() -> None:
    result = validate_dataframe_schema(
        pd.DataFrame({"order_id": pd.Series([1], dtype="int64")}),
        {"order_id": "int64"},
    )

    assert isinstance(result, SchemaValidationResult)
    with pytest.raises(FrozenInstanceError):
        result.missing_columns = ("other",)  # type: ignore[misc]
    with pytest.raises(TypeError):
        result.null_counts["order_id"] = 10  # type: ignore[index]


def test_validation_does_not_modify_dataframe() -> None:
    dataframe = pd.DataFrame(
        {"order_id": pd.Series([1, None], dtype="Int64"), "amount": [2.5, 3.5]}
    )
    original = dataframe.copy(deep=True)

    validate_dataframe_schema(
        dataframe,
        {"order_id": "Int64", "amount": "float64"},
    )

    pd.testing.assert_frame_equal(dataframe, original)

def test_infer_dataframe_schema_returns_exact_pandas_dtype_mapping() -> None:
    from marketmind.schema import infer_dataframe_schema

    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2], dtype="int64"),
            "amount": pd.Series([10.5, 12.0], dtype="float64"),
            "comment": pd.Series(["ok", None], dtype="object"),
            "nullable_count": pd.Series([1, None], dtype="Int64"),
        }
    )

    inferred = infer_dataframe_schema(dataframe)

    assert dict(inferred) == {
        "order_id": "int64",
        "amount": "float64",
        "comment": "object",
        "nullable_count": "Int64",
    }
    assert tuple(inferred) == tuple(dataframe.columns)


def test_inferred_schema_can_be_passed_directly_to_schema_validator() -> None:
    from marketmind.schema import infer_dataframe_schema

    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2], dtype="int64"),
            "comment": pd.Series(["ok", None], dtype="object"),
        }
    )

    inferred = infer_dataframe_schema(dataframe)
    result = validate_dataframe_schema(
        dataframe,
        inferred,
        nullable_columns=("comment",),
    )

    assert result.is_valid


def test_inferred_schema_is_immutable() -> None:
    from marketmind.schema import infer_dataframe_schema

    inferred = infer_dataframe_schema(pd.DataFrame({"order_id": [1]}))

    with pytest.raises(TypeError):
        inferred["order_id"] = "float64"  # type: ignore[index]


def test_infer_dataframe_schema_rejects_non_dataframe_input() -> None:
    from marketmind.schema import infer_dataframe_schema

    with pytest.raises(DataContractError, match="pandas DataFrame"):
        infer_dataframe_schema({"order_id": [1]})  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "columns",
    [
        ["order_id", "order_id"],
        ["order_id", ""],
        ["order_id", "   "],
        ["order_id", 2],
    ],
    ids=["duplicate", "empty", "whitespace", "non-string"],
)
def test_infer_dataframe_schema_rejects_invalid_column_labels(
    columns: list[object],
) -> None:
    from marketmind.schema import infer_dataframe_schema

    dataframe = pd.DataFrame([[1, 2]], columns=columns)

    with pytest.raises(DataContractError):
        infer_dataframe_schema(dataframe)


def test_infer_dataframe_schema_supports_zero_column_dataframe() -> None:
    from marketmind.schema import infer_dataframe_schema

    inferred = infer_dataframe_schema(pd.DataFrame(index=[0, 1]))

    assert dict(inferred) == {}
    with pytest.raises(TypeError):
        inferred["new_column"] = "int64"  # type: ignore[index]


def test_infer_dataframe_schema_does_not_modify_input() -> None:
    from marketmind.schema import infer_dataframe_schema

    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, None], dtype="Int64"),
            "comment": pd.Series(["ok", None], dtype="object"),
        }
    )
    original = dataframe.copy(deep=True)

    infer_dataframe_schema(dataframe)

    pd.testing.assert_frame_equal(dataframe, original)

