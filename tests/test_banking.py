from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.banking import prepare_bank_marketing
from marketmind.errors import DataContractError


def _bank_data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "age": [58, 44],
            "job": [" Management ", "BLUE-COLLAR"],
            "marital": [" Married ", "single"],
            "education": ["tertiary", "secondary"],
            "default": ["no", "no"],
            "balance": [2143, -100],
            "housing": ["yes", "no"],
            "loan": ["no", "yes"],
            "contact": ["unknown", "cellular"],
            "day": [5, 10],
            "month": ["MAY", "jun"],
            "duration": [261, 151],
            "campaign": [1, 2],
            "pdays": [-1, 12],
            "previous": [0, 1],
            "poutcome": ["unknown", "failure"],
            "y": ["yes", "no"],
        }
    )


def test_prepare_bank_marketing_returns_canonical_schema_and_normalized_values() -> None:
    result = prepare_bank_marketing(_bank_data())

    assert list(result.columns) == [
        "age",
        "job",
        "marital",
        "education",
        "default",
        "balance",
        "housing",
        "loan",
        "contact",
        "day",
        "month",
        "duration",
        "campaign",
        "pdays",
        "previous",
        "poutcome",
        "subscribed",
    ]
    assert result["job"].tolist() == ["management", "blue-collar"]
    assert result["marital"].tolist() == ["married", "single"]
    assert result["month"].tolist() == ["may", "jun"]
    assert result["subscribed"].tolist() == [True, False]
    assert str(result["subscribed"].dtype) == "bool"


def test_prepare_bank_marketing_preserves_negative_balance_and_pdays_sentinel() -> None:
    result = prepare_bank_marketing(_bank_data())

    assert result["balance"].tolist() == [2143, -100]
    assert result["pdays"].tolist() == [-1, 12]


def test_prepare_bank_marketing_normalizes_headers_and_ignores_extra_columns() -> None:
    dataframe = _bank_data().rename(
        columns={column: column.upper().replace("_", " ") for column in _bank_data().columns}
    )
    dataframe["Unused Field"] = ["x", "y"]

    result = prepare_bank_marketing(dataframe)

    assert "unused_field" not in result.columns
    assert result["subscribed"].tolist() == [True, False]


def test_prepare_bank_marketing_maps_blank_optional_categories_to_unknown() -> None:
    dataframe = _bank_data()
    dataframe.loc[0, "job"] = "  "
    dataframe.loc[0, "poutcome"] = pd.NA

    result = prepare_bank_marketing(dataframe)

    assert result.loc[0, "job"] == "unknown"
    assert result.loc[0, "poutcome"] == "unknown"


def test_prepare_bank_marketing_empty_input_has_stable_schema() -> None:
    result = prepare_bank_marketing(_bank_data().iloc[0:0])

    assert result.empty
    assert len(result.columns) == 17
    assert str(result["age"].dtype) == "int64"
    assert str(result["job"].dtype) == "string"
    assert str(result["subscribed"].dtype) == "bool"


def test_prepare_bank_marketing_rejects_missing_required_columns() -> None:
    with pytest.raises(DataContractError, match="missing required columns"):
        prepare_bank_marketing(_bank_data().drop(columns="balance"))


def test_prepare_bank_marketing_rejects_duplicate_normalized_headers() -> None:
    dataframe = _bank_data()
    dataframe["AGE"] = dataframe["age"]

    with pytest.raises(DataContractError, match="unique after normalization"):
        prepare_bank_marketing(dataframe)


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("age", "not-a-number", "finite numeric"),
        ("balance", 12.5, "integral values"),
        ("age", 0, "age must be positive"),
        ("day", 32, "day must be between"),
        ("duration", -1, "duration cannot be negative"),
        ("campaign", 0, "campaign must be at least"),
        ("pdays", -2, "pdays must be -1 or greater"),
        ("previous", -1, "previous cannot be negative"),
        ("month", "foo", "unsupported values"),
        ("y", "maybe", "unsupported values"),
    ],
)
def test_prepare_bank_marketing_rejects_invalid_values(
    column: str, value: object, message: str
) -> None:
    dataframe = _bank_data()
    dataframe[column] = dataframe[column].astype("object")
    dataframe.loc[0, column] = value

    with pytest.raises(DataContractError, match=message):
        prepare_bank_marketing(dataframe)


def test_prepare_bank_marketing_is_deterministic_and_does_not_mutate_input() -> None:
    dataframe = _bank_data()
    original = dataframe.copy(deep=True)

    first = prepare_bank_marketing(dataframe)
    second = prepare_bank_marketing(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)


def test_prepare_bank_marketing_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        prepare_bank_marketing([])  # type: ignore[arg-type]
