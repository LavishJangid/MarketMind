"""Registered-data Banking & Marketing campaign performance dashboard."""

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
from marketmind.banking_frequency import aggregate_conversion_by_campaign_contacts
from marketmind.banking_metrics import (
    aggregate_campaign_by_segment,
    summarize_bank_campaign,
)
from marketmind.banking_model import train_bank_marketing_baseline
from marketmind.config import Settings
from marketmind.ingestion import load_dataset
from marketmind.registry import DatasetRecord, load_registry

logger = logging.getLogger(__name__)
_SEGMENT_OPTIONS = ("job", "marital", "education", "contact", "month", "poutcome")


def _format_dataset_label(record: DatasetRecord) -> str:
    return f"{record.metadata.name} · {record.metadata.dataset_id}"


def render_banking_dashboard(settings: Settings) -> None:
    """Render registered Bank Marketing campaign analytics."""
    render_page_header(
        title="Banking & Marketing",
        subtitle=(
            "Campaign response and conversion performance from registered "
            "bank marketing data."
        ),
        badge="Banking Analytics",
    )

    try:
        banking_records = tuple(
            record
            for record in load_registry(settings)
            if normalize_industry_key(record.metadata.industry) == "banking"
        )
    except Exception as exc:
        logger.exception("Unable to load the banking dataset registry")
        render_error_state(
            title="Banking Dataset Registry Error",
            message=str(exc),
            detail="Check the configured data directory and registry contents.",
        )
        return

    if not banking_records:
        render_empty_state(
            title="No Banking Datasets Registered",
            message=(
                "Register a prepared UCI Bank Marketing dataset to enable campaign "
                "response KPIs and segment conversion analysis. No sample metrics are shown."
            ),
            detail=f"Configured data directory: {settings.data_dir}",
        )
        return

    records_by_id = {record.metadata.dataset_id: record for record in banking_records}
    dataset_ids = list(records_by_id)
    selected_id = st.selectbox(
        "Select Banking Dataset",
        options=dataset_ids,
        format_func=lambda dataset_id: _format_dataset_label(records_by_id[dataset_id]),
        key="marketmind_banking_dataset",
    )

    try:
        campaigns = load_dataset(settings, selected_id)
        summary = summarize_bank_campaign(campaigns)
        contact_frequency = aggregate_conversion_by_campaign_contacts(campaigns)
    except Exception as exc:
        logger.exception("Unable to build banking analytics for dataset %s", selected_id)
        render_error_state(
            title="Banking Dataset Could Not Be Analyzed",
            message=str(exc),
            detail=(
                "The selected dataset must use the prepared Bank Marketing schema "
                "with a boolean subscribed target."
            ),
        )
        return

    if campaigns.empty:
        render_empty_state(
            title="Banking Dataset Contains No Campaigns",
            message="The selected dataset is valid but contains no campaign rows.",
            detail=f"Dataset: {selected_id}",
        )
        return

    render_kpi_row(
        [
            KpiItem(label="Contacts", value=f"{summary.contact_count:,}"),
            KpiItem(label="Subscriptions", value=f"{summary.subscriptions:,}"),
            KpiItem(label="Conversion Rate", value=f"{summary.conversion_rate:.1%}"),
            KpiItem(
                label="Avg Call Duration",
                value=f"{summary.average_call_duration:,.1f} sec",
            ),
            KpiItem(
                label="Median Call Duration",
                value=f"{summary.median_call_duration:,.1f} sec",
            ),
            KpiItem(
                label="Avg Campaign Contacts",
                value=f"{summary.average_campaign_contacts:.2f}",
            ),
        ]
    )

    st.subheader("Campaign Conversion by Segment")
    dimension = st.selectbox(
        "Segment campaigns by",
        options=list(_SEGMENT_OPTIONS),
        format_func=lambda value: value.replace("_", " ").title(),
        key="marketmind_banking_segment_dimension",
    )
    try:
        segment_performance = aggregate_campaign_by_segment(campaigns, dimension)
    except Exception as exc:
        logger.exception("Unable to aggregate banking campaigns by %s", dimension)
        render_error_state(
            title="Campaign Segment Analysis Unavailable",
            message=str(exc),
        )
        return

    if segment_performance.empty:
        render_empty_state(
            title="No Campaign Segments Available",
            message="No segment observations are available for the selected dataset.",
        )
        return

    st.caption(
        "Conversion rate is subscriptions divided by contact rows. Segment differences "
        "are descriptive and do not establish causal campaign impact."
    )
    st.dataframe(
        segment_performance,
        hide_index=True,
        use_container_width=True,
        column_config={
            "segment": st.column_config.TextColumn("Segment"),
            "contact_count": st.column_config.NumberColumn("Contacts", format="%d"),
            "subscriptions": st.column_config.NumberColumn("Subscriptions", format="%d"),
            "conversion_rate": st.column_config.NumberColumn(
                "Conversion Rate", format="percent"
            ),
            "average_call_duration": st.column_config.NumberColumn(
                "Avg Call Duration (sec)", format="%.1f"
            ),
        },
    )
    figure = px.bar(
        segment_performance,
        x="segment",
        y="conversion_rate",
        labels={
            "segment": dimension.replace("_", " ").title(),
            "conversion_rate": "Conversion Rate",
        },
        hover_data=["contact_count", "subscriptions", "average_call_duration"],
    )
    figure.update_layout(**plotly_layout_defaults("Campaign Conversion Rate by Segment"))
    figure.update_yaxes(tickformat=".0%", range=[0, 1])
    st.plotly_chart(figure, use_container_width=True)

    st.subheader("Conversion by Current Campaign Contact Count")
    if contact_frequency.empty:
        render_empty_state(
            title="No Campaign Contact-Frequency Data",
            message="No observed campaign contact counts are available for this dataset.",
        )
    else:
        st.caption(
            "Each point shows observed conversion for an exact number of contacts. "
            "Differences are descriptive and do not prove that more calls cause conversion."
        )
        st.dataframe(
            contact_frequency,
            hide_index=True,
            use_container_width=True,
            column_config={
                "campaign_contacts": st.column_config.NumberColumn(
                    "Contacts in Current Campaign", format="%d"
                ),
                "contact_count": st.column_config.NumberColumn(
                    "Campaign Rows", format="%d"
                ),
                "subscriptions": st.column_config.NumberColumn(
                    "Subscriptions", format="%d"
                ),
                "conversion_rate": st.column_config.NumberColumn(
                    "Conversion Rate", format="percent"
                ),
                "average_call_duration": st.column_config.NumberColumn(
                    "Avg Call Duration (sec)", format="%.1f"
                ),
            },
        )
        frequency_figure = px.line(
            contact_frequency,
            x="campaign_contacts",
            y="conversion_rate",
            markers=True,
            labels={
                "campaign_contacts": "Contacts During Current Campaign",
                "conversion_rate": "Conversion Rate",
            },
            hover_data=["contact_count", "subscriptions", "average_call_duration"],
        )
        frequency_figure.update_layout(
            **plotly_layout_defaults("Conversion Rate by Campaign Contact Count")
        )
        frequency_figure.update_yaxes(tickformat=".0%", range=[0, 1])
        st.plotly_chart(frequency_figure, use_container_width=True)

    st.subheader("Logistic Regression Baseline Evaluation")
    st.caption(
        "Train a baseline on the selected registered dataset. Training runs only "
        "when requested and the result is retained for this dataset in the current session."
    )
    model_result_key = f"marketmind_banking_baseline_{selected_id}"
    if st.button(
        "Train Logistic Regression Baseline",
        key="marketmind_banking_train_baseline",
    ):
        try:
            with st.spinner("Training stratified logistic-regression baseline..."):
                model_result = train_bank_marketing_baseline(campaigns)
        except Exception as exc:
            logger.exception(
                "Unable to train banking baseline for dataset %s", selected_id
            )
            st.session_state.pop(model_result_key, None)
            render_error_state(
                title="Bank Marketing Baseline Could Not Be Trained",
                message=str(exc),
                detail=(
                    "Check that the selected dataset contains enough examples "
                    "from both subscription classes for a stratified holdout."
                ),
            )
        else:
            st.session_state[model_result_key] = model_result

    model_result = st.session_state.get(model_result_key)
    if model_result is not None:
        metrics = model_result.metrics
        render_kpi_row(
            [
                KpiItem(label="Model Accuracy", value=f"{metrics.accuracy:.1%}"),
                KpiItem(label="Model Precision", value=f"{metrics.precision:.1%}"),
                KpiItem(label="Model Recall", value=f"{metrics.recall:.1%}"),
                KpiItem(label="Model F1", value=f"{metrics.f1:.1%}"),
                KpiItem(label="Model ROC-AUC", value=f"{metrics.roc_auc:.3f}"),
                KpiItem(
                    label="Model Avg Precision",
                    value=f"{metrics.average_precision:.3f}",
                ),
            ]
        )
        st.caption(
            f"Stratified holdout: {model_result.train_size:,} training rows and "
            f"{model_result.test_size:,} test rows; random seed "
            f"{model_result.random_state}. Excluded post-contact feature(s): "
            f"{', '.join(model_result.excluded_features)}."
        )
        confusion = pd.DataFrame(
            model_result.confusion_matrix,
            index=["Actual: Not Subscribed", "Actual: Subscribed"],
            columns=["Predicted: Not Subscribed", "Predicted: Subscribed"],
        )
        st.dataframe(
            confusion,
            use_container_width=True,
        )
