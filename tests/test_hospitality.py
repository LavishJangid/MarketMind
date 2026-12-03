from __future__ import annotations

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from marketmind.errors import DataContractError
from marketmind.hospitality import prepare_hospitality_bookings


def _source() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Hotel": ["Resort Hotel", "City Hotel"],
            "Is Canceled": [0, 1],
            "Lead Time": [20, 90],
            "Arrival Date Year": [2017, 2018],
            "Arrival Date Month": ["July", "February"],
            "Arrival Date Day Of Month": [4, 28],
            "Stays In Weekend Nights": [1, 2],
            "Stays In Week Nights": [3, 4],
            "Adults": [2, 1],
            "Children": [0, None],
            "Babies": [0, 1],
            "Meal": ["BB", "unknown"],
            "Market Segment": ["Online TA", "Direct"],
            "Distribution Channel": ["TA/TO", "Direct"],
            "Is Repeated Guest": [0, 1],
            "Previous Cancellations": [0, 1],
            "Previous Bookings Not Canceled": [0, 2],
            "Reserved Room Type": ["A", "D"],
            "Assigned Room Type": ["A", "E"],
            "Deposit Type": ["No Deposit", "Non Refund"],
            "Customer Type": ["Transient", "Contract"],
            "ADR": [99.5, 120.0],
            "Unused Extra": ["ignored", "ignored"],
        }
    )


def test_prepare_hospitality_bookings_normalizes_and_derives_arrival_date() -> None:
    result = prepare_hospitality_bookings(_source())

    assert list(result.columns)[0:3] == ["hotel", "is_canceled", "lead_time"]
    assert "unused_extra" not in result.columns
    assert result["is_canceled"].tolist() == [False, True]
    assert result["is_repeated_guest"].tolist() == [False, True]
    assert result["arrival_date"].tolist() == [
        pd.Timestamp("2017-07-04"),
        pd.Timestamp("2018-02-28"),
    ]
    assert result["adults"].dtype == "Int64"
    assert pd.isna(result.loc[1, "children"])
    assert result["adr"].tolist() == [99.5, 120.0]


def test_prepare_hospitality_bookings_preserves_unknown_categories_and_missing_guests() -> None:
    dataframe = _source()
    dataframe.loc[0, "Meal"] = None
    dataframe.loc[1, "Market Segment"] = "   "
    dataframe.loc[0, "Adults"] = None
    result = prepare_hospitality_bookings(dataframe)

    assert result.loc[0, "meal"] == "unknown"
    assert result.loc[1, "market_segment"] == "unknown"
    assert pd.isna(result.loc[0, "adults"])


def test_prepare_hospitality_bookings_returns_stable_typed_empty_output() -> None:
    result = prepare_hospitality_bookings(_source().iloc[0:0])

    assert result.empty
    assert result["lead_time"].dtype == "int64"
    assert result["adults"].dtype == "Int64"
    assert result["is_canceled"].dtype == "bool"
    assert result["adr"].dtype == "float64"
    assert pd.api.types.is_datetime64_ns_dtype(result["arrival_date"])


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [
        ("Lead Time", -1, "negative"),
        ("Lead Time", float("inf"), "finite"),
        ("ADR", float("inf"), "finite"),
        ("Is Canceled", 2, "0 or 1"),
        ("Arrival Date Day Of Month", 0, "between 1 and 31"),
        ("Arrival Date Month", "Smarch", "unsupported values"),
        ("Arrival Date Day Of Month", 30, "impossible calendar dates"),
    ],
)
def test_prepare_hospitality_bookings_rejects_impossible_values(
    column: str,
    value: object,
    message: str,
) -> None:
    dataframe = _source()
    dataframe[column] = dataframe[column].astype("object")
    dataframe.loc[0, column] = value
    if column == "Arrival Date Day Of Month" and value == 30:
        dataframe.loc[0, "Arrival Date Month"] = "February"
    with pytest.raises(DataContractError, match=message):
        prepare_hospitality_bookings(dataframe)


def test_prepare_hospitality_bookings_rejects_invalid_schema_and_duplicate_headers() -> None:
    with pytest.raises(DataContractError, match="missing required columns"):
        prepare_hospitality_bookings(pd.DataFrame({"Hotel": ["City Hotel"]}))

    duplicate = pd.DataFrame([[1, 2]], columns=["Arrival Date Month", "arrival-date-month"])
    with pytest.raises(DataContractError, match="unique after normalization"):
        prepare_hospitality_bookings(duplicate)


def test_prepare_hospitality_bookings_preserves_input_and_order() -> None:
    dataframe = _source()
    dataframe.index = [10, 20]
    original = dataframe.copy(deep=True)

    first = prepare_hospitality_bookings(dataframe)
    second = prepare_hospitality_bookings(dataframe)

    assert_frame_equal(dataframe, original)
    assert_frame_equal(first, second)
    assert first["hotel"].tolist() == ["Resort Hotel", "City Hotel"]
    assert first.index.tolist() == [0, 1]


def test_prepare_hospitality_bookings_rejects_non_dataframe() -> None:
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        prepare_hospitality_bookings([{"hotel": "City Hotel"}])  # type: ignore[arg-type]
