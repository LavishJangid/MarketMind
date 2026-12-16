"""Weekly and calendar-month retail demand aggregations."""

from __future__ import annotations

import pandas as pd

from marketmind.retail_validation import validate_retail_sales


def _empty_period_frame(period_column: str) -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            period_column,
            "gross_revenue",
            "units_sold",
            "invoice_count",
            "average_order_value",
        ]
    ).astype(
        {
            period_column: "datetime64[ns]" if period_column == "week_start" else "int64",
            "gross_revenue": "float64",
            "units_sold": "int64",
            "invoice_count": "int64",
            "average_order_value": "float64",
        }
    )


def aggregate_weekly_sales(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate sales into Monday-start calendar weeks.

    Weeks are anchored to Monday and identified by their start date. Only
    observed weeks are returned; missing weeks are not synthesized.
    """
    sales = validate_retail_sales(dataframe)
    if sales.empty:
        return _empty_period_frame("week_start")

    sales["week_start"] = sales["invoice_date"].dt.to_period("W-SUN").dt.start_time
    grouped = sales.groupby("week_start", sort=True).agg(
        gross_revenue=("revenue", "sum"),
        units_sold=("quantity", "sum"),
        invoice_count=("invoice_no", "nunique"),
    )
    grouped["average_order_value"] = grouped["gross_revenue"] / grouped["invoice_count"]
    result = grouped.reset_index()
    result["gross_revenue"] = result["gross_revenue"].astype("float64")
    result["units_sold"] = result["units_sold"].astype("int64")
    result["invoice_count"] = result["invoice_count"].astype("int64")
    result["average_order_value"] = result["average_order_value"].astype("float64")
    return result


def aggregate_month_of_year_sales(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate sales by calendar month across all observed years.

    This descriptive view compares observed January-to-December totals across
    the supplied history. It does not adjust for partial years, inflation,
    promotions, or changing business exposure and must not be interpreted as
    a causal seasonal effect.
    """
    sales = validate_retail_sales(dataframe)
    columns = [
        "month",
        "month_name",
        "gross_revenue",
        "units_sold",
        "invoice_count",
        "average_order_value",
    ]
    if sales.empty:
        return pd.DataFrame(columns=columns).astype(
            {
                "month": "int64",
                "month_name": "string",
                "gross_revenue": "float64",
                "units_sold": "int64",
                "invoice_count": "int64",
                "average_order_value": "float64",
            }
        )

    sales["month"] = sales["invoice_date"].dt.month.astype("int64")
    grouped = sales.groupby("month", sort=True).agg(
        gross_revenue=("revenue", "sum"),
        units_sold=("quantity", "sum"),
        invoice_count=("invoice_no", "nunique"),
    )
    grouped["average_order_value"] = grouped["gross_revenue"] / grouped["invoice_count"]
    result = grouped.reset_index()
    month_values = result["month"].astype("string").str.zfill(2)
    month_names = pd.to_datetime(month_values, format="%m").dt.month_name()
    result["month_name"] = month_names.astype("string")
    result = result.loc[:, columns]
    result["gross_revenue"] = result["gross_revenue"].astype("float64")
    result["units_sold"] = result["units_sold"].astype("int64")
    result["invoice_count"] = result["invoice_count"].astype("int64")
    result["average_order_value"] = result["average_order_value"].astype("float64")
    return result
