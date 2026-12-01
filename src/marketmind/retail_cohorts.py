"""Customer cohort and retention analysis for prepared retail transactions."""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd

from marketmind.errors import DataContractError
from marketmind.retail_validation import validate_retail_sales

_COHORT_COLUMNS = (
    "cohort_month",
    "activity_month",
    "cohort_index",
    "cohort_size",
    "active_customers",
    "retention_rate",
    "is_partial_month",
)


def _empty_cohorts() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cohort_month": pd.Series(dtype="datetime64[ns]"),
            "activity_month": pd.Series(dtype="datetime64[ns]"),
            "cohort_index": pd.Series(dtype="int64"),
            "cohort_size": pd.Series(dtype="int64"),
            "active_customers": pd.Series(dtype="int64"),
            "retention_rate": pd.Series(dtype="float64"),
            "is_partial_month": pd.Series(dtype="bool"),
        }
    ).loc[:, list(_COHORT_COLUMNS)]


def _observation_timestamp(value: date | datetime | pd.Timestamp | str) -> pd.Timestamp:
    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise DataContractError("observation_end must be a valid date or timestamp") from error
    if pd.isna(timestamp) or timestamp.tzinfo is not None:
        raise DataContractError("observation_end must be a valid timezone-naive date")
    return timestamp.normalize()


def calculate_customer_cohort_retention(
    dataframe: pd.DataFrame,
    observation_end: date | datetime | pd.Timestamp | str | None = None,
) -> pd.DataFrame:
    """Return tidy monthly cohort sizes, active customers, and retention rates.

    A customer's cohort is the calendar month of their first observed purchase.
    Cohort index is zero-based, so month zero is the acquisition month and has
    100% retention. Activity counts distinct identified customers per month.

    Missing activity months between cohort start and the observation month are
    represented as zero. No months after the observation month are generated.
    The final observation month is flagged partial unless observation_end is
    its final calendar day. If omitted, observation_end is the latest
    transaction date. Supplying a later observation_end asserts that the
    dataset is complete through that date.
    """
    sales = validate_retail_sales(dataframe, require_customer_id=True)
    if sales.empty:
        if observation_end is not None:
            _observation_timestamp(observation_end)
        return _empty_cohorts()

    latest_transaction = sales["invoice_date"].max().normalize()
    end_date = (
        latest_transaction
        if observation_end is None
        else _observation_timestamp(observation_end)
    )
    if end_date < latest_transaction:
        raise DataContractError("observation_end cannot be earlier than the latest transaction")

    identified = sales.loc[sales["customer_id"].notna()].copy()
    if identified.empty:
        return _empty_cohorts()

    identified["activity_month"] = (
        identified["invoice_date"].dt.to_period("M").dt.to_timestamp()
    )
    first_purchase = identified.groupby("customer_id")["invoice_date"].min()
    customer_cohorts = first_purchase.dt.to_period("M").dt.to_timestamp()
    identified["cohort_month"] = identified["customer_id"].map(customer_cohorts)

    cohort_sizes = customer_cohorts.value_counts().sort_index()
    active = (
        identified.groupby(["cohort_month", "activity_month"])["customer_id"]
        .nunique()
        .rename("active_customers")
    )

    end_month = end_date.to_period("M")
    partial_end_month = end_date.day < end_date.days_in_month
    rows: list[dict[str, object]] = []

    for cohort_month, cohort_size_value in cohort_sizes.items():
        cohort_period = cohort_month.to_period("M")
        cohort_size = int(cohort_size_value)
        active_for_cohort = active.loc[cohort_month] if cohort_month in active.index.get_level_values(0) else None
        active_by_month = (
            active_for_cohort.to_dict() if active_for_cohort is not None else {}
        )

        for activity_period in pd.period_range(cohort_period, end_month, freq="M"):
            activity_month = activity_period.to_timestamp()
            active_customers = int(active_by_month.get(activity_month, 0))
            rows.append(
                {
                    "cohort_month": cohort_month,
                    "activity_month": activity_month,
                    "cohort_index": int(
                        (activity_period.year - cohort_period.year) * 12
                        + activity_period.month
                        - cohort_period.month
                    ),
                    "cohort_size": cohort_size,
                    "active_customers": active_customers,
                    "retention_rate": active_customers / cohort_size,
                    "is_partial_month": bool(
                        activity_period == end_month and partial_end_month
                    ),
                }
            )

    result = pd.DataFrame(rows, columns=list(_COHORT_COLUMNS))
    result["cohort_index"] = result["cohort_index"].astype("int64")
    result["cohort_size"] = result["cohort_size"].astype("int64")
    result["active_customers"] = result["active_customers"].astype("int64")
    result["retention_rate"] = result["retention_rate"].astype("float64")
    result["is_partial_month"] = result["is_partial_month"].astype("bool")
    return result.sort_values(
        ["cohort_month", "cohort_index"], kind="mergesort"
    ).reset_index(drop=True)


def build_cohort_retention_matrix(
    dataframe: pd.DataFrame,
    observation_end: date | datetime | pd.Timestamp | str | None = None,
) -> pd.DataFrame:
    """Return a cohort-month by cohort-age matrix of retention rates.

    NaN cells indicate cohort ages beyond that cohort's observed window, not
    zero retention. Within the observed window, missing activity months are
    represented as 0.0 by the tidy cohort calculation.
    """
    cohorts = calculate_customer_cohort_retention(dataframe, observation_end)
    if cohorts.empty:
        result = pd.DataFrame()
        result.index.name = "cohort_month"
        result.columns.name = "cohort_index"
        return result
    return cohorts.pivot(
        index="cohort_month", columns="cohort_index", values="retention_rate"
    ).sort_index().sort_index(axis=1)
