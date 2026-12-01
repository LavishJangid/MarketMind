"""Sales KPIs and time-based revenue aggregations for prepared retail transactions."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import pandas as pd
from pandas.api.types import is_bool_dtype

from marketmind.errors import DataContractError

_REQUIRED_COLUMNS = ("invoice_no", "stock_code", "quantity", "invoice_date", "unit_price")


@dataclass(frozen=True, slots=True)
class RetailSalesSummary:
    """Immutable headline KPIs for a set of retail sales transactions."""

    gross_revenue: float
    units_sold: int
    invoice_count: int
    product_count: int
    average_order_value: float


def _validated_sales(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Return a validated copy of prepared retail transactions."""
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if not dataframe.columns.is_unique:
        raise DataContractError("Retail transaction columns must be unique")
    if any(not isinstance(column, str) or not column.strip() for column in dataframe.columns):
        raise DataContractError("Retail transaction column names must be non-empty strings")

    missing = [column for column in _REQUIRED_COLUMNS if column not in dataframe.columns]
    if missing:
        raise DataContractError("Retail transactions are missing columns: " + ", ".join(missing))

    result = dataframe.loc[:, list(_REQUIRED_COLUMNS)].copy()
    for column in ("invoice_no", "stock_code"):
        result[column] = result[column].astype("string").str.strip()
        if result[column].isna().any() or result[column].eq("").any():
            raise DataContractError(f"{column} must contain non-empty values")

    if result["invoice_date"].isna().any():
        raise DataContractError("invoice_date must not contain missing values")
    dates = pd.to_datetime(result["invoice_date"], errors="coerce")
    if dates.isna().any():
        raise DataContractError("invoice_date must contain valid timestamps")
    result["invoice_date"] = dates

    for column in ("quantity", "unit_price"):
        if is_bool_dtype(result[column].dtype):
            raise DataContractError(f"{column} must contain numeric values, not booleans")
        values = pd.to_numeric(result[column], errors="coerce")
        if values.isna().any() or not values.map(isfinite).all():
            raise DataContractError(f"{column} must contain finite numeric values")
        if (values <= 0).any():
            raise DataContractError(f"{column} must contain positive values")
        if column == "quantity" and (values % 1 != 0).any():
            raise DataContractError("quantity must contain whole numbers")
        result[column] = values

    result["revenue"] = result["quantity"] * result["unit_price"]
    if not result["revenue"].map(isfinite).all():
        raise DataContractError("line revenue must be finite")
    return result


def summarize_retail_sales(dataframe: pd.DataFrame) -> RetailSalesSummary:
    """Calculate revenue, units, distinct invoices/products, and average order value.

    Gross revenue is the sum of quantity multiplied by unit price for every
    transaction line. Average order value divides gross revenue by the number
    of distinct invoices. Empty input returns zero for every metric.
    """
    sales = _validated_sales(dataframe)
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
    sales = _validated_sales(dataframe)
    if period == "day":
        sales["period"] = sales["invoice_date"].dt.normalize()
        period_name = "date"
    else:
        sales["period"] = sales["invoice_date"].dt.to_period("M").dt.to_timestamp()
        period_name = "month"

    if sales.empty:
        return pd.DataFrame(
            columns=[
                period_name,
                "gross_revenue",
                "units_sold",
                "invoice_count",
                "average_order_value",
            ]
        ).astype(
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
