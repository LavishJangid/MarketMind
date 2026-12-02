"""Repeat-purchase behavior metrics for identified retail customers."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from marketmind.retail_validation import validate_retail_sales

_FREQUENCY_COLUMNS = ("invoice_frequency", "customer_count", "customer_share")


@dataclass(frozen=True, slots=True)
class RepeatPurchaseSummary:
    """Immutable repeat-purchase summary for identified customers only."""

    identified_customer_count: int
    one_time_customer_count: int
    repeat_customer_count: int
    repeat_customer_rate: float
    average_invoices_per_customer: float
    repeat_customer_revenue: float
    repeat_revenue_share: float


def _customer_invoice_metrics(dataframe: pd.DataFrame) -> pd.DataFrame:
    sales = validate_retail_sales(dataframe, require_customer_id=True)
    identified = sales.loc[sales["customer_id"].notna()]
    if identified.empty:
        return pd.DataFrame(
            {
                "customer_id": pd.Series(dtype="Int64"),
                "invoice_frequency": pd.Series(dtype="int64"),
                "customer_revenue": pd.Series(dtype="float64"),
            }
        )
    return identified.groupby("customer_id", sort=True).agg(
        invoice_frequency=("invoice_no", "nunique"),
        customer_revenue=("revenue", "sum"),
    ).reset_index()


def _empty_frequency() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_frequency": pd.Series(dtype="int64"),
            "customer_count": pd.Series(dtype="int64"),
            "customer_share": pd.Series(dtype="float64"),
        }
    ).loc[:, list(_FREQUENCY_COLUMNS)]


def aggregate_customer_purchase_frequency(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Return the distribution of identified customers by distinct invoice count."""
    customer_metrics = _customer_invoice_metrics(dataframe)
    if customer_metrics.empty:
        return _empty_frequency()

    result = (
        customer_metrics.groupby("invoice_frequency", sort=True)
        .size()
        .rename("customer_count")
        .reset_index()
    )
    total_customers = len(customer_metrics)
    result["invoice_frequency"] = result["invoice_frequency"].astype("int64")
    result["customer_count"] = result["customer_count"].astype("int64")
    result["customer_share"] = result["customer_count"] / total_customers
    return result.loc[:, list(_FREQUENCY_COLUMNS)].reset_index(drop=True)


def summarize_repeat_purchase_behavior(dataframe: pd.DataFrame) -> RepeatPurchaseSummary:
    """Summarize one-time and repeat customers using distinct invoice counts."""
    customer_metrics = _customer_invoice_metrics(dataframe)
    if customer_metrics.empty:
        return RepeatPurchaseSummary(0, 0, 0, 0.0, 0.0, 0.0, 0.0)

    repeat_mask = customer_metrics["invoice_frequency"].gt(1)
    customer_count = len(customer_metrics)
    repeat_count = int(repeat_mask.sum())
    total_customer_revenue = float(customer_metrics["customer_revenue"].sum())
    repeat_revenue = float(
        customer_metrics.loc[repeat_mask, "customer_revenue"].sum()
    )
    return RepeatPurchaseSummary(
        identified_customer_count=customer_count,
        one_time_customer_count=customer_count - repeat_count,
        repeat_customer_count=repeat_count,
        repeat_customer_rate=repeat_count / customer_count,
        average_invoices_per_customer=float(
            customer_metrics["invoice_frequency"].mean()
        ),
        repeat_customer_revenue=repeat_revenue,
        repeat_revenue_share=(
            repeat_revenue / total_customer_revenue
            if total_customer_revenue > 0
            else 0.0
        ),
    )
