"""Customer-level Recency, Frequency, and Monetary metrics for retail sales."""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.retail_validation import validate_retail_sales

_RFM_COLUMNS = (
    "customer_id",
    "first_purchase_date",
    "last_purchase_date",
    "recency_days",
    "frequency",
    "monetary_value",
)


def _empty_rfm() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "customer_id": pd.Series(dtype="Int64"),
            "first_purchase_date": pd.Series(dtype="datetime64[ns]"),
            "last_purchase_date": pd.Series(dtype="datetime64[ns]"),
            "recency_days": pd.Series(dtype="int64"),
            "frequency": pd.Series(dtype="int64"),
            "monetary_value": pd.Series(dtype="float64"),
        }
    ).loc[:, list(_RFM_COLUMNS)]


def _analysis_timestamp(value: date | datetime | pd.Timestamp | str) -> pd.Timestamp:
    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise DataContractError("analysis_date must be a valid date or timestamp") from error
    if pd.isna(timestamp) or timestamp.tzinfo is not None:
        raise DataContractError("analysis_date must be a valid timezone-naive date")
    return timestamp.normalize()


def calculate_customer_rfm(
    dataframe: pd.DataFrame,
    analysis_date: date | datetime | pd.Timestamp | str | None = None,
) -> pd.DataFrame:
    """Calculate raw RFM metrics for customers with valid customer identifiers.

    Recency is the whole-day difference between the analysis date and the
    customer's latest purchase date. Frequency counts distinct invoices.
    Monetary value is total gross line revenue. If no analysis date is supplied,
    the maximum transaction date is used (so the latest customer's recency is
    zero). Missing or invalid customer IDs are excluded, never fabricated.

    Quantile scores are intentionally not assigned: small samples and tied
    values can create misleading or unstable customer segments.
    """
    sales = validate_retail_sales(dataframe, require_customer_id=True)
    if sales.empty:
        if analysis_date is not None:
            _analysis_timestamp(analysis_date)
        return _empty_rfm()

    latest_transaction = sales["invoice_date"].max().normalize()
    reference_date = (
        latest_transaction
        if analysis_date is None
        else _analysis_timestamp(analysis_date)
    )
    if reference_date < latest_transaction:
        raise DataContractError("analysis_date cannot be earlier than the latest transaction")

    identified = sales.loc[sales["customer_id"].notna()].copy()
    if identified.empty:
        return _empty_rfm()

    grouped = identified.groupby("customer_id", sort=True).agg(
        first_purchase_date=("invoice_date", "min"),
        last_purchase_date=("invoice_date", "max"),
        frequency=("invoice_no", "nunique"),
        monetary_value=("revenue", "sum"),
    )
    grouped["recency_days"] = (
        reference_date - grouped["last_purchase_date"].dt.normalize()
    ).dt.days
    result = grouped.reset_index().loc[:, list(_RFM_COLUMNS)]
    result["customer_id"] = result["customer_id"].astype("Int64")
    result["recency_days"] = result["recency_days"].astype("int64")
    result["frequency"] = result["frequency"].astype("int64")
    result["monetary_value"] = result["monetary_value"].astype("float64")
    return result.sort_values("customer_id", kind="mergesort").reset_index(drop=True)
