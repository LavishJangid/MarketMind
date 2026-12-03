"""Registered-data Hospitality booking analytics dashboard."""

from __future__ import annotations

import logging

import pandas as pd
import plotly.express as px
import streamlit as st

from app.registry import normalize_industry_key
from app.ui.components import (
    KpiItem,
    render_empty_state,
    render_error_state,
    render_kpi_row,
    render_page_header,
)
from app.ui.theme import plotly_layout_defaults
from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.hospitality import prepare_hospitality_bookings
from marketmind.hospitality_cancellations import aggregate_cancellation_behavior
from marketmind.hospitality_channels import aggregate_booking_channel_performance
from marketmind.hospitality_forecast import forecast_monthly_room_nights
from marketmind.hospitality_guests import aggregate_guest_composition
from marketmind.hospitality_lead_time import (
    aggregate_hospitality_lead_time_bands,
    summarize_hospitality_lead_time,
)
from marketmind.hospitality_metrics import summarize_hospitality_bookings
from marketmind.hospitality_rooms import analyze_room_type_demand
from marketmind.hospitality_timing import aggregate_hospitality_monthly_demand
from marketmind.ingestion import load_dataset
from marketmind.registry import DatasetRecord, load_registry

logger = logging.getLogger(__name__)


def _dataset_label(record: DatasetRecord) -> str:
    return f"{record.metadata.name} · {record.metadata.dataset_id}"


