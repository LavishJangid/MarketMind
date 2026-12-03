from __future__ import annotations

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.hospitality_forecast import forecast_monthly_room_nights


def _monthly_data(values: list[int]) -> pd.DataFrame:
    periods = pd.period_range("2024-01", periods=len(values), freq="M")
    return pd.DataFrame(
        {
            "arrival_date": periods.to_timestamp(),
            "is_canceled": [False] * len(values),
            "stays_in_weekend_nights": values,
            "stays_in_week_nights": [0] * len(values),
        }
    )


def test_forecast_uses_last_observation_when_training_history_is_short() -> None:
    result = forecast_monthly_room_nights(_monthly_data(list(range(1, 9))))

    assert result.benchmark == "last_observation"
    assert result.training_months == 5
    assert result.holdout_months == 3
    assert result.evaluation_predicted == (5.0, 5.0, 5.0)
    assert result.forecast_periods == ("2024-09", "2024-10", "2024-11")
    assert result.forecast_values == (8.0, 8.0, 8.0)
    assert result.mae == pytest.approx(2.0)
    assert result.rmse == pytest.approx((14 / 3) ** 0.5)


def test_forecast_uses_seasonal_naive_only_with_sufficient_training_history() -> None:
    result = forecast_monthly_room_nights(_monthly_data(list(range(1, 17))))

    assert result.benchmark == "seasonal_naive_12_month"
    assert result.training_months == 13
    assert result.evaluation_predicted == (2.0, 3.0, 4.0)
    assert result.forecast_values == (5.0, 6.0, 7.0)


def test_holdout_predictions_do_not_use_future_actual_values() -> None:
    original = _monthly_data(list(range(1, 9)))
    changed = original.copy()
    changed.loc[5:, "stays_in_weekend_nights"] = [500, 600, 700]

    first = forecast_monthly_room_nights(original)
    second = forecast_monthly_room_nights(changed)

    assert first.evaluation_predicted == second.evaluation_predicted
    assert first.forecast_values != second.forecast_values


def test_forecast_rejects_irregular_or_insufficient_monthly_history() -> None:
    irregular = _monthly_data(list(range(1, 9))).drop(index=3).reset_index(drop=True)
    with pytest.raises(DataContractError, match="regular"):
        forecast_monthly_room_nights(irregular)

    with pytest.raises(DataContractError, match="at least 6 observed months"):
        forecast_monthly_room_nights(_monthly_data([1, 2, 3]))


def test_forecast_validates_horizon_and_holdout_configuration() -> None:
    data = _monthly_data(list(range(1, 9)))
    with pytest.raises(DataContractError, match="horizon"):
        forecast_monthly_room_nights(data, horizon=0)
    with pytest.raises(DataContractError, match="holdout_months"):
        forecast_monthly_room_nights(data, holdout_months=8)
