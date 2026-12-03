"""Chronological baseline forecasts for monthly confirmed room-night demand."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from marketmind.errors import DataContractError


@dataclass(frozen=True, slots=True)
class MonthlyDemandForecast:
    """Immutable chronological holdout evaluation and future baseline forecast."""

    benchmark: str
    forecast_horizon: int
    training_months: int
    holdout_months: int
    mae: float
    rmse: float
    evaluation_actual: tuple[float, ...]
    evaluation_predicted: tuple[float, ...]
    forecast_periods: tuple[str, ...]
    forecast_values: tuple[float, ...]


def _monthly_room_nights(dataframe: pd.DataFrame) -> pd.Series:
    required = {
        "arrival_date", "is_canceled",
        "stays_in_weekend_nights", "stays_in_week_nights",
    }
    if not isinstance(dataframe, pd.DataFrame):
        raise DataContractError("dataframe must be a pandas DataFrame")
    missing = sorted(required - set(dataframe.columns))
    if missing:
        raise DataContractError(
            "Prepared hospitality DataFrame is missing required columns: "
            + ", ".join(missing)
        )
    if dataframe.empty:
        raise DataContractError("monthly demand history is empty")
    if not pd.api.types.is_bool_dtype(dataframe["is_canceled"].dtype):
        raise DataContractError("is_canceled must be boolean")
    dates = pd.to_datetime(dataframe["arrival_date"], errors="coerce")
    if dates.isna().any():
        raise DataContractError("arrival_date must contain valid monthly observations")
    nights = (
        dataframe["stays_in_weekend_nights"]
        + dataframe["stays_in_week_nights"]
    )
    confirmed_nights = nights.where(~dataframe["is_canceled"], 0)
    periods = dates.dt.to_period("M")
    series = confirmed_nights.groupby(periods).sum().sort_index()
    expected = pd.period_range(series.index.min(), series.index.max(), freq="M")
    if not series.index.equals(expected):
        raise DataContractError(
            "monthly demand history must be regular with no missing calendar months"
        )
    values = series.to_numpy(dtype="float64")
    if not np.isfinite(values).all() or (values < 0).any():
        raise DataContractError("monthly confirmed room nights must be finite and non-negative")
    return series.astype("float64")


def forecast_monthly_room_nights(
    dataframe: pd.DataFrame,
    *,
    horizon: int = 3,
    minimum_history: int = 6,
    holdout_months: int = 3,
) -> MonthlyDemandForecast:
    """Evaluate and forecast with seasonal-naive or last-observation benchmarks.

    The final holdout is evaluated chronologically using training data only.
    Seasonal-naive is selected only when the training partition contains at
    least 13 months; otherwise the last-observation benchmark is used. Future
    forecast values are then generated from the full observed history.
    """
    for name, value in (
        ("horizon", horizon),
        ("minimum_history", minimum_history),
        ("holdout_months", holdout_months),
    ):
        if type(value) is not int or value <= 0:
            raise DataContractError(f"{name} must be a positive integer")
    if minimum_history < 4:
        raise DataContractError("minimum_history must be at least 4 months")

    series = _monthly_room_nights(dataframe)
    if len(series) < minimum_history:
        raise DataContractError(
            f"at least {minimum_history} observed months are required for forecasting"
        )
    if holdout_months >= len(series) or len(series) - holdout_months < 3:
        raise DataContractError(
            "holdout_months must leave at least 3 chronological training months"
        )

    values = series.to_numpy(dtype="float64")
    split = len(values) - holdout_months
    training = list(values[:split])
    actual = values[split:]
    seasonal = len(training) >= 13
    benchmark = "seasonal_naive_12_month" if seasonal else "last_observation"

    evaluation_history = list(training)
    predictions: list[float] = []
    for _ in range(holdout_months):
        prediction = (
            evaluation_history[-12]
            if seasonal
            else evaluation_history[-1]
        )
        predictions.append(float(prediction))
        evaluation_history.append(float(prediction))

    errors = actual - np.asarray(predictions, dtype="float64")
    mae = float(np.mean(np.abs(errors)))
    rmse = float(np.sqrt(np.mean(np.square(errors))))

    forecast_history = list(values)
    forecast_values: list[float] = []
    for _ in range(horizon):
        prediction = (
            forecast_history[-12]
            if seasonal
            else forecast_history[-1]
        )
        forecast_values.append(float(prediction))
        forecast_history.append(float(prediction))

    future_periods = pd.period_range(
        series.index[-1] + 1,
        periods=horizon,
        freq="M",
    )
    return MonthlyDemandForecast(
        benchmark=benchmark,
        forecast_horizon=horizon,
        training_months=len(training),
        holdout_months=holdout_months,
        mae=mae,
        rmse=rmse,
        evaluation_actual=tuple(float(value) for value in actual),
        evaluation_predicted=tuple(predictions),
        forecast_periods=tuple(str(period) for period in future_periods),
        forecast_values=tuple(forecast_values),
    )
