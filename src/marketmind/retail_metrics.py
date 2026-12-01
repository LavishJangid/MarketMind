"""Sales KPIs and time-based revenue aggregations for prepared retail transactions."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from marketmind.retail_validation import validate_retail_sales


@dataclass(frozen=True, slots=True)
class RetailSalesSummary:
    """Immutable headline KPIs for a set of retail sales transactions."""

    gross_revenue: float
    units_sold: int
    invoice_count: int
    product_count: int
    average_order_value: float


def summarize_retail_sales(dataframe: pd.DataFrame) -> RetailSalesSummary:
    """Calculate revenue, units, distinct invoices/products, and average order value.

    Gross revenue is the sum of quantity multiplied by unit price for every
    transaction line. Average order value divides gross revenue by the number
    of distinct invoices. Empty input returns zero for every metric.
    """
    sales = validate_retail_sales(dataframe)
    revenue = float(sales["revenue"].sum())
    invoice_count = int(sales["invoice_no"].nunique())
    return RetailSalesSummary(
        gross_revenue=revenue,
        units_sold=int(sales["quantity"].sum()),
        invoice_count=invoice_count,
        product_count=int(sales["stock_code"].nunique()),
        average_order_value=revenue / invoice_count if invoice_count else 0.0,
    )


def _aggregate_sales_by_period(dataframe: pd.DataFrame, period: str) -> pd.DataFrame:
    sales = validate_retail_sales(dataframe)
    if period == "day":
        sales["period"] = sales["invoice_date"].dt.normalize()
        period_name = "date"
    else:
        sales["period"] = sales["invoice_date"].dt.to_period("M").dt.to_timestamp()
        period_name = "month"

    columns = [
        period_name,
        "gross_revenue",
        "units_sold",
        "invoice_count",
        "average_order_value",
    ]
    if sales.empty:
        return pd.DataFrame(columns=columns).astype(
            {
                period_name: "datetime64[ns]",
                "gross_revenue": "float64",
                "units_sold": "int64",
                "invoice_count": "int64",
                "average_order_value": "float64",
            }
        )

    grouped = sales.groupby("period", sort=True).agg(
        gross_revenue=("revenue", "sum"),
        units_sold=("quantity", "sum"),
        invoice_count=("invoice_no", "nunique"),
    )
    grouped["average_order_value"] = grouped["gross_revenue"] / grouped["invoice_count"]
    grouped = grouped.reset_index().rename(columns={"period": period_name})
    grouped["gross_revenue"] = grouped["gross_revenue"].astype("float64")
    grouped["units_sold"] = grouped["units_sold"].astype("int64")
    grouped["invoice_count"] = grouped["invoice_count"].astype("int64")
    grouped["average_order_value"] = grouped["average_order_value"].astype("float64")
    return grouped


def aggregate_daily_sales(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate gross revenue, units, invoices, and average order value by day."""
    return _aggregate_sales_by_period(dataframe, "day")


def aggregate_monthly_sales(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate gross revenue, units, invoices, and average order value by month."""
    return _aggregate_sales_by_period(dataframe, "month")
