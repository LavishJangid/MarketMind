from __future__ import annotations

import pandas as pd
import pytest

from marketmind.errors import DataContractError
from marketmind.hospitality import prepare_hospitality_bookings
from marketmind.hospitality_cancellations import aggregate_cancellation_behavior
from marketmind.hospitality_channels import aggregate_booking_channel_performance
from marketmind.hospitality_guests import aggregate_guest_composition
from marketmind.hospitality_lead_time import (
    aggregate_hospitality_lead_time_bands,
    assign_lead_time_bands,
    summarize_hospitality_lead_time,
)
from marketmind.hospitality_rooms import analyze_room_type_demand
from marketmind.hospitality_timing import aggregate_hospitality_monthly_demand


def _prepared() -> pd.DataFrame:
    return prepare_hospitality_bookings(
        pd.DataFrame(
            {
                "hotel": ["Resort Hotel", "City Hotel", "Resort Hotel"],
                "is_canceled": [0, 1, 0],
                "lead_time": [2, 10, 200],
                "arrival_date_year": [2017, 2017, 2018],
                "arrival_date_month": ["March", "January", "February"],
                "arrival_date_day_of_month": [3, 4, 5],
                "stays_in_weekend_nights": [1, 2, 0],
                "stays_in_week_nights": [2, 3, 4],
                "adults": [2, 1, 2],
                "children": [0, 1, None],
                "babies": [0, 0, 0],
                "meal": ["BB"] * 3,
                "market_segment": ["Online TA", "Direct", "Direct"],
                "distribution_channel": ["TA/TO", "Direct", "TA/TO"],
                "is_repeated_guest": [0, 0, 1],
                "previous_cancellations": [0, 0, 1],
                "previous_bookings_not_canceled": [0, 0, 2],
                "reserved_room_type": ["A", "A", "D"],
                "assigned_room_type": ["A", "D", "D"],
                "deposit_type": ["No Deposit", "Non Refund", "No Deposit"],
                "customer_type": ["Transient", "Contract", "Transient"],
                "adr": [100.0, 200.0, 150.0],
            }
        )
    )


def test_lead_time_summary_and_explicit_bands() -> None:
    dataframe = _prepared()
    summary = summarize_hospitality_lead_time(dataframe)
    bands = aggregate_hospitality_lead_time_bands(dataframe)

    assert summary.reservation_count == 3
    assert summary.cancellation_rate == pytest.approx(1 / 3)
    assert summary.average_stay_nights == pytest.approx(4.0)
    assert summary.realized_room_nights == 7
    assert bands["lead_time_band"].tolist() == ["0-7 days", "8-30 days", "181+ days"]
    assert bands["cancellation_rate"].tolist() == [0.0, 1.0, 0.0]


def test_lead_time_band_boundaries_are_validated() -> None:
    with pytest.raises(DataContractError, match="strictly increasing"):
        assign_lead_time_bands(pd.Series([1]), (0, 8, 8))


def test_cancellation_behavior_returns_observed_groups_and_row_denominators() -> None:
    result = aggregate_cancellation_behavior(_prepared())

    lead_bands = result[result["dimension"] == "lead_time_band"]
    assert lead_bands["group"].tolist() == ["0-7 days", "8-30 days", "181+ days"]
    assert lead_bands["reservation_count"].tolist() == [1, 1, 1]
    assert lead_bands["cancellation_rate"].tolist() == [0.0, 1.0, 0.0]
    assert set(result["dimension"]) == {
        "lead_time_band", "deposit_type", "customer_type", "market_segment"
    }


def test_channel_performance_excludes_canceled_nights_and_revenue() -> None:
    result = aggregate_booking_channel_performance(_prepared(), "distribution_channel")
    ta_to = result[result["distribution_channel"] == "TA/TO"].iloc[0]

    assert ta_to["reservation_count"] == 2
    assert ta_to["confirmed_reservations"] == 2
    assert ta_to["realized_room_nights"] == 7
    assert ta_to["average_daily_rate"] == pytest.approx(125.0)
    assert ta_to["revenue_proxy"] == pytest.approx(900.0)


def test_monthly_demand_keeps_years_separate_and_only_observed_months() -> None:
    result = aggregate_hospitality_monthly_demand(_prepared())

    assert list(
        zip(
            result["hotel"],
            result["arrival_date_year"],
            result["arrival_date_month"],
            strict=True,
        )
    ) == [
        ("City Hotel", 2017, "January"),
        ("Resort Hotel", 2017, "March"),
        ("Resort Hotel", 2018, "February"),
    ]
    assert result["realized_room_nights"].tolist() == [0, 3, 4]


def test_guest_composition_preserves_missing_counts_without_imputation() -> None:
    result = aggregate_guest_composition(_prepared())

    assert result["total_guests"].sum() == 6
    transient_repeat = result[
        (result["customer_type"] == "Transient")
        & result["is_repeated_guest"]
    ].iloc[0]
    assert transient_repeat["adults"] == 2
    assert pd.isna(transient_repeat["children"])
    assert transient_repeat["total_guests"] == 2


def test_room_type_analysis_reports_changes_without_interpreting_them() -> None:
    result = analyze_room_type_demand(_prepared())

    assert result.room_type_change_count == 1
    reserved = result.by_reserved_type.set_index("room_type")
    assigned = result.by_assigned_type.set_index("room_type")
    assert reserved.loc["A", "reservation_count"] == 2
    assert assigned.loc["D", "reservation_count"] == 2
    assert assigned.loc["D", "realized_room_nights"] == 4


def test_analytics_return_stable_empty_results() -> None:
    empty = _prepared().iloc[0:0]

    assert aggregate_cancellation_behavior(empty).empty
    assert aggregate_booking_channel_performance(empty).empty
    assert aggregate_hospitality_monthly_demand(empty).empty
    assert aggregate_guest_composition(empty).empty
    assert aggregate_hospitality_lead_time_bands(empty).empty
    rooms = analyze_room_type_demand(empty)
    assert rooms.by_reserved_type.empty
    assert rooms.by_assigned_type.empty
    assert rooms.room_type_change_count == 0
