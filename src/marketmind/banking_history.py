"""Previous campaign-contact history analytics for prepared Bank Marketing data."""

from __future__ import annotations

import pandas as pd

from marketmind.banking_metrics import _validate_prepared_bank_data

_HISTORY_COLUMNS = (
    "previous_contact_status",
    "contact_count",
    "subscriptions",
    "conversion_rate",
    "average_campaign_contacts",
)
_STATUS_ORDER = (
    "never_contacted",
    "previous_success",
    "previous_failure",
    "previous_other",
    "previous_unknown",
    "inconsistent_history",
)


def _history_status(row: pd.Series) -> str:
    previous = int(row["previous"])
    days_since = int(row["pdays"])
    outcome = str(row["poutcome"])
    if previous == 0 and days_since == -1 and outcome == "unknown":
        return "never_contacted"
    if previous > 0 and days_since >= 0 and outcome in {
        "success",
        "failure",
        "other",
        "unknown",
    }:
        return f"previous_{outcome}"
    return "inconsistent_history"


def aggregate_by_previous_contact_outcome(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate current campaign conversion by explicit previous-contact history.

    The never-contacted group requires previous=0, pdays=-1, and unknown
    previous outcome. Contradictory sentinel combinations remain visible in
    an inconsistent-history group instead of being silently reassigned.
    """
    _validate_prepared_bank_data(dataframe)
    if dataframe.empty:
        return pd.DataFrame(
            {
                "previous_contact_status": pd.Series(dtype="string"),
                "contact_count": pd.Series(dtype="int64"),
                "subscriptions": pd.Series(dtype="int64"),
                "conversion_rate": pd.Series(dtype="float64"),
                "average_campaign_contacts": pd.Series(dtype="float64"),
            }
        ).loc[:, list(_HISTORY_COLUMNS)]

    working = dataframe.assign(
        previous_contact_status=dataframe.apply(_history_status, axis=1)
    )
    result = working.groupby("previous_contact_status", sort=False).agg(
        contact_count=("subscribed", "size"),
        subscriptions=("subscribed", "sum"),
        average_campaign_contacts=("campaign", "mean"),
    ).reset_index()
    result["contact_count"] = result["contact_count"].astype("int64")
    result["subscriptions"] = result["subscriptions"].astype("int64")
    result["conversion_rate"] = (
        result["subscriptions"] / result["contact_count"]
    ).astype("float64")
    result["average_campaign_contacts"] = result[
        "average_campaign_contacts"
    ].astype("float64")
    result["_order"] = result["previous_contact_status"].map(
        {status: index for index, status in enumerate(_STATUS_ORDER)}
    )
    return (
        result.sort_values("_order", kind="mergesort")
        .drop(columns="_order")
        .loc[:, list(_HISTORY_COLUMNS)]
        .reset_index(drop=True)
    )
