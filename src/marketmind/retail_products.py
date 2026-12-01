"""Product-level performance metrics for prepared retail transactions."""

from __future__ import annotations

import pandas as pd

from marketmind.retail_validation import validate_retail_sales

_PRODUCT_COLUMNS = (
    "stock_code",
    "description",
    "units_sold",
    "gross_revenue",
    "invoice_count",
    "average_selling_price",
)


def _representative_description(descriptions: pd.Series) -> str | None:
    """Choose the most common non-empty description, breaking ties alphabetically."""
    values = descriptions.dropna().astype("string").str.strip()
    values = values[values.ne("")]
    if values.empty:
        return None
    counts = values.value_counts()
    most_common = counts[counts.eq(counts.max())].index.astype(str).tolist()
    return sorted(most_common)[0]


def aggregate_product_performance(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Aggregate units, revenue, distinct invoices, and weighted price by stock code.

    Product identity is stock_code. Description is selected as the most
    frequent non-empty description; ties are resolved alphabetically. Weighted
    average selling price is gross revenue divided by units sold. Results are
    ordered by revenue descending, units descending, then stock code ascending.
    """
    sales = validate_retail_sales(dataframe)
    if "description" in dataframe.columns:
        sales["description"] = dataframe["description"].astype("string")
    else:
        sales["description"] = pd.Series(pd.NA, index=sales.index, dtype="string")

    if sales.empty:
        return pd.DataFrame(
            {
                "stock_code": pd.Series(dtype="string"),
                "description": pd.Series(dtype="string"),
                "units_sold": pd.Series(dtype="int64"),
                "gross_revenue": pd.Series(dtype="float64"),
                "invoice_count": pd.Series(dtype="int64"),
                "average_selling_price": pd.Series(dtype="float64"),
            }
        ).loc[:, list(_PRODUCT_COLUMNS)]

    rows = []
    for stock_code, group in sales.groupby("stock_code", sort=True):
        units = int(group["quantity"].sum())
        revenue = float(group["revenue"].sum())
        rows.append(
            {
                "stock_code": stock_code,
                "description": _representative_description(group["description"]),
                "units_sold": units,
                "gross_revenue": revenue,
                "invoice_count": int(group["invoice_no"].nunique()),
                "average_selling_price": revenue / units,
            }
        )

    result = pd.DataFrame(rows, columns=list(_PRODUCT_COLUMNS))
    result["stock_code"] = result["stock_code"].astype("string")
    result["description"] = result["description"].astype("string")
    result["units_sold"] = result["units_sold"].astype("int64")
    result["gross_revenue"] = result["gross_revenue"].astype("float64")
    result["invoice_count"] = result["invoice_count"].astype("int64")
    result["average_selling_price"] = result["average_selling_price"].astype("float64")
    return result.sort_values(
        ["gross_revenue", "units_sold", "stock_code"],
        ascending=[False, False, True],
        kind="mergesort",
    ).reset_index(drop=True)
