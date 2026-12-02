"""Revenue concentration and Pareto analysis for prepared retail transactions."""

from __future__ import annotations

from math import isfinite
from numbers import Real

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.retail_products import aggregate_product_performance

_CONCENTRATION_COLUMNS = (
    "product_rank",
    "stock_code",
    "description",
    "gross_revenue",
    "revenue_share",
    "cumulative_revenue_share",
    "cumulative_product_share",
    "is_within_threshold",
)


def _empty_concentration() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "product_rank": pd.Series(dtype="int64"),
            "stock_code": pd.Series(dtype="string"),
            "description": pd.Series(dtype="string"),
            "gross_revenue": pd.Series(dtype="float64"),
            "revenue_share": pd.Series(dtype="float64"),
            "cumulative_revenue_share": pd.Series(dtype="float64"),
            "cumulative_product_share": pd.Series(dtype="float64"),
            "is_within_threshold": pd.Series(dtype="bool"),
        }
    ).loc[:, list(_CONCENTRATION_COLUMNS)]


def calculate_product_revenue_concentration(
    dataframe: pd.DataFrame,
    revenue_threshold: float = 0.8,
) -> pd.DataFrame:
    """Calculate ranked product revenue shares and the Pareto threshold group.

    Products inherit deterministic revenue ranking from product performance
    aggregation. The first product that reaches or crosses the threshold is
    included in ``is_within_threshold``. Monetary values remain in source
    currency; only dimensionless shares are calculated.
    """
    if (
        isinstance(revenue_threshold, bool)
        or not isinstance(revenue_threshold, Real)
        or not isfinite(float(revenue_threshold))
        or not 0 < revenue_threshold <= 1
    ):
        raise DataContractError("revenue_threshold must be a finite number in (0, 1]")

    products = aggregate_product_performance(dataframe)
    if products.empty:
        return _empty_concentration()

    total_revenue = float(products["gross_revenue"].sum())
    if not isfinite(total_revenue) or total_revenue <= 0:
        raise DataContractError("total product revenue must be finite and positive")

    result = products.loc[:, ["stock_code", "description", "gross_revenue"]].copy()
    result["product_rank"] = range(1, len(result) + 1)
    result["revenue_share"] = result["gross_revenue"] / total_revenue
    result["cumulative_revenue_share"] = result["revenue_share"].cumsum().clip(upper=1.0)
    result["cumulative_product_share"] = result["product_rank"] / len(result)
    result["is_within_threshold"] = (
        result["cumulative_revenue_share"].shift(fill_value=0.0)
        < float(revenue_threshold)
    )
    return result.loc[:, list(_CONCENTRATION_COLUMNS)].reset_index(drop=True)
