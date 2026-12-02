"""Country-level sales performance analytics for prepared retail transactions."""

from __future__ import annotations

import math

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.retail_validation import validate_retail_sales

_COUNTRY_COLUMNS = (
    "country",
    "units_sold",
    "gross_revenue",
    "invoice_count",
    "customer_count",
    "average_order_value",
    "revenue_share",
)


def aggregate_country_performance(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate retail sales by non-empty country.

    Country labels are trimmed but otherwise preserved. Rows with missing or
    blank countries are excluded from this geographic summary. Revenue share
    is normalized over the included country groups only. Missing customer IDs
    do not remove sales rows and are excluded from distinct-customer counts.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if "country" not in dataframe.columns:
        raise DataContractError("Retail transactions must include a country column")

    sales = validate_retail_sales(dataframe)
    sales["country"] = dataframe["country"].astype("string").str.strip()
    sales = sales.loc[sales["country"].notna() & sales["country"].ne("")].copy()

    if sales.empty:
        return pd.DataFrame(
            {
                "country": pd.Series(dtype="string"),
                "units_sold": pd.Series(dtype="int64"),
                "gross_revenue": pd.Series(dtype="float64"),
                "invoice_count": pd.Series(dtype="int64"),
                "customer_count": pd.Series(dtype="int64"),
                "average_order_value": pd.Series(dtype="float64"),
                "revenue_share": pd.Series(dtype="float64"),
            }
        ).loc[:, list(_COUNTRY_COLUMNS)]

    if "customer_id" not in sales.columns:
        sales["customer_id"] = pd.Series(pd.NA, index=sales.index, dtype="Int64")

    grouped = sales.groupby("country", sort=True).agg(
        units_sold=("quantity", "sum"),
        gross_revenue=("revenue", "sum"),
        invoice_count=("invoice_no", "nunique"),
        customer_count=("customer_id", "nunique"),
    )
    grouped["average_order_value"] = (
        grouped["gross_revenue"] / grouped["invoice_count"]
    )
    total_revenue = float(grouped["gross_revenue"].sum())
    if not math.isfinite(total_revenue):
        raise DataContractError("total country revenue must be finite")
    grouped["revenue_share"] = (
        grouped["gross_revenue"] / total_revenue if total_revenue > 0 else 0.0
    )

    result = grouped.reset_index()
    result["country"] = result["country"].astype("string")
    for column in ("units_sold", "invoice_count", "customer_count"):
        result[column] = result[column].astype("int64")
    for column in ("gross_revenue", "average_order_value", "revenue_share"):
        result[column] = result[column].astype("float64")
    return result.sort_values(
        ["gross_revenue", "country"],
        ascending=[False, True],
        kind="mergesort",
    ).reset_index(drop=True).loc[:, list(_COUNTRY_COLUMNS)]
