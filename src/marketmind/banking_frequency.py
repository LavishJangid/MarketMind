"""Current-campaign contact-frequency conversion analysis."""

from __future__ import annotations

import pandas as pd

from marketmind.banking_metrics import _validate_prepared_bank_data

_CONTACT_FREQUENCY_COLUMNS = (
    "campaign_contacts",
    "contact_count",
    "subscriptions",
    "conversion_rate",
    "average_call_duration",
)


def aggregate_conversion_by_campaign_contacts(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate conversion outcomes by the exact current-campaign contact count."""
    _validate_prepared_bank_data(dataframe)
    if dataframe.empty:
        return pd.DataFrame(
            {
                "campaign_contacts": pd.Series(dtype="int64"),
                "contact_count": pd.Series(dtype="int64"),
                "subscriptions": pd.Series(dtype="int64"),
                "conversion_rate": pd.Series(dtype="float64"),
                "average_call_duration": pd.Series(dtype="float64"),
            }
        ).loc[:, list(_CONTACT_FREQUENCY_COLUMNS)]

    result = dataframe.groupby("campaign", sort=True).agg(
        contact_count=("subscribed", "size"),
        subscriptions=("subscribed", "sum"),
        average_call_duration=("duration", "mean"),
    ).reset_index()
    result = result.rename(columns={"campaign": "campaign_contacts"})
    result["campaign_contacts"] = result["campaign_contacts"].astype("int64")
    result["contact_count"] = result["contact_count"].astype("int64")
    result["subscriptions"] = result["subscriptions"].astype("int64")
    result["conversion_rate"] = (
        result["subscriptions"] / result["contact_count"]
    ).astype("float64")
    result["average_call_duration"] = result["average_call_duration"].astype("float64")
    return result.loc[:, list(_CONTACT_FREQUENCY_COLUMNS)].reset_index(drop=True)
