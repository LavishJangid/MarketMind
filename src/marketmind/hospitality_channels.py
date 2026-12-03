"""Booking channel and market-segment contribution analytics."""

from __future__ import annotations

import pandas as pd

from marketmind.errors import DataContractError

_DIMENSIONS = ("distribution_channel", "market_segment")


def aggregate_booking_channel_performance(
    dataframe: pd.DataFrame,
    dimension: str = "distribution_channel",
) -> pd.DataFrame:
    """Aggregate bookings, cancellations, realized nights, ADR, and revenue proxy."""
    required = {
        dimension, "is_canceled", "adr",
        "stays_in_weekend_nights", "stays_in_week_nights",
    }
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if dimension not in _DIMENSIONS:
        raise DataContractError(
            "dimension must be distribution_channel or market_segment"
        )
    missing = sorted(required - set(dataframe.columns))
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    columns = [
        dimension, "reservation_count", "confirmed_reservations", "cancellations",
        "realized_room_nights", "average_daily_rate", "revenue_proxy",
    ]
    if dataframe.empty:
        return pd.DataFrame(
            {
                dimension: pd.Series(dtype="string"),
                "reservation_count": pd.Series(dtype="int64"),
                "confirmed_reservations": pd.Series(dtype="int64"),
                "cancellations": pd.Series(dtype="int64"),
                "realized_room_nights": pd.Series(dtype="int64"),
                "average_daily_rate": pd.Series(dtype="float64"),
                "revenue_proxy": pd.Series(dtype="float64"),
            }
        ).loc[:, columns]
    frame = dataframe.copy()
    confirmed = ~frame["is_canceled"]
    nights = frame["stays_in_weekend_nights"] + frame["stays_in_week_nights"]
    frame["_confirmed"] = confirmed
    frame["_realized_nights"] = nights.where(confirmed, 0)
    frame["_revenue_proxy"] = (frame["adr"] * nights).where(confirmed, 0.0)
    frame["_confirmed_adr"] = frame["adr"].where(confirmed)
    result = frame.groupby(dimension, dropna=False, sort=True).agg(
        reservation_count=("is_canceled", "size"),
        confirmed_reservations=("_confirmed", "sum"),
        cancellations=("is_canceled", "sum"),
        realized_room_nights=("_realized_nights", "sum"),
        average_daily_rate=("_confirmed_adr", "mean"),
        revenue_proxy=("_revenue_proxy", "sum"),
    ).reset_index()
    for column in (
        "reservation_count", "confirmed_reservations",
        "cancellations", "realized_room_nights",
    ):
        result[column] = result[column].astype("int64")
    result["average_daily_rate"] = result["average_daily_rate"].astype("float64")
    result["revenue_proxy"] = result["revenue_proxy"].astype("float64")
    return result.loc[:, columns].sort_values(dimension, kind="mergesort").reset_index(drop=True)
