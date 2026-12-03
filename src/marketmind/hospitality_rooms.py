"""Reserved and assigned room-type demand diagnostics."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from marketmind.errors import DataContractError


@dataclass(frozen=True, slots=True)
class RoomTypeDemandResult:
    by_reserved_type: pd.DataFrame
    by_assigned_type: pd.DataFrame
    room_type_change_count: int


def _aggregate(dataframe: pd.DataFrame, dimension: str) -> pd.DataFrame:
    frame = dataframe.copy()
    confirmed = ~frame["is_canceled"]
    nights = frame["stays_in_weekend_nights"] + frame["stays_in_week_nights"]
    frame["_confirmed"] = confirmed
    frame["_realized_nights"] = nights.where(confirmed, 0)
    frame["_revenue_proxy"] = (frame["adr"] * nights).where(confirmed, 0.0)
    frame["_confirmed_adr"] = frame["adr"].where(confirmed)
    result = frame.groupby(dimension, dropna=False, sort=True).agg(
        reservation_count=("is_canceled", "size"),
        cancellations=("is_canceled", "sum"),
        confirmed_reservations=("_confirmed", "sum"),
        realized_room_nights=("_realized_nights", "sum"),
        average_daily_rate=("_confirmed_adr", "mean"),
        revenue_proxy=("_revenue_proxy", "sum"),
    ).reset_index()
    for column in (
        "reservation_count", "cancellations",
        "confirmed_reservations", "realized_room_nights",
    ):
        result[column] = result[column].astype("int64")
    result["average_daily_rate"] = result["average_daily_rate"].astype("float64")
    result["revenue_proxy"] = result["revenue_proxy"].astype("float64")
    return result.rename(columns={dimension: "room_type"}).sort_values(
        "room_type", kind="mergesort"
    ).reset_index(drop=True)


def analyze_room_type_demand(dataframe: pd.DataFrame) -> RoomTypeDemandResult:
    """Compare reserved/assigned room types without interpreting changes as failures."""
    required = {
        "reserved_room_type", "assigned_room_type", "is_canceled", "adr",
        "stays_in_weekend_nights", "stays_in_week_nights",
    }
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = sorted(required - set(dataframe.columns))
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    if dataframe.empty:
        empty = pd.DataFrame(
            {
                "room_type": pd.Series(dtype="string"),
                "reservation_count": pd.Series(dtype="int64"),
                "cancellations": pd.Series(dtype="int64"),
                "confirmed_reservations": pd.Series(dtype="int64"),
                "realized_room_nights": pd.Series(dtype="int64"),
                "average_daily_rate": pd.Series(dtype="float64"),
                "revenue_proxy": pd.Series(dtype="float64"),
            }
        )
        return RoomTypeDemandResult(empty.copy(), empty.copy(), 0)
    return RoomTypeDemandResult(
        by_reserved_type=_aggregate(dataframe, "reserved_room_type"),
        by_assigned_type=_aggregate(dataframe, "assigned_room_type"),
        room_type_change_count=int(
            dataframe["reserved_room_type"].ne(dataframe["assigned_room_type"]).sum()
        ),
    )
