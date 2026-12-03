"""Descriptive cancellation breakdowns for hospitality reservations."""

from __future__ import annotations

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.hospitality_lead_time import (
    DEFAULT_LEAD_TIME_EDGES,
    assign_lead_time_bands,
)

_CATEGORIES = ("deposit_type", "customer_type", "market_segment")


def aggregate_cancellation_behavior(
    dataframe: pd.DataFrame,
    lead_time_edges: tuple[int, ...] = DEFAULT_LEAD_TIME_EDGES,
) -> pd.DataFrame:
    """Return observed cancellation groups by lead-time, deposit, customer, and market."""
    required = {"lead_time", "is_canceled", *_CATEGORIES}
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = sorted(required - set(dataframe.columns))
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    columns = [
        "dimension", "group", "reservation_count",
        "cancellation_count", "cancellation_rate",
    ]
    if dataframe.empty:
        return pd.DataFrame(
            {
                "dimension": pd.Series(dtype="string"),
                "group": pd.Series(dtype="string"),
                "reservation_count": pd.Series(dtype="int64"),
                "cancellation_count": pd.Series(dtype="int64"),
                "cancellation_rate": pd.Series(dtype="float64"),
            }
        ).loc[:, columns]

    frame = dataframe.copy()
    frame["lead_time_band"] = assign_lead_time_bands(
        frame["lead_time"], lead_time_edges
    )
    results: list[pd.DataFrame] = []
    for dimension in ("lead_time_band", *_CATEGORIES):
        grouped = frame.groupby(dimension, dropna=False, sort=True, observed=True).agg(
            reservation_count=("is_canceled", "size"),
            cancellation_count=("is_canceled", "sum"),
        ).reset_index()
        grouped = grouped.rename(columns={dimension: "group"})
        grouped.insert(0, "dimension", dimension)
        grouped["group"] = grouped["group"].astype("string")
        grouped["reservation_count"] = grouped["reservation_count"].astype("int64")
        grouped["cancellation_count"] = grouped["cancellation_count"].astype("int64")
        grouped["cancellation_rate"] = (
            grouped["cancellation_count"] / grouped["reservation_count"]
        ).astype("float64")
        results.append(grouped.loc[:, columns])
    return pd.concat(results, ignore_index=True).loc[:, columns]
