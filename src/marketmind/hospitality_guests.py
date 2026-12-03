"""Guest composition and repeat-guest descriptive analytics."""

from __future__ import annotations

import pandas as pd

from marketmind.errors import DataContractError

_GUEST_COLUMNS = ("adults", "children", "babies")


def aggregate_guest_composition(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate nullable guest counts by customer type and repeated-guest flag."""
    required = {
        "customer_type", "is_repeated_guest", "is_canceled",
        *_GUEST_COLUMNS, "stays_in_weekend_nights", "stays_in_week_nights",
    }
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = sorted(required - set(dataframe.columns))
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    columns = [
        "customer_type", "is_repeated_guest", "reservation_count",
        "adults", "children", "babies", "total_guests", "realized_room_nights",
    ]
    if dataframe.empty:
        return pd.DataFrame(
            {
                "customer_type": pd.Series(dtype="string"),
                "is_repeated_guest": pd.Series(dtype="bool"),
                "reservation_count": pd.Series(dtype="int64"),
                "adults": pd.Series(dtype="Int64"),
                "children": pd.Series(dtype="Int64"),
                "babies": pd.Series(dtype="Int64"),
                "total_guests": pd.Series(dtype="Int64"),
                "realized_room_nights": pd.Series(dtype="int64"),
            }
        ).loc[:, columns]
    frame = dataframe.copy()
    confirmed = ~frame["is_canceled"]
    frame["_total_guests"] = frame.loc[:, list(_GUEST_COLUMNS)].sum(
        axis=1, min_count=1
    )
    nights = frame["stays_in_weekend_nights"] + frame["stays_in_week_nights"]
    frame["_realized_nights"] = nights.where(confirmed, 0)
    result = frame.groupby(
        ["customer_type", "is_repeated_guest"], dropna=False, sort=True
    ).agg(
        reservation_count=("is_canceled", "size"),
        adults=("adults", lambda values: values.sum(min_count=1)),
        children=("children", lambda values: values.sum(min_count=1)),
        babies=("babies", lambda values: values.sum(min_count=1)),
        total_guests=("_total_guests", lambda values: values.sum(min_count=1)),
        realized_room_nights=("_realized_nights", "sum"),
    ).reset_index()
    result["reservation_count"] = result["reservation_count"].astype("int64")
    for column in ("adults", "children", "babies", "total_guests"):
        result[column] = result[column].astype("Int64")
    result["realized_room_nights"] = result["realized_room_nights"].astype("int64")
    return result.loc[:, columns]