def render_hospitality_dashboard(settings: Settings) -> None:
    """Render booking analytics from registered Hospitality datasets only."""
    render_page_header(
        title="Hospitality",
        subtitle="Booking demand, cancellation behavior, and realized room-night analytics.",
        badge="Hospitality Analytics",
    )
    try:
        records = tuple(
            record
            for record in load_registry(settings)
            if normalize_industry_key(record.metadata.industry) == "hospitality"
        )
    except Exception as exc:
        logger.exception("Unable to load Hospitality registry records")
        render_error_state(
            title="Hospitality Dataset Registry Error",
            message=str(exc),
        )
        return

    if not records:
        render_empty_state(
            title="No Hospitality Datasets Registered",
            message=(
                "Register a validated Hotel Booking Demand dataset to enable "
                "booking analytics. No sample data or placeholder metrics are shown."
            ),
            detail=f"Configured data directory: {settings.data_dir}",
        )
        return

    records_by_id = {record.metadata.dataset_id: record for record in records}
    selected_id = st.selectbox(
        "Select Hospitality Dataset",
        options=list(records_by_id),
        format_func=lambda dataset_id: _dataset_label(records_by_id[dataset_id]),
        key="marketmind_hospitality_dataset",
    )
    try:
        source = load_dataset(settings, selected_id)
        bookings = prepare_hospitality_bookings(source)
        summary = summarize_hospitality_bookings(bookings)
        lead_summary = summarize_hospitality_lead_time(bookings)
    except (DataContractError, OSError, ValueError) as exc:
        logger.info("Hospitality dataset %s is unavailable: %s", selected_id, exc)
        render_error_state(
            title="Hospitality Dataset Could Not Be Analyzed",
            message=str(exc),
            detail="The selected dataset must satisfy the Hotel Booking Demand contract.",
        )
        return
    except Exception as exc:
        logger.exception("Unexpected Hospitality analysis failure for %s", selected_id)
        render_error_state(
            title="Hospitality Analytics Unavailable",
            message=str(exc),
        )
        return

    if bookings.empty:
        render_empty_state(
            title="Hospitality Dataset Contains No Reservations",
            message="The registered dataset is valid but contains no reservation rows.",
            detail=f"Dataset: {selected_id}",
        )
        return

    render_kpi_row(
        [
            KpiItem(label="Reservations", value=f"{summary.reservation_count:,}"),
            KpiItem(label="Cancellations", value=f"{summary.cancellations:,}"),
            KpiItem(label="Cancellation Rate", value=f"{summary.cancellation_rate:.1%}"),
            KpiItem(
                label="Confirmed Reservations",
                value=f"{summary.confirmed_reservations:,}",
            ),
            KpiItem(
                label="Total Guests",
                value=(
                    "N/A"
                    if summary.total_guest_count is None
                    else f"{summary.total_guest_count:,}"
                ),
            ),
            KpiItem(label="Realized Room Nights", value=f"{summary.realized_room_nights:,}"),
        ]
    )
    st.caption(
        f"Booked room nights: {summary.booked_room_nights:,}. "
        f"ADR-based realized room-revenue proxy: {summary.realized_room_revenue_proxy:,.2f}. "
        "The proxy is not audited revenue and does not infer taxes, currency, or inventory."
    )

    st.subheader("Monthly Booking Demand")
    monthly = aggregate_hospitality_monthly_demand(bookings)
    if monthly.empty:
        render_empty_state(
            title="No Monthly Demand Available",
            message="No observed arrival-month groups are available.",
        )
    else:
        st.dataframe(monthly, hide_index=True, use_container_width=True)
        month_numbers = {
            month: number
            for number, month in enumerate(
                (
                    "January", "February", "March", "April", "May", "June",
                    "July", "August", "September", "October", "November", "December",
                ),
                start=1,
            )
        }
        chart_data = monthly.copy()
        chart_data["period"] = pd.to_datetime(
            chart_data["arrival_date_year"].astype("string")
            + "-"
            + chart_data["arrival_date_month"].map(month_numbers).astype("string").str.zfill(2)
            + "-01"
        )
        figure = px.line(
            chart_data,
            x="period",
            y="realized_room_nights",
            color="hotel",
            markers=True,
            labels={"period": "Arrival Month", "realized_room_nights": "Realized Room Nights"},
        )
        figure.update_layout(**plotly_layout_defaults("Realized Room Nights by Arrival Month"))
        st.plotly_chart(figure, use_container_width=True)

    st.subheader("Booking Channel Performance")
    dimension = st.selectbox(
        "Compare by",
        options=["distribution_channel", "market_segment"],
        format_func=lambda value: value.replace("_", " ").title(),
        key="marketmind_hospitality_channel_dimension",
    )
    channel_performance = aggregate_booking_channel_performance(bookings, dimension)
    if channel_performance.empty:
        render_empty_state(
            title="No Booking Channel Data",
            message="No observed channel or market-segment groups are available.",
        )
    else:
        st.dataframe(channel_performance, hide_index=True, use_container_width=True)
        figure = px.bar(
            channel_performance,
            x=dimension,
            y="realized_room_nights",
            labels={dimension: dimension.replace("_", " ").title()},
            hover_data=["reservation_count", "cancellations", "revenue_proxy"],
        )
        figure.update_layout(**plotly_layout_defaults("Realized Room Nights by Booking Mix"))
        st.plotly_chart(figure, use_container_width=True)

    st.subheader("Lead-Time Insights")
    st.metric("Average Booking Lead Time", f"{lead_summary.average_lead_time:,.1f} days")
    st.metric("Median Booking Lead Time", f"{lead_summary.median_lead_time:,.1f} days")
    lead_bands = aggregate_hospitality_lead_time_bands(bookings)
    if lead_bands.empty:
        render_empty_state(
            title="No Lead-Time Groups Available",
            message="No observed lead-time groups are available.",
        )
    else:
        st.dataframe(lead_bands, hide_index=True, use_container_width=True)

    st.subheader("Monthly Demand Baseline Forecast")
    try:
        forecast = forecast_monthly_room_nights(bookings)
    except DataContractError as exc:
        render_empty_state(
            title="Baseline Forecast Unavailable",
            message=(
                "A baseline forecast requires sufficient, regular monthly history. "
                "No missing months are filled or inferred."
            ),
            detail=str(exc),
        )
    else:
        st.caption(
            f"{forecast.benchmark.replace('_', ' ').title()} benchmark. "
            "Chronological holdout diagnostics are estimates, not booking guarantees."
        )
        render_kpi_row(
            [
                KpiItem(label="Holdout MAE", value=f"{forecast.mae:,.2f}"),
                KpiItem(label="Holdout RMSE", value=f"{forecast.rmse:,.2f}"),
                KpiItem(label="Forecast Horizon", value=f"{forecast.forecast_horizon} months"),
            ]
        )
        forecast_frame = pd.DataFrame(
            {
                "Forecast Month": forecast.forecast_periods,
                "Confirmed Room-Night Baseline": forecast.forecast_values,
            }
        )
        st.dataframe(forecast_frame, hide_index=True, use_container_width=True)
        forecast_figure = px.line(
            forecast_frame,
            x="Forecast Month",
            y="Confirmed Room-Night Baseline",
            markers=True,
        )
        forecast_figure.update_layout(
            **plotly_layout_defaults("Baseline Monthly Room-Night Forecast")
        )
        st.plotly_chart(forecast_figure, use_container_width=True)

    st.subheader("Cancellation Behavior")
    cancellation_frame = aggregate_cancellation_behavior(bookings)
    st.dataframe(cancellation_frame, hide_index=True, use_container_width=True)

    st.subheader("Guest Composition")
    guests = aggregate_guest_composition(bookings)
    st.dataframe(guests, hide_index=True, use_container_width=True)

    st.subheader("Room-Type Demand")
    room_types = analyze_room_type_demand(bookings)
    st.metric("Reserved/Assigned Room-Type Changes", f"{room_types.room_type_change_count:,}")
    reserved_column, assigned_column = st.columns(2)
    with reserved_column:
        st.markdown("**Reserved Room Type**")
        st.dataframe(room_types.by_reserved_type, hide_index=True, use_container_width=True)
    with assigned_column:
        st.markdown("**Assigned Room Type**")
        st.dataframe(room_types.by_assigned_type, hide_index=True, use_container_width=True)
    st.caption(
        "Room-type changes are descriptive counts only; they are not classified as "
        "service failures. Occupancy is not calculated without room inventory."
    )
