"""Registered-data Banking & Marketing campaign performance dashboard."""

from __future__ import annotations

import logging
import re

import pandas as pd
import plotly.express as px
import streamlit as st
from sklearn.metrics import precision_recall_curve, roc_curve

from app.registry import normalize_industry_key
from app.ui.components import (
    KpiItem,
    render_empty_state,
    render_error_state,
    render_kpi_row,
    render_page_header,
)
from app.ui.theme import plotly_layout_defaults
from marketmind.banking_calibration import evaluate_probability_calibration
from marketmind.banking_comparison import compare_registered_bank_datasets
from marketmind.banking_frequency import aggregate_conversion_by_campaign_contacts
from marketmind.banking_history import aggregate_by_previous_contact_outcome
from marketmind.banking_metrics import (
    aggregate_campaign_by_segment,
    summarize_bank_campaign,
)
from marketmind.banking_model import train_bank_marketing_baseline
from marketmind.banking_segments import (
    aggregate_by_age_band,
    aggregate_by_balance_band,
)
from marketmind.banking_threshold import evaluate_classification_threshold
from marketmind.banking_timing import (
    aggregate_campaign_by_day,
    aggregate_campaign_by_month,
)
from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.ingestion import load_dataset
from marketmind.registry import DatasetRecord, load_registry

logger = logging.getLogger(__name__)
_SEGMENT_OPTIONS = ("job", "marital", "education", "contact", "month", "poutcome")


def _format_dataset_label(record: DatasetRecord) -> str:
    return f"{record.metadata.name} · {record.metadata.dataset_id}"


def _render_csv_export(
    dataframe: pd.DataFrame,
    dataset_id: str,
    export_type: str,
    label: str,
) -> None:
    """Offer an in-memory CSV export for one derived table."""
    if dataframe.empty:
        return
    safe_dataset_id = re.sub(r"[^A-Za-z0-9._-]+", "-", dataset_id).strip("-")
    safe_dataset_id = safe_dataset_id or "dataset"
    st.download_button(
        label=label,
        data=dataframe.to_csv(index=False).encode("utf-8"),
        file_name=f"{safe_dataset_id}-{export_type}.csv",
        mime="text/csv",
        key=f"marketmind_banking_export_{export_type}",
    )


def _render_registered_dataset_comparison(settings: Settings) -> None:
    """Render a per-dataset comparison without hiding incompatible records."""
    st.divider()
    st.subheader("Registered Banking Dataset Comparison")
    try:
        results = compare_registered_bank_datasets(settings)
    except Exception as exc:
        logger.exception("Unable to compare registered banking datasets")
        render_error_state(
            title="Banking Dataset Comparison Unavailable",
            message=str(exc),
        )
        return
    if not results:
        render_empty_state(
            title="No Banking Datasets Available for Comparison",
            message="Register Bank Marketing datasets to compare their campaign metrics.",
        )
        return

    comparison = pd.DataFrame(
        [
            {
                "Dataset": item.dataset_name,
                "Dataset ID": item.dataset_id,
                "Contacts": item.contact_count,
                "Subscriptions": item.subscriptions,
                "Conversion Rate": item.conversion_rate,
                "Observation Start": item.observation_start,
                "Observation End": item.observation_end,
                "Unavailable Reason": item.unavailable_reason,
            }
            for item in results
        ]
    )
    st.dataframe(comparison, hide_index=True, use_container_width=True)
    available = comparison.dropna(subset=["Conversion Rate"])
    if len(available) > 1:
        figure = px.bar(
            available,
            x="Dataset",
            y="Conversion Rate",
            hover_data=["Contacts", "Subscriptions"],
            labels={"Conversion Rate": "Conversion Rate"},
        )
        figure.update_layout(
            **plotly_layout_defaults("Registered Banking Dataset Conversion Comparison")
        )
        figure.update_yaxes(tickformat=".0%", range=[0, 1])
        st.plotly_chart(figure, use_container_width=True)


