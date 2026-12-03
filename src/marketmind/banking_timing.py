"""Calendar timing aggregations for prepared Bank Marketing campaigns."""

from __future__ import annotations

import pandas as pd
from pandas.api.types import is_numeric_dtype

from marketmind.banking_metrics import _validate_prepared_bank_data
from marketmind.errors import DataContractError

_MONTH_ORDER = (
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
)
_METRIC_COLUMNS = (
    "contact_count",
    "subscriptions",
    "conversion_rate",
    "average_call_duration",
)


def _empty_timing_result(period_column: str, period_dtype: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            period_column: pd.Series(dtype=period_dtype),
            "contact_count": pd.Series(dtype="int64"),
            "subscriptions": pd.Series(dtype="int64"),
            "conversion_rate": pd.Series(dtype="float64"),
            "average_call_duration": pd.Series(dtype="float64"),
        }
    )


def _aggregate_period(dataframe: pd.DataFrame, dimension: str, label: str) -> pd.DataFrame:
    result = dataframe.groupby(dimension, sort=True).agg(
        contact_count=("subscribed", "size"),
        subscriptions=("subscribed", "sum"),
        average_call_duration=("duration", "mean"),
    ).reset_index()
    result = result.rename(columns={dimension: label})
    result["contact_count"] = result["contact_count"].astype("int64")
    result["subscriptions"] = result["subscriptions"].astype("int64")
    result["conversion_rate"] = (
        result["subscriptions"] / result["contact_count"]
    ).astype("float64")
    result["average_call_duration"] = result["average_call_duration"].astype("float64")
    return result


def aggregate_campaign_by_month(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate observed campaign outcomes by calendar month, Jan through Dec."""
    _validate_prepared_bank_data(dataframe)
    if dataframe["month"].isna().any():
        raise DataContractError("Bank Marketing month values must be non-null")
    unknown_months = sorted(set(dataframe["month"].astype(str)) - set(_MONTH_ORDER))
    if unknown_months:
        raise DataContractError(
            "Bank Marketing month contains unsupported values: " + ", ".join(unknown_months)
        )
    if dataframe.empty:
        return _empty_timing_result("month", "string")

    result = _aggregate_period(dataframe, "month", "month")
    result["_order"] = result["month"].map(
        {month: index for index, month in enumerate(_MONTH_ORDER)}
    )
    return (
        result.sort_values("_order", kind="mergesort")
        .drop(columns="_order")
        .loc[:, ["month", *_METRIC_COLUMNS]]
        .reset_index(drop=True)
    )


def aggregate_campaign_by_day(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate observed campaign outcomes by numeric day of month (1–31)."""
    _validate_prepared_bank_data(dataframe)
    if "day" not in dataframe.columns or not is_numeric_dtype(dataframe["day"].dtype):
        raise DataContractError("Bank Marketing day must be a numeric column")
    day = dataframe["day"]
    if day.isna().any() or day.mod(1).ne(0).any() or not day.between(1, 31).all():
        raise DataContractError("Bank Marketing day values must be integers from 1 to 31")
    if dataframe.empty:
        return _empty_timing_result("day_of_month", "int64")

    result = _aggregate_period(dataframe, "day", "day_of_month")
    result["day_of_month"] = result["day_of_month"].astype("int64")
    return result.loc[:, ["day_of_month", *_METRIC_COLUMNS]].reset_index(drop=True)
