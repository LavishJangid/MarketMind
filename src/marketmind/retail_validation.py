"""Shared validation for prepared retail sales transaction DataFrames."""

from __future__ import annotations

from math import isfinite

import pandas as pd
from pandas.api.types import is_bool_dtype

from marketmind.errors import DataContractError

_REQUIRED_COLUMNS = ("invoice_no", "stock_code", "quantity", "invoice_date", "unit_price")


def validate_retail_sales(
    dataframe: pd.DataFrame, *, require_customer_id: bool = False
) -> pd.DataFrame:
    """Return a validated copy of prepared positive-sale transactions.

    The caller must supply the five prepared transaction fields. Customer IDs
    are retained as nullable positive integers when present; invalid IDs become
    missing. Set require_customer_id when a customer-level analysis needs the
    field to exist. A computed revenue column contains quantity × unit price.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    if not dataframe.columns.is_unique:
        raise DataContractError("Retail transaction columns must be unique")
    if any(not isinstance(column, str) or not column.strip() for column in dataframe.columns):
        raise DataContractError("Retail transaction column names must be non-empty strings")

    required = list(_REQUIRED_COLUMNS)
    if require_customer_id:
        required.append("customer_id")
    missing = [column for column in required if column not in dataframe.columns]
    if missing:
        raise DataContractError("Retail transactions are missing columns: " + ", ".join(missing))

    selected = list(_REQUIRED_COLUMNS)
    if "customer_id" in dataframe.columns:
        selected.append("customer_id")
    result = dataframe.loc[:, selected].copy()

    for column in ("invoice_no", "stock_code"):
        result[column] = result[column].astype("string").str.strip()
        if result[column].isna().any() or result[column].eq("").any():
            raise DataContractError(f"{column} must contain non-empty values")

    if result["invoice_date"].isna().any():
        raise DataContractError("invoice_date must not contain missing values")
    dates = pd.to_datetime(result["invoice_date"], errors="coerce", format="mixed")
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

    if "customer_id" in result.columns:
        customer_id = pd.to_numeric(result["customer_id"], errors="coerce")
        valid_ids = customer_id.notna() & customer_id.gt(0) & customer_id.mod(1).eq(0)
        result["customer_id"] = customer_id.where(valid_ids).astype("Int64")

    result["revenue"] = result["quantity"] * result["unit_price"]
    if not result["revenue"].map(isfinite).all():
        raise DataContractError("line revenue must be finite")
    return result
