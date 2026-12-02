"""Invoice-level basket and order economics for prepared retail transactions."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.retail_validation import validate_retail_sales

_INVOICE_COLUMNS = (
    "invoice_no",
    "invoice_date",
    "gross_revenue",
    "units_sold",
    "product_count",
    "line_count",
)


@dataclass(frozen=True, slots=True)
class OrderEconomicsSummary:
    """Immutable headline summary of invoice-level basket economics."""

    order_count: int
    total_gross_revenue: float
    average_order_value: float
    median_order_value: float
    average_units_per_order: float
    average_products_per_order: float


def _empty_invoices() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "invoice_no": pd.Series(dtype="string"),
            "invoice_date": pd.Series(dtype="datetime64[ns]"),
            "gross_revenue": pd.Series(dtype="float64"),
            "units_sold": pd.Series(dtype="int64"),
            "product_count": pd.Series(dtype="int64"),
            "line_count": pd.Series(dtype="int64"),
        }
    ).loc[:, list(_INVOICE_COLUMNS)]


def aggregate_invoice_performance(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate gross revenue and basket size for each distinct invoice."""
    sales = validate_retail_sales(dataframe)
    if sales.empty:
        return _empty_invoices()

    result = sales.groupby("invoice_no", sort=True).agg(
        invoice_date=("invoice_date", "min"),
        gross_revenue=("revenue", "sum"),
        units_sold=("quantity", "sum"),
        product_count=("stock_code", "nunique"),
        line_count=("stock_code", "size"),
    ).reset_index()
    if not result["gross_revenue"].map(isfinite).all():
        raise DataContractError("invoice gross revenue must be finite")
    result["invoice_no"] = result["invoice_no"].astype("string")
    result["gross_revenue"] = result["gross_revenue"].astype("float64")
    result["units_sold"] = result["units_sold"].astype("int64")
    result["product_count"] = result["product_count"].astype("int64")
    result["line_count"] = result["line_count"].astype("int64")
    return result.loc[:, list(_INVOICE_COLUMNS)].sort_values(
        ["invoice_date", "invoice_no"], kind="mergesort"
    ).reset_index(drop=True)


def summarize_order_economics(dataframe: pd.DataFrame) -> OrderEconomicsSummary:
    """Summarize order value and basket-size averages across distinct invoices."""
    invoices = aggregate_invoice_performance(dataframe)
    if invoices.empty:
        return OrderEconomicsSummary(0, 0.0, 0.0, 0.0, 0.0, 0.0)

    order_count = len(invoices)
    total_revenue = float(invoices["gross_revenue"].sum())
    if not isfinite(total_revenue):
        raise DataContractError("total order revenue must be finite")
    return OrderEconomicsSummary(
        order_count=order_count,
        total_gross_revenue=total_revenue,
        average_order_value=float(invoices["gross_revenue"].mean()),
        median_order_value=float(invoices["gross_revenue"].median()),
        average_units_per_order=float(invoices["units_sold"].mean()),
        average_products_per_order=float(invoices["product_count"].mean()),
    )
