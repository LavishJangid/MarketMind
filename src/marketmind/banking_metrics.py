"""Descriptive campaign response metrics for prepared bank marketing data."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

from marketmind.errors import DataContractError

_SEGMENT_DIMENSIONS = (
    "job",
    "marital",
    "education",
    "contact",
    "month",
    "poutcome",
    "default",
    "housing",
    "loan",
)
_REQUIRED_COLUMNS = ("duration", "campaign", "subscribed", *_SEGMENT_DIMENSIONS)


@dataclass(frozen=True, slots=True)
class BankCampaignSummary:
    """Immutable headline metrics for the prepared campaign dataset."""

    contact_count: int
    subscriptions: int
    conversion_rate: float
    average_call_duration: float
    median_call_duration: float
    average_campaign_contacts: float


def _validate_prepared_bank_data(dataframe: pd.DataFrame) -> None:
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = [column for column in _REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing:
        raise DataContractError(
            "Prepared Bank Marketing DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    if not is_bool_dtype(dataframe["subscribed"].dtype):
        raise DataContractError("Prepared Bank Marketing subscribed column must be boolean")
    for column in ("duration", "campaign"):
        if not is_numeric_dtype(dataframe[column].dtype):
            raise DataContractError(
                f"Prepared Bank Marketing column {column!r} must be numeric"
            )
        if dataframe[column].isna().any() or dataframe[column].lt(0).any():
            raise DataContractError(
                f"Prepared Bank Marketing column {column!r} must be non-negative"
            )


def summarize_bank_campaign(dataframe: pd.DataFrame) -> BankCampaignSummary:
    """Calculate overall contact, conversion, duration, and campaign metrics."""
    _validate_prepared_bank_data(dataframe)
    if dataframe.empty:
        return BankCampaignSummary(0, 0, 0.0, 0.0, 0.0, 0.0)

    contact_count = len(dataframe)
    subscriptions = int(dataframe["subscribed"].sum())
    return BankCampaignSummary(
        contact_count=contact_count,
        subscriptions=subscriptions,
        conversion_rate=subscriptions / contact_count,
        average_call_duration=float(dataframe["duration"].mean()),
        median_call_duration=float(dataframe["duration"].median()),
        average_campaign_contacts=float(dataframe["campaign"].mean()),
    )


def aggregate_campaign_by_segment(
    dataframe: pd.DataFrame,
    dimension: str = "job",
) -> pd.DataFrame:
    """Aggregate contact and conversion metrics by an allowlisted category."""
    _validate_prepared_bank_data(dataframe)
    if dimension not in _SEGMENT_DIMENSIONS:
        raise DataContractError(
            "dimension must be one of: " + ", ".join(_SEGMENT_DIMENSIONS)
        )
    columns = (
        "segment",
        "contact_count",
        "subscriptions",
        "conversion_rate",
        "average_call_duration",
    )
    if dataframe.empty:
        return pd.DataFrame(
            {
                "segment": pd.Series(dtype="string"),
                "contact_count": pd.Series(dtype="int64"),
                "subscriptions": pd.Series(dtype="int64"),
                "conversion_rate": pd.Series(dtype="float64"),
                "average_call_duration": pd.Series(dtype="float64"),
            }
        ).loc[:, list(columns)]

    result = dataframe.groupby(dimension, dropna=False, sort=True).agg(
        contact_count=("subscribed", "size"),
        subscriptions=("subscribed", "sum"),
        average_call_duration=("duration", "mean"),
    ).reset_index()
    result = result.rename(columns={dimension: "segment"})
    result["segment"] = result["segment"].astype("string")
    result["contact_count"] = result["contact_count"].astype("int64")
    result["subscriptions"] = result["subscriptions"].astype("int64")
    result["conversion_rate"] = (
        result["subscriptions"] / result["contact_count"]
    ).astype("float64")
    result["average_call_duration"] = result["average_call_duration"].astype("float64")
    return result.loc[:, list(columns)].sort_values(
        ["contact_count", "segment"],
        ascending=[False, True],
        kind="mergesort",
    ).reset_index(drop=True)
