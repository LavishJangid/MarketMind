"""Retail transaction preparation for the UCI Online Retail dataset."""

from __future__ import annotations

import re

import pandas as pd

from marketmind.errors import DataContractError

_COLUMN_ALIASES = {
    "invoiceno": "invoice_no",
    "stockcode": "stock_code",
    "invoicedate": "invoice_date",
    "unitprice": "unit_price",
    "customerid": "customer_id",
}
_REQUIRED_COLUMNS = (
    "invoice_no",
    "stock_code",
    "quantity",
    "invoice_date",
    "unit_price",
)
_OUTPUT_COLUMNS = (
    "invoice_no",
    "stock_code",
    "description",
    "quantity",
    "invoice_date",
    "unit_price",
    "customer_id",
    "country",
)


def _normalize_column_name(name: object) -> str:
    """Convert a source header to a stable snake_case name."""
    if not isinstance(name, str) or not name.strip():
        raise DataContractError("Retail DataFrame column names must be non-empty strings")
    normalized = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return _COLUMN_ALIASES.get(normalized, normalized)


def prepare_retail_transactions(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Clean UCI Online Retail transactions into a consistent sales DataFrame.

    Required source fields are InvoiceNo, StockCode, Quantity, InvoiceDate,
    and UnitPrice (column matching is case-insensitive and ignores separators).
    Description, CustomerID, and Country are optional; absent optional fields
    are represented as missing values.

    Rows are removed when invoice/stock identifiers are missing, the date or
    numeric fields cannot be parsed, quantity or unit price is non-positive,
    or the invoice number denotes a cancellation (starts with C, ignoring case).
    Missing descriptions and customer IDs are retained. Customer IDs that are
    not positive integral numeric values become missing, rather than causing
    the transaction to be discarded. Country is retained as supplied.

    Extra source columns are ignored. Output columns and order are stable, row
    order is preserved, and the caller's DataFrame is never modified.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")

    normalized_names = [_normalize_column_name(name) for name in dataframe.columns]
    if len(set(normalized_names)) != len(normalized_names):
        raise DataContractError(
            "Retail DataFrame column names must be unique after normalization"
        )

    source = dataframe.copy(deep=True)
    source.columns = normalized_names
    missing = tuple(column for column in _REQUIRED_COLUMNS if column not in source.columns)
    if missing:
        raise DataContractError(
            "Retail DataFrame is missing required columns: " + ", ".join(missing)
        )

    for column in _OUTPUT_COLUMNS:
        if column not in source.columns:
            source[column] = pd.NA

    result = source.loc[:, list(_OUTPUT_COLUMNS)].copy()
    result["invoice_no"] = result["invoice_no"].astype("string").str.strip()
    result["stock_code"] = result["stock_code"].astype("string").str.strip()
    result["description"] = result["description"].astype("string")
    result["country"] = result["country"].astype("string").str.strip()

    result["invoice_date"] = pd.to_datetime(
        result["invoice_date"], errors="coerce", dayfirst=True
    )
    quantity = pd.to_numeric(result["quantity"], errors="coerce")
    unit_price = pd.to_numeric(result["unit_price"], errors="coerce")
    customer_id = pd.to_numeric(result["customer_id"], errors="coerce")

    valid_customer_id = (
        customer_id.notna()
        & customer_id.gt(0)
        & customer_id.mod(1).eq(0)
    )
    result["customer_id"] = customer_id.where(valid_customer_id).astype("Int64")

    valid_rows = (
        result["invoice_no"].notna()
        & result["invoice_no"].ne("")
        & result["stock_code"].notna()
        & result["stock_code"].ne("")
        & result["invoice_date"].notna()
        & quantity.notna()
        & quantity.gt(0)
        & quantity.mod(1).eq(0)
        & unit_price.notna()
        & unit_price.gt(0)
        & ~result["invoice_no"].str.upper().str.startswith("C", na=False)
    )

    result = result.loc[valid_rows].copy()
    result["quantity"] = quantity.loc[valid_rows].astype("int64")
    result["unit_price"] = unit_price.loc[valid_rows].astype("float64")
    return result.reset_index(drop=True)
