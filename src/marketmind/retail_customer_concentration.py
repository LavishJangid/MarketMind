"""Customer-level revenue concentration analysis for retail transactions."""

from __future__ import annotations

from math import ceil, isfinite
from numbers import Real

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.retail_customers import calculate_customer_rfm

_CUSTOMER_CONCENTRATION_COLUMNS = (
    "customer_rank",
    "customer_id",
    "monetary_value",
    "revenue_share",
    "cumulative_revenue_share",
    "cumulative_customer_share",
    "is_in_top_group",
)


def _empty_customer_concentration() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "customer_rank": pd.Series(dtype="int64"),
            "customer_id": pd.Series(dtype="Int64"),
            "monetary_value": pd.Series(dtype="float64"),
            "revenue_share": pd.Series(dtype="float64"),
            "cumulative_revenue_share": pd.Series(dtype="float64"),
            "cumulative_customer_share": pd.Series(dtype="float64"),
            "is_in_top_group": pd.Series(dtype="bool"),
        }
    ).loc[:, list(_CUSTOMER_CONCENTRATION_COLUMNS)]


def calculate_customer_revenue_concentration(
    dataframe: pd.DataFrame,
    top_customer_fraction: float = 0.1,
) -> pd.DataFrame:
    """Rank identified customers by revenue and calculate cumulative shares.

    The top group contains ``ceil(customer_count * top_customer_fraction)``
    customers, with at least one customer included for non-empty input.
    Revenue share denominators include identified customers only.
    """
    if (
        isinstance(top_customer_fraction, bool)
        or not isinstance(top_customer_fraction, Real)
        or not isfinite(float(top_customer_fraction))
        or not 0 < top_customer_fraction <= 1
    ):
        raise DataContractError(
            "top_customer_fraction must be a finite number in (0, 1]"
        )

    customer_rfm = calculate_customer_rfm(dataframe)
    if customer_rfm.empty:
        return _empty_customer_concentration()

    ranked = customer_rfm.sort_values(
        ["monetary_value", "customer_id"],
        ascending=[False, True],
        kind="mergesort",
    ).reset_index(drop=True)
    total_revenue = float(ranked["monetary_value"].sum())
    if not isfinite(total_revenue) or total_revenue <= 0:
        raise DataContractError("identified customer revenue must be finite and positive")

    customer_count = len(ranked)
    top_group_count = max(1, ceil(customer_count * float(top_customer_fraction)))
    result = ranked.loc[:, ["customer_id", "monetary_value"]].copy()
    result["customer_rank"] = range(1, customer_count + 1)
    result["revenue_share"] = result["monetary_value"] / total_revenue
    result["cumulative_revenue_share"] = (
        result["revenue_share"].cumsum().clip(upper=1.0)
    )
    result["cumulative_customer_share"] = result["customer_rank"] / customer_count
    result["is_in_top_group"] = result["customer_rank"] <= top_group_count
    return result.loc[:, list(_CUSTOMER_CONCENTRATION_COLUMNS)].reset_index(drop=True)
