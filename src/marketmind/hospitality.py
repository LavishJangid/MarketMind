"""Validated preparation for Hotel Booking Demand records."""

from __future__ import annotations

import re
from math import isfinite

import pandas as pd

from marketmind.errors import DataContractError

_REQUIRED_COLUMNS = (
    "hotel",
    "is_canceled",
    "lead_time",
    "arrival_date_year",
    "arrival_date_month",
    "arrival_date_day_of_month",
    "stays_in_weekend_nights",
    "stays_in_week_nights",
    "adults",
    "children",
    "babies",
    "meal",
    "market_segment",
    "distribution_channel",
    "is_repeated_guest",
    "previous_cancellations",
    "previous_bookings_not_canceled",
    "reserved_room_type",
    "assigned_room_type",
    "deposit_type",
    "customer_type",
    "adr",
)
_INTEGER_COLUMNS = (
    "lead_time",
    "arrival_date_year",
    "arrival_date_day_of_month",
    "stays_in_weekend_nights",
    "stays_in_week_nights",
    "previous_cancellations",
    "previous_bookings_not_canceled",
)
_GUEST_COLUMNS = ("adults", "children", "babies")
_FLAG_COLUMNS = ("is_canceled", "is_repeated_guest")
_CATEGORY_COLUMNS = (
    "hotel",
    "arrival_date_month",
    "meal",
    "market_segment",
    "distribution_channel",
    "reserved_room_type",
    "assigned_room_type",
    "deposit_type",
    "customer_type",
)
_MONTH_NUMBERS = {
    name.casefold(): number
    for number, name in enumerate(
        (
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ),
        start=1,
    )
}
_OUTPUT_COLUMNS = (*_REQUIRED_COLUMNS, "arrival_date")


def _normalize_header(name: object) -> str:
    if not isinstance(name, str) or not name.strip():
        raise DataContractError(
            "Hospitality DataFrame column names must be non-empty strings"
        )
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _numeric_series(
    dataframe: pd.DataFrame,
    column: str,
    *,
    nullable: bool,
) -> pd.Series:
    raw = dataframe[column]
    values = pd.to_numeric(raw, errors="coerce")
    if (raw.notna() & values.isna()).any():
        raise DataContractError(
            f"Hospitality column {column!r} must contain numeric values"
        )
    non_null = values.dropna()
    if not non_null.map(isfinite).all():
        raise DataContractError(
            f"Hospitality column {column!r} must contain finite numbers"
        )
    if not nullable and values.isna().any():
        raise DataContractError(
            f"Hospitality column {column!r} cannot contain missing values"
        )
    if not non_null.mod(1).eq(0).all():
        raise DataContractError(
            f"Hospitality column {column!r} must contain integral values"
        )
    if non_null.lt(0).any():
        raise DataContractError(
            f"Hospitality column {column!r} cannot contain negative values"
        )
    return values.astype("Int64" if nullable else "int64")


def prepare_hospitality_bookings(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Normalize and validate Hotel Booking Demand rows without silent repair.

    Required booking, arrival-date, guest-count, segment, and ADR fields are
    validated. Missing guest counts remain nullable integers; missing category
    values become the explicit unknown category. Impossible dates, invalid
    flags, non-finite numbers, and negative count fields raise DataContractError
    instead of being dropped or imputed. Empty input returns stable typed output.
    Extra columns are ignored, row order is preserved, and input is never changed.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")

    normalized = [_normalize_header(name) for name in dataframe.columns]
    if len(set(normalized)) != len(normalized):
        raise DataContractError(
            "Hospitality DataFrame column names must be unique after normalization"
        )

    source = dataframe.copy(deep=True)
    source.columns = normalized
    missing = [column for column in _REQUIRED_COLUMNS if column not in source.columns]
    if missing:
        raise DataContractError(
            "Hospitality DataFrame is missing required columns: " + ", ".join(missing)
        )

    result = source.loc[:, list(_REQUIRED_COLUMNS)].copy()
    for column in _CATEGORY_COLUMNS:
        values = result[column].astype("string").str.strip()
        result[column] = values.replace("", pd.NA).fillna("unknown").astype("string")
    result["arrival_date_month"] = result["arrival_date_month"].str.title()

    for column in _INTEGER_COLUMNS:
        result[column] = _numeric_series(result, column, nullable=False)
    for column in _GUEST_COLUMNS:
        result[column] = _numeric_series(result, column, nullable=True)

    for column in _FLAG_COLUMNS:
        raw = result[column]
        values = pd.to_numeric(raw, errors="coerce")
        if values.isna().any() or not values.isin([0, 1]).all():
            raise DataContractError(
                f"Hospitality flag {column!r} must contain only 0 or 1"
            )
        result[column] = values.astype("bool")

    raw_adr = result["adr"]
    adr = pd.to_numeric(raw_adr, errors="coerce")
    if (raw_adr.isna() | adr.isna()).any() or not adr.map(isfinite).all():
        raise DataContractError("Hospitality ADR must contain finite numeric values")
    result["adr"] = adr.astype("float64")

    month_numbers = result["arrival_date_month"].str.casefold().map(_MONTH_NUMBERS)
    if month_numbers.isna().any():
        invalid_months = sorted(
            result.loc[month_numbers.isna(), "arrival_date_month"].unique().tolist()
        )
        raise DataContractError(
            "Hospitality arrival_date_month contains unsupported values: "
            + ", ".join(invalid_months)
        )
    if not result["arrival_date_day_of_month"].between(1, 31).all():
        raise DataContractError("Hospitality arrival day must be between 1 and 31")

    date_text = (
        result["arrival_date_year"].astype("string")
        + "-"
        + month_numbers.astype("string").str.zfill(2)
        + "-"
        + result["arrival_date_day_of_month"].astype("string").str.zfill(2)
    )
    result["arrival_date"] = pd.to_datetime(
        date_text, format="%Y-%m-%d", errors="coerce"
    ).astype("datetime64[ns]")
    if result["arrival_date"].isna().any():
        raise DataContractError("Hospitality arrival date contains impossible calendar dates")

    return result.loc[:, list(_OUTPUT_COLUMNS)].reset_index(drop=True)