def _render_model_evaluation(campaigns: pd.DataFrame, dataset_id: str) -> None:
    """Render holdout-only diagnostic metrics and classification plots."""
    st.divider()
    st.subheader("Subscription Model Evaluation")
    try:
        evaluation = train_bank_marketing_baseline(campaigns)
    except DataContractError as exc:
        logger.info("Bank Marketing model evaluation unavailable: %s", exc)
        render_empty_state(
            title="Model Evaluation Unavailable",
            message=(
                "The selected dataset does not contain enough examples of both "
                "subscription outcomes for a stratified holdout evaluation."
            ),
            detail=str(exc),
        )
        return

    metrics = evaluation.metrics
    render_kpi_row(
        [
            KpiItem(label="Accuracy", value=f"{metrics.accuracy:.1%}"),
            KpiItem(label="Precision", value=f"{metrics.precision:.1%}"),
            KpiItem(label="Recall", value=f"{metrics.recall:.1%}"),
            KpiItem(label="F1 Score", value=f"{metrics.f1:.1%}"),
            KpiItem(label="ROC-AUC", value=f"{metrics.roc_auc:.3f}"),
            KpiItem(label="Average Precision", value=f"{metrics.average_precision:.3f}"),
        ]
    )
    st.caption(
        f"Stratified holdout: {evaluation.test_size:,} rows. "
        "The post-contact duration feature is excluded. These are split-dependent "
        "evaluation estimates, not guaranteed production performance."
    )

    actual = list(evaluation.holdout_actual)
    probabilities = list(evaluation.holdout_probabilities)
    false_positive_rate, true_positive_rate, _ = roc_curve(actual, probabilities)
    precision, recall, _ = precision_recall_curve(actual, probabilities)

    roc_column, pr_column = st.columns(2)
    with roc_column:
        roc_figure = px.line(
            x=false_positive_rate,
            y=true_positive_rate,
            labels={
                "x": "False Positive Rate",
                "y": "True Positive Rate",
            },
        )
        roc_figure.add_scatter(
            x=[0, 1],
            y=[0, 1],
            mode="lines",
            name="Chance",
            line={"dash": "dash"},
        )
        roc_figure.update_layout(**plotly_layout_defaults("ROC Curve"))
        roc_figure.update_xaxes(range=[0, 1])
        roc_figure.update_yaxes(range=[0, 1])
        st.plotly_chart(roc_figure, use_container_width=True)
    with pr_column:
        pr_figure = px.line(
            x=recall,
            y=precision,
            labels={"x": "Recall", "y": "Precision"},
        )
        pr_figure.add_hline(
            y=evaluation.holdout_positive_rate,
            line_dash="dash",
            annotation_text="Holdout prevalence",
        )
        pr_figure.update_layout(**plotly_layout_defaults("Precision-Recall Curve"))
        pr_figure.update_xaxes(range=[0, 1])
        pr_figure.update_yaxes(range=[0, 1])
        st.plotly_chart(pr_figure, use_container_width=True)

    confusion_figure = px.imshow(
        [list(row) for row in evaluation.confusion_matrix],
        x=["Predicted: No", "Predicted: Yes"],
        y=["Actual: No", "Actual: Yes"],
        text_auto=True,
        aspect="auto",
        labels={"x": "Predicted outcome", "y": "Actual outcome", "color": "Rows"},
    )
    confusion_figure.update_layout(**plotly_layout_defaults("Confusion Matrix"))
    st.plotly_chart(confusion_figure, use_container_width=True)

    st.subheader("Decision Threshold Explorer")
    st.caption(
        "Adjust the probability cutoff on the same held-out predictions. This is a "
        "diagnostic, not a retrained model or a universally optimal threshold."
    )
    selected_threshold = st.slider(
        "Positive-class probability threshold",
        min_value=0.0,
        max_value=1.0,
        value=0.5,
        step=0.05,
        key="marketmind_banking_decision_threshold",
    )
    threshold_result = evaluate_classification_threshold(
        evaluation.holdout_actual,
        evaluation.holdout_probabilities,
        selected_threshold,
    )
    render_kpi_row(
        [
            KpiItem(label="Threshold", value=f"{threshold_result.threshold:.2f}"),
            KpiItem(label="Precision", value=f"{threshold_result.precision:.1%}"),
            KpiItem(label="Recall", value=f"{threshold_result.recall:.1%}"),
            KpiItem(label="Specificity", value=f"{threshold_result.specificity:.1%}"),
            KpiItem(label="F1 at threshold", value=f"{threshold_result.f1:.1%}"),
        ]
    )
    threshold_figure = px.imshow(
        [list(row) for row in threshold_result.confusion_matrix],
        x=["Predicted: No", "Predicted: Yes"],
        y=["Actual: No", "Actual: Yes"],
        text_auto=True,
        aspect="auto",
        labels={"x": "Predicted outcome", "y": "Actual outcome", "color": "Rows"},
    )
    threshold_figure.update_layout(
        **plotly_layout_defaults("Confusion Matrix at Selected Threshold")
    )
    st.plotly_chart(threshold_figure, use_container_width=True)

    st.subheader("Probability Calibration")
    calibration = evaluate_probability_calibration(
        evaluation.holdout_actual,
        evaluation.holdout_probabilities,
    )
    st.metric("Brier Score", f"{calibration.brier_score:.3f}")
    st.caption(
        "Lower Brier scores indicate better probability accuracy. Each point aggregates "
        "only holdout predictions in its fixed-width probability bin; empty bins are omitted."
    )
    if calibration.bins:
        calibration_frame = pd.DataFrame(
            [
                {
                    "Probability interval": (
                        f"[{item.lower_bound:.1f}, {item.upper_bound:.1f}"
                        + ("]" if item.upper_bound == 1.0 else ")")
                    ),
                    "Predictions": item.sample_count,
                    "Mean predicted probability": item.mean_probability,
                    "Observed subscription rate": item.observed_rate,
                }
                for item in calibration.bins
            ]
        )
        st.dataframe(calibration_frame, hide_index=True, use_container_width=True)
        _render_csv_export(
            calibration_frame, dataset_id, "model-calibration", "Download calibration CSV"
        )
        calibration_figure = px.line(
            calibration_frame,
            x="Mean predicted probability",
            y="Observed subscription rate",
            markers=True,
        )
        calibration_figure.add_scatter(
            x=[0, 1],
            y=[0, 1],
            mode="lines",
            name="Perfect calibration",
            line={"dash": "dash"},
        )
        calibration_figure.update_layout(
            **plotly_layout_defaults("Holdout Probability Reliability")
        )
        calibration_figure.update_xaxes(range=[0, 1])
        calibration_figure.update_yaxes(range=[0, 1])
        st.plotly_chart(calibration_figure, use_container_width=True)
    else:
        st.info("No populated probability bins are available for this holdout sample.")

    st.subheader("Model Feature Effects")
    st.caption(
        "Ranked by absolute fitted logistic-regression coefficient. Numeric inputs are "
        "standardized; categorical values are one-hot encoded. These associations are "
        "not causal effects and are calculated from the training partition only."
    )
    feature_count = len(evaluation.feature_effects)
    top_n = st.slider(
        "Features to display",
        min_value=1,
        max_value=feature_count,
        value=min(15, feature_count),
        key="marketmind_banking_feature_top_n",
    )
    effects = pd.DataFrame(
        [
            {
                "Rank": item.rank,
                "Feature": item.feature,
                "Coefficient": item.coefficient,
                "Absolute coefficient": item.absolute_coefficient,
                "Direction": item.direction,
            }
            for item in evaluation.feature_effects[:top_n]
        ]
    )
    st.dataframe(effects, hide_index=True, use_container_width=True)
    _render_csv_export(
        effects, dataset_id, "model-feature-effects", "Download feature-effects CSV"
    )
    importance_figure = px.bar(
        effects.sort_values("Absolute coefficient", ascending=True),
        x="Coefficient",
        y="Feature",
        orientation="h",
        color="Direction",
        labels={"Coefficient": "Logistic-regression coefficient"},
    )
    importance_figure.update_layout(
        **plotly_layout_defaults("Largest Fitted Model Coefficients")
    )
    st.plotly_chart(importance_figure, use_container_width=True)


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
    _render_csv_export(
        segment_performance, selected_id, "segment-performance", "Download segment CSV"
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
        _render_csv_export(
            contact_frequency, selected_id, "contact-frequency", "Download contact-frequency CSV"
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

    st.subheader("Previous Campaign Contact History")
    try:
        history_performance = aggregate_by_previous_contact_outcome(campaigns)
    except Exception as exc:
        logger.exception("Unable to analyze previous campaign contact history")
        render_error_state(
            title="Previous Contact Analysis Unavailable",
            message=str(exc),
        )
    else:
        if history_performance.empty:
            render_empty_state(
                title="No Previous Contact History",
                message="No campaign-history rows are available for this dataset.",
            )
        else:
            st.caption(
                "Groups use the previous-contact count, days-since-contact sentinel, "
                "and prior outcome. Inconsistent combinations remain separately visible."
            )
            st.dataframe(history_performance, hide_index=True, use_container_width=True)
            _render_csv_export(
                history_performance, selected_id, "previous-contact-history", "Download history CSV"
            )
            history_figure = px.bar(
                history_performance,
                x="previous_contact_status",
                y="conversion_rate",
                labels={
                    "previous_contact_status": "Previous Contact Status",
                    "conversion_rate": "Conversion Rate",
                },
                hover_data=["contact_count", "subscriptions"],
            )
            history_figure.update_layout(
                **plotly_layout_defaults("Current Conversion by Previous Contact History")
            )
            history_figure.update_yaxes(tickformat=".0%", range=[0, 1])
            st.plotly_chart(history_figure, use_container_width=True)

    st.subheader("Campaign Timing Patterns")
    try:
        monthly_timing = aggregate_campaign_by_month(campaigns)
        daily_timing = aggregate_campaign_by_day(campaigns)
    except Exception as exc:
        logger.exception("Unable to aggregate Banking campaign timing")
        render_error_state(
            title="Campaign Timing Analysis Unavailable",
            message=str(exc),
        )
    else:
        if monthly_timing.empty:
            render_empty_state(
                title="No Monthly Campaign Timing Data",
                message="No observed campaign months are available for this dataset.",
            )
        else:
            st.markdown("**Conversion by Calendar Month**")
            st.dataframe(monthly_timing, hide_index=True, use_container_width=True)
            _render_csv_export(
                monthly_timing,
                selected_id,
                "campaign-monthly-timing",
                "Download monthly timing CSV",
            )
            month_figure = px.line(
                monthly_timing,
                x="month",
                y="conversion_rate",
                markers=True,
                labels={"month": "Calendar Month", "conversion_rate": "Conversion Rate"},
            )
            month_figure.update_layout(
                **plotly_layout_defaults("Campaign Conversion by Calendar Month")
            )
            month_figure.update_yaxes(tickformat=".0%", range=[0, 1])
            st.plotly_chart(month_figure, use_container_width=True)

        if daily_timing.empty:
            render_empty_state(
                title="No Day-of-Month Campaign Timing Data",
                message="No observed campaign days are available for this dataset.",
            )
        else:
            st.markdown("**Conversion by Day of Month**")
            st.dataframe(daily_timing, hide_index=True, use_container_width=True)
            _render_csv_export(
                daily_timing, selected_id, "campaign-daily-timing", "Download daily timing CSV"
            )
            day_figure = px.line(
                daily_timing,
                x="day_of_month",
                y="conversion_rate",
                markers=True,
                labels={"day_of_month": "Day of Month", "conversion_rate": "Conversion Rate"},
            )
            day_figure.update_layout(
                **plotly_layout_defaults("Campaign Conversion by Day of Month")
            )
            day_figure.update_yaxes(tickformat=".0%", range=[0, 1])
            st.plotly_chart(day_figure, use_container_width=True)

    st.subheader("Age and Account-Balance Segments")
    try:
        age_segments = aggregate_by_age_band(campaigns)
        balance_segments = aggregate_by_balance_band(campaigns)
    except Exception as exc:
        logger.exception("Unable to aggregate age and balance segments")
        render_error_state(
            title="Age and Balance Segmentation Unavailable",
            message=str(exc),
        )
    else:
        st.markdown("**Campaign Conversion by Age Band**")
        st.dataframe(age_segments, hide_index=True, use_container_width=True)
        _render_csv_export(
            age_segments, selected_id, "age-segments", "Download age segments CSV"
        )
        age_figure = px.bar(
            age_segments,
            x="age_band",
            y="conversion_rate",
            labels={"age_band": "Age Band", "conversion_rate": "Conversion Rate"},
            hover_data=["contact_count", "subscriptions"],
        )
        age_figure.update_layout(
            **plotly_layout_defaults("Campaign Conversion by Age Band")
        )
        age_figure.update_yaxes(tickformat=".0%", range=[0, 1])
        st.plotly_chart(age_figure, use_container_width=True)

        st.markdown("**Campaign Conversion by Account-Balance Band**")
        st.dataframe(balance_segments, hide_index=True, use_container_width=True)
        _render_csv_export(
            balance_segments, selected_id, "balance-segments", "Download balance segments CSV"
        )
        balance_figure = px.bar(
            balance_segments,
            x="balance_band",
            y="conversion_rate",
            labels={
                "balance_band": "Account-Balance Band",
                "conversion_rate": "Conversion Rate",
            },
            hover_data=["contact_count", "subscriptions"],
        )
        balance_figure.update_layout(
            **plotly_layout_defaults("Campaign Conversion by Account-Balance Band")
        )
        balance_figure.update_yaxes(tickformat=".0%", range=[0, 1])
        st.plotly_chart(balance_figure, use_container_width=True)

    _render_model_evaluation(campaigns, selected_id)
    _render_registered_dataset_comparison(settings)
