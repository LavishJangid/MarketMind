"""Lead-time summaries and deterministic booking-duration bands."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Sequence

import pandas as pd

from marketmind.errors import DataContractError

DEFAULT_LEAD_TIME_EDGES = (0, 8, 31, 91, 181)


@dataclass(frozen=True, slots=True)
class HospitalityLeadTimeSummary:
    reservation_count: int
    average_lead_time: float
    median_lead_time: float
    cancellation_rate: float
    average_stay_nights: float
    realized_room_nights: int


def _validate(dataframe: pd.DataFrame) -> None:
    required = {
        "lead_time", "is_canceled", "stays_in_weekend_nights",
        "stays_in_week_nights",
    }
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = sorted(required - set(dataframe.columns))
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )


def assign_lead_time_bands(
    lead_time: pd.Series,
    edges: Sequence[int] = DEFAULT_LEAD_TIME_EDGES,
) -> pd.Series:
    """Assign left-closed integer lead-time bands, with an open-ended final band."""
    normalized = tuple(edges)
    if (
        len(normalized) < 2
        or any(type(edge) is not int or edge < 0 for edge in normalized)
        or normalized[0] != 0
        or any(right <= left for left, right in zip(normalized, normalized[1:], strict=True))
    ):
        raise DataContractError(
            "lead-time edges must be strictly increasing non-negative integers starting at 0"
        )
    labels = [
        f"{left}-{right - 1} days"
        for left, right in zip(normalized, normalized[1:], strict=True)
    ]
    labels.append(f"{normalized[-1]}+ days")
    return pd.cut(
        lead_time,
        bins=[*normalized, float("inf")],
        right=False,
        labels=labels,
        ordered=True,
    ).astype("string")


def summarize_hospitality_lead_time(
    dataframe: pd.DataFrame,
) -> HospitalityLeadTimeSummary:
    _validate(dataframe)
    count = len(dataframe)
    if not count:
        return HospitalityLeadTimeSummary(0, 0.0, 0.0, 0.0, 0.0, 0)
    nights = (
        dataframe["stays_in_weekend_nights"]
        + dataframe["stays_in_week_nights"]
    )
    confirmed = ~dataframe["is_canceled"]
    return HospitalityLeadTimeSummary(
        reservation_count=count,
        average_lead_time=float(dataframe["lead_time"].mean()),
        median_lead_time=float(dataframe["lead_time"].median()),
        cancellation_rate=float(dataframe["is_canceled"].mean()),
        average_stay_nights=float(nights.mean()),
        realized_room_nights=int(nights.where(confirmed, 0).sum()),
    )


def aggregate_hospitality_lead_time_bands(
    dataframe: pd.DataFrame,
    edges: Sequence[int] = DEFAULT_LEAD_TIME_EDGES,
) -> pd.DataFrame:
    _validate(dataframe)
    columns = [
        "lead_time_band", "reservation_count", "cancellations",
        "cancellation_rate", "average_stay_nights", "realized_room_nights",
    ]
    if dataframe.empty:
        return pd.DataFrame(
            {
                "lead_time_band": pd.Series(dtype="string"),
                "reservation_count": pd.Series(dtype="int64"),
                "cancellations": pd.Series(dtype="int64"),
                "cancellation_rate": pd.Series(dtype="float64"),
                "average_stay_nights": pd.Series(dtype="float64"),
                "realized_room_nights": pd.Series(dtype="int64"),
            }
        ).loc[:, columns]
    frame = dataframe.copy()
    frame["lead_time_band"] = assign_lead_time_bands(frame["lead_time"], edges)
    frame["_stay_nights"] = (
        frame["stays_in_weekend_nights"] + frame["stays_in_week_nights"]
    )
    frame["_realized_nights"] = frame["_stay_nights"].where(
        ~frame["is_canceled"], 0
    )
    result = frame.groupby("lead_time_band", observed=True, sort=True).agg(
        reservation_count=("is_canceled", "size"),
        cancellations=("is_canceled", "sum"),
        average_stay_nights=("_stay_nights", "mean"),
        realized_room_nights=("_realized_nights", "sum"),
    ).reset_index()
    result["reservation_count"] = result["reservation_count"].astype("int64")
    result["cancellations"] = result["cancellations"].astype("int64")
    result["cancellation_rate"] = (
        result["cancellations"] / result["reservation_count"]
    ).astype("float64")
    result["average_stay_nights"] = result["average_stay_nights"].astype("float64")
    result["realized_room_nights"] = result["realized_room_nights"].astype("int64")
    return result.loc[:, columns]
