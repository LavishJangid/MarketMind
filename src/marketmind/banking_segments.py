"""Transparent age and account-balance band summaries for Bank Marketing data."""

from __future__ import annotations

from math import isnan
from numbers import Real
from typing import Sequence

import pandas as pd
from pandas.api.types import is_numeric_dtype

from marketmind.banking_metrics import _validate_prepared_bank_data
from marketmind.errors import DataContractError

DEFAULT_AGE_BINS = (18, 25, 35, 45, 55, 65, float("inf"))
DEFAULT_AGE_LABELS = ("18–24", "25–34", "35–44", "45–54", "55–64", "65+")
DEFAULT_BALANCE_BINS = (float("-inf"), 0, 1, 1_000, 5_000, float("inf"))
DEFAULT_BALANCE_LABELS = ("Negative", "Zero", "1–999", "1,000–4,999", "5,000+")


def _validate_bins(
    bins: Sequence[Real],
    labels: Sequence[str],
    name: str,
) -> tuple[float, ...]:
    if len(bins) < 2 or len(labels) != len(bins) - 1:
        raise DataContractError(f"{name} bins require one label per interval")
    normalized: list[float] = []
    for value in bins:
        if isinstance(value, bool) or not isinstance(value, Real) or isnan(float(value)):
            raise DataContractError(f"{name} boundaries must be ordered numeric values")
        normalized.append(float(value))
    if any(left >= right for left, right in zip(normalized, normalized[1:], strict=True)):
        raise DataContractError(f"{name} boundaries must be strictly increasing")
    if any(not isinstance(label, str) or not label.strip() for label in labels):
        raise DataContractError(f"{name} labels must be non-empty strings")
    return tuple(normalized)


def _aggregate_by_band(
    dataframe: pd.DataFrame,
    column: str,
    band_column: str,
    bins: Sequence[Real],
    labels: Sequence[str],
) -> pd.DataFrame:
    _validate_prepared_bank_data(dataframe)
    if column not in dataframe.columns or not is_numeric_dtype(dataframe[column].dtype):
        raise DataContractError(f"Bank Marketing {column} must be a numeric column")
    values = dataframe[column]
    if values.isna().any() or not values.map(lambda value: pd.notna(value) and abs(float(value)) != float("inf")).all():
        raise DataContractError(f"Bank Marketing {column} values must be finite and non-null")
    normalized_bins = _validate_bins(bins, labels, band_column)
    categories = pd.cut(
        values,
        bins=normalized_bins,
        labels=list(labels),
        right=False,
        include_lowest=True,
    )
    if categories.isna().any():
        raise DataContractError(
            f"Bank Marketing {column} values fall outside the configured bands"
        )
    working = dataframe.assign(**{band_column: categories})
    result = working.groupby(band_column, observed=True, sort=False).agg(
        contact_count=("subscribed", "size"),
        subscriptions=("subscribed", "sum"),
        average_age=("age", "mean"),
        average_balance=("balance", "mean"),
    ).reset_index()
    result["contact_count"] = result["contact_count"].astype("int64")
    result["subscriptions"] = result["subscriptions"].astype("int64")
    result["conversion_rate"] = (
        result["subscriptions"] / result["contact_count"]
    ).astype("float64")
    result["average_age"] = result["average_age"].astype("float64")
    result["average_balance"] = result["average_balance"].astype("float64")
    return result.loc[
        :,
        [
            band_column,
            "contact_count",
            "subscriptions",
            "conversion_rate",
            "average_age",
            "average_balance",
        ],
    ].reset_index(drop=True)


def aggregate_by_age_band(
    dataframe: pd.DataFrame,
    bins: Sequence[Real] = DEFAULT_AGE_BINS,
    labels: Sequence[str] = DEFAULT_AGE_LABELS,
) -> pd.DataFrame:
    """Aggregate conversion by validated, left-closed age bands."""
    return _aggregate_by_band(dataframe, "age", "age_band", bins, labels)


def aggregate_by_balance_band(
    dataframe: pd.DataFrame,
    bins: Sequence[Real] = DEFAULT_BALANCE_BINS,
    labels: Sequence[str] = DEFAULT_BALANCE_LABELS,
) -> pd.DataFrame:
    """Aggregate conversion by validated, left-closed balance bands."""
    return _aggregate_by_band(dataframe, "balance", "balance_band", bins, labels)
