"""Calendar-ordered hospitality booking demand patterns."""

from __future__ import annotations

import pandas as pd

from marketmind.errors import DataContractError

_MONTH_ORDER = {
    month: index
    for index, month in enumerate(
        (
            "January", "February", "March", "April", "May", "June",
            "July", "August", "September", "October", "November", "December",
        ),
        start=1,
    )
}


def aggregate_hospitality_monthly_demand(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate observed hotel/year/month groups without synthesizing missing months."""
    required = {
        "hotel", "arrival_date_year", "arrival_date_month",
        "is_canceled", "stays_in_weekend_nights", "stays_in_week_nights",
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
        "hotel", "arrival_date_year", "arrival_date_month",
        "reservation_count", "cancellations", "confirmed_reservations",
        "realized_room_nights",
    ]
    if dataframe.empty:
        return pd.DataFrame(
            {
                "hotel": pd.Series(dtype="string"),
                "arrival_date_year": pd.Series(dtype="int64"),
                "arrival_date_month": pd.Series(dtype="string"),
                "reservation_count": pd.Series(dtype="int64"),
                "cancellations": pd.Series(dtype="int64"),
                "confirmed_reservations": pd.Series(dtype="int64"),
                "realized_room_nights": pd.Series(dtype="int64"),
            }
        ).loc[:, columns]
    frame = dataframe.copy()
    frame["_confirmed"] = ~frame["is_canceled"]
    nights = frame["stays_in_weekend_nights"] + frame["stays_in_week_nights"]
    frame["_realized_nights"] = nights.where(frame["_confirmed"], 0)
    result = frame.groupby(
        ["hotel", "arrival_date_year", "arrival_date_month"],
        dropna=False,
        sort=True,
    ).agg(
        reservation_count=("is_canceled", "size"),
        cancellations=("is_canceled", "sum"),
        confirmed_reservations=("_confirmed", "sum"),
        realized_room_nights=("_realized_nights", "sum"),
    ).reset_index()
    result["_month_order"] = result["arrival_date_month"].map(_MONTH_ORDER)
    return result.sort_values(
        ["hotel", "arrival_date_year", "_month_order"],
        kind="mergesort",
    ).drop(columns="_month_order").reset_index(drop=True).loc[:, columns]
