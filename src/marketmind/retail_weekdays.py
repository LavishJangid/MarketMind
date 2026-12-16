"""Weekday sales aggregation for prepared retail transactions."""

from __future__ import annotations

from calendar import day_name

import pandas as pd

from marketmind.retail_validation import validate_retail_sales

_WEEKDAY_COLUMNS = (
    "weekday_number",
    "weekday_name",
    "gross_revenue",
    "units_sold",
    "invoice_count",
    "average_order_value",
)


def _empty_weekday_sales() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "weekday_number": pd.Series(dtype="int64"),
            "weekday_name": pd.Series(dtype="string"),
            "gross_revenue": pd.Series(dtype="float64"),
            "units_sold": pd.Series(dtype="int64"),
            "invoice_count": pd.Series(dtype="int64"),
            "average_order_value": pd.Series(dtype="float64"),
        }
    ).loc[:, list(_WEEKDAY_COLUMNS)]


def aggregate_weekday_sales(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate sales by observed weekday in Monday-to-Sunday order."""
    sales = validate_retail_sales(dataframe)
    if sales.empty:
        return _empty_weekday_sales()

    sales = sales.assign(weekday_number=sales["invoice_date"].dt.day_of_week)
    result = sales.groupby("weekday_number", sort=True).agg(
        gross_revenue=("revenue", "sum"),
        units_sold=("quantity", "sum"),
        invoice_count=("invoice_no", "nunique"),
    ).reset_index()
    result["weekday_number"] = result["weekday_number"].astype("int64")
    result["weekday_name"] = result["weekday_number"].map(
        lambda weekday: day_name[int(weekday)]
    ).astype("string")
    result["gross_revenue"] = result["gross_revenue"].astype("float64")
    result["units_sold"] = result["units_sold"].astype("int64")
    result["invoice_count"] = result["invoice_count"].astype("int64")
    result["average_order_value"] = (
        result["gross_revenue"] / result["invoice_count"]
    ).astype("float64")
    return result.loc[:, list(_WEEKDAY_COLUMNS)].reset_index(drop=True)
