from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.hospitality import prepare_hospitality_bookings
from marketmind.hospitality_metrics import (
    aggregate_hospitality_by_hotel,
    aggregate_hospitality_by_month,
    summarize_hospitality_bookings,
)


def _prepared() -> pd.DataFrame:
    source = pd.DataFrame(
        {
            "hotel": ["Resort Hotel", "City Hotel", "Resort Hotel"],
            "is_canceled": [0, 1, 0],
            "lead_time": [10, 20, 30],
            "arrival_date_year": [2017, 2017, 2018],
            "arrival_date_month": ["March", "January", "February"],
            "arrival_date_day_of_month": [3, 4, 5],
            "stays_in_weekend_nights": [1, 2, 0],
            "stays_in_week_nights": [2, 3, 4],
            "adults": [2, 1, 2],
            "children": [0, 1, None],
            "babies": [0, 0, 0],
            "meal": ["BB"] * 3,
            "market_segment": ["Online TA"] * 3,
            "distribution_channel": ["TA/TO"] * 3,
            "is_repeated_guest": [0, 0, 1],
            "previous_cancellations": [0, 0, 1],
            "previous_bookings_not_canceled": [0, 0, 2],
            "reserved_room_type": ["A"] * 3,
            "assigned_room_type": ["A"] * 3,
            "deposit_type": ["No Deposit"] * 3,
            "customer_type": ["Transient"] * 3,
            "adr": [100.0, 200.0, 150.0],
        }
    )
    return prepare_hospitality_bookings(source)


def test_summary_excludes_canceled_stays_from_realized_metrics() -> None:
    summary = summarize_hospitality_bookings(_prepared())

    assert summary.reservation_count == 3
    assert summary.cancellations == 1
    assert summary.cancellation_rate == pytest.approx(1 / 3)
    assert summary.confirmed_reservations == 2
    assert summary.total_guest_count == 6
    assert summary.booked_room_nights == 12
    assert summary.realized_room_nights == 7
    assert summary.realized_room_revenue_proxy == pytest.approx(900.0)


def test_monthly_aggregation_orders_year_and_calendar_month() -> None:
    result = aggregate_hospitality_by_month(_prepared())

    assert list(zip(result["arrival_date_year"], result["arrival_date_month"], strict=True)) == [
        (2017, "January"),
        (2017, "March"),
        (2018, "February"),
    ]
    assert result["cancellations"].tolist() == [1, 0, 0]
    assert result["realized_room_nights"].tolist() == [0, 3, 4]


def test_hotel_aggregation_returns_only_observed_hotel_types() -> None:
    result = aggregate_hospitality_by_hotel(_prepared())

    assert result["hotel"].tolist() == ["City Hotel", "Resort Hotel"]
    assert result["reservation_count"].tolist() == [1, 2]
    assert result["realized_room_nights"].tolist() == [0, 7]


def test_aggregations_return_typed_empty_results() -> None:
    empty = _prepared().iloc[0:0]

    monthly = aggregate_hospitality_by_month(empty)
    hotels = aggregate_hospitality_by_hotel(empty)

    assert monthly.empty
    assert hotels.empty
    assert monthly["reservation_count"].dtype == "int64"
    assert hotels["realized_room_revenue_proxy"].dtype == "float64"


def test_summary_rejects_unprepared_data() -> None:
    with pytest.raises(DataContractError, match="missing required columns"):
        summarize_hospitality_bookings(pd.DataFrame({"hotel": ["City Hotel"]}))
