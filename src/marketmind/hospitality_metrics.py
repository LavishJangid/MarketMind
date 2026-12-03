"""Headline booking, room-night, and revenue-proxy metrics."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from marketmind.errors import DataContractError

_REQUIRED = (
    "hotel",
    "is_canceled",
    "arrival_date",
    "arrival_date_year",
    "arrival_date_month",
    "stays_in_weekend_nights",
    "stays_in_week_nights",
    "adults",
    "children",
    "babies",
    "adr",
)
_METRIC_COLUMNS = (
    "reservation_count",
    "cancellations",
    "confirmed_reservations",
    "booked_room_nights",
    "realized_room_nights",
    "realized_room_revenue_proxy",
)


@dataclass(frozen=True, slots=True)
class HospitalityBookingSummary:
    """Immutable headline metrics for prepared hospitality reservations."""

    reservation_count: int
    cancellations: int
    cancellation_rate: float
    confirmed_reservations: int
    total_guest_count: int | None
    booked_room_nights: int
    realized_room_nights: int
    realized_room_revenue_proxy: float


def _validate(dataframe: pd.DataFrame) -> None:
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = [column for column in _REQUIRED if column not in dataframe.columns]
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    if not pd.api.types.is_bool_dtype(dataframe["is_canceled"].dtype):
        raise DataContractError("Prepared hospitality is_canceled must be boolean")


def _room_nights(dataframe: pd.DataFrame) -> pd.Series:
    return (
        dataframe["stays_in_weekend_nights"]
        + dataframe["stays_in_week_nights"]
    ).astype("int64")


def summarize_hospitality_bookings(
    dataframe: pd.DataFrame,
) -> HospitalityBookingSummary:
    """Summarize bookings while excluding canceled stays from realized metrics."""
    _validate(dataframe)
    reservation_count = len(dataframe)
    cancellations = int(dataframe["is_canceled"].sum())
    confirmed = dataframe.loc[~dataframe["is_canceled"]]
    nights = _room_nights(dataframe)
    confirmed_nights = _room_nights(confirmed)
    guest_rows = dataframe.loc[:, ["adults", "children", "babies"]].sum(
        axis=1, min_count=1
    )
    guest_total = guest_rows.sum(min_count=1)
    return HospitalityBookingSummary(
        reservation_count=reservation_count,
        cancellations=cancellations,
        cancellation_rate=cancellations / reservation_count if reservation_count else 0.0,
        confirmed_reservations=len(confirmed),
        total_guest_count=None if pd.isna(guest_total) else int(guest_total),
        booked_room_nights=int(nights.sum()),
        realized_room_nights=int(confirmed_nights.sum()),
        realized_room_revenue_proxy=float(
            (confirmed["adr"] * confirmed_nights).sum()
        ),
    )


def _aggregate_metrics(dataframe: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    frame = dataframe.copy()
    frame["_room_nights"] = _room_nights(frame)
    frame["_confirmed"] = ~frame["is_canceled"]
    frame["_realized_nights"] = frame["_room_nights"].where(frame["_confirmed"], 0)
    frame["_revenue_proxy"] = (frame["adr"] * frame["_room_nights"]).where(
        frame["_confirmed"], 0.0
    )
    grouped = frame.groupby(group_columns, dropna=False, sort=True).agg(
        reservation_count=("is_canceled", "size"),
        cancellations=("is_canceled", "sum"),
        confirmed_reservations=("_confirmed", "sum"),
        booked_room_nights=("_room_nights", "sum"),
        realized_room_nights=("_realized_nights", "sum"),
        realized_room_revenue_proxy=("_revenue_proxy", "sum"),
    ).reset_index()
    for column in _METRIC_COLUMNS[:-1]:
        grouped[column] = grouped[column].astype("int64")
    grouped["realized_room_revenue_proxy"] = grouped[
        "realized_room_revenue_proxy"
    ].astype("float64")
    return grouped


def aggregate_hospitality_by_month(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate booking and realized demand by observed arrival year/month."""
    _validate(dataframe)
    columns = [
        "arrival_date_year",
        "arrival_date_month",
        *_METRIC_COLUMNS,
    ]
    if dataframe.empty:
        return pd.DataFrame(
            {
                "arrival_date_year": pd.Series(dtype="int64"),
                "arrival_date_month": pd.Series(dtype="string"),
                **{
                    column: pd.Series(dtype="float64" if column.endswith("proxy") else "int64")
                    for column in _METRIC_COLUMNS
                },
            }
        ).loc[:, columns]
    result = _aggregate_metrics(
        dataframe,
        ["arrival_date_year", "arrival_date_month"],
    )
    month_order = {
        month: index
        for index, month in enumerate(
            (
                "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December",
            ),
            start=1,
        )
    }
    result["_month_order"] = result["arrival_date_month"].map(month_order)
    return result.sort_values(
        ["arrival_date_year", "_month_order"],
        kind="mergesort",
    ).drop(columns="_month_order").reset_index(drop=True).loc[:, columns]


def aggregate_hospitality_by_hotel(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate booking and realized demand by observed hotel type."""
    _validate(dataframe)
    columns = ["hotel", *_METRIC_COLUMNS]
    if dataframe.empty:
        return pd.DataFrame(
            {
                "hotel": pd.Series(dtype="string"),
                **{
                    column: pd.Series(dtype="float64" if column.endswith("proxy") else "int64")
                    for column in _METRIC_COLUMNS
                },
            }
        ).loc[:, columns]
    result = _aggregate_metrics(dataframe, ["hotel"])
    return result.loc[:, columns].sort_values("hotel", kind="mergesort").reset_index(drop=True)
