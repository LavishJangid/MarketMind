"""Preparation for the canonical UCI Bank Marketing bank-full dataset."""

from __future__ import annotations

import re
from math import isfinite

import pandas as pd

from marketmind.errors import DataContractError

_SOURCE_COLUMNS = (
    "age",
    "job",
    "marital",
    "education",
    "default",
    "balance",
    "housing",
    "loan",
    "contact",
    "day",
    "month",
    "duration",
    "campaign",
    "pdays",
    "previous",
    "poutcome",
    "y",
)
_NUMERIC_COLUMNS = (
    "age",
    "balance",
    "day",
    "duration",
    "campaign",
    "pdays",
    "previous",
)
_CATEGORICAL_VALUES = {
    "job": {
        "admin.",
        "blue-collar",
        "entrepreneur",
        "housemaid",
        "management",
        "retired",
        "self-employed",
        "services",
        "student",
        "technician",
        "unemployed",
        "unknown",
    },
    "marital": {"married", "single", "divorced", "unknown"},
    "education": {"primary", "secondary", "tertiary", "unknown"},
    "default": {"yes", "no"},
    "housing": {"yes", "no"},
    "loan": {"yes", "no"},
    "contact": {"cellular", "telephone", "unknown"},
    "month": {
        "jan",
        "feb",
        "mar",
        "apr",
        "may",
        "jun",
        "jul",
        "aug",
        "sep",
        "oct",
        "nov",
        "dec",
    },
    "poutcome": {"failure", "success", "other", "unknown"},
    "y": {"yes", "no"},
}
_OUTPUT_COLUMNS = (*_SOURCE_COLUMNS[:-1], "subscribed")


def _normalize_header(name: object) -> str:
    if not isinstance(name, str) or not name.strip():
        raise DataContractError(
            "Bank Marketing DataFrame column names must be non-empty strings"
        )
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def prepare_bank_marketing(dataframe: pd.DataFrame) -> pd.DataFrame:
    """Normalize and validate the 17-column UCI bank-full marketing dataset.

    Numeric columns must contain finite integral values. Negative account
    balances and the ``pdays=-1`` never-contacted sentinel are preserved.
    Blank categorical values become the explicit ``unknown`` category. The
    binary source target ``y`` is returned as boolean ``subscribed``.
    Extra columns are ignored; input row order and data are preserved.
    """
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")

    normalized = [_normalize_header(name) for name in dataframe.columns]
    if len(set(normalized)) != len(normalized):
        raise DataContractError(
            "Bank Marketing column names must be unique after normalization"
        )

    source = dataframe.copy(deep=True)
    source.columns = normalized
    missing = [column for column in _SOURCE_COLUMNS if column not in source.columns]
    if missing:
        raise DataContractError(
            "Bank Marketing DataFrame is missing required columns: "
            + ", ".join(missing)
        )

    result = source.loc[:, list(_SOURCE_COLUMNS)].copy()
    for column in _NUMERIC_COLUMNS:
        values = pd.to_numeric(result[column], errors="coerce")
        if values.isna().any() or not values.map(isfinite).all():
            raise DataContractError(
                f"Bank Marketing column {column!r} must contain finite numeric values"
            )
        if not values.mod(1).eq(0).all():
            raise DataContractError(
                f"Bank Marketing column {column!r} must contain integral values"
            )
        result[column] = values.astype("int64")

    if result["age"].le(0).any():
        raise DataContractError("Bank Marketing age must be positive")
    if not result["day"].between(1, 31).all():
        raise DataContractError("Bank Marketing day must be between 1 and 31")
    if result["duration"].lt(0).any():
        raise DataContractError("Bank Marketing duration cannot be negative")
    if result["campaign"].lt(1).any():
        raise DataContractError("Bank Marketing campaign must be at least 1")
    if result["pdays"].lt(-1).any():
        raise DataContractError("Bank Marketing pdays must be -1 or greater")
    if result["previous"].lt(0).any():
        raise DataContractError("Bank Marketing previous cannot be negative")

    for column, allowed in _CATEGORICAL_VALUES.items():
        values = (
            result[column]
            .astype("string")
            .str.strip()
            .str.lower()
            .replace("", pd.NA)
            .fillna("unknown")
        )
        invalid = sorted(set(values.dropna()) - allowed)
        if invalid:
            raise DataContractError(
                f"Bank Marketing column {column!r} contains unsupported values: "
                + ", ".join(invalid)
            )
        result[column] = values.astype("string")

    result["subscribed"] = result.pop("y").eq("yes").astype("bool")
    return result.loc[:, list(_OUTPUT_COLUMNS)].reset_index(drop=True)
