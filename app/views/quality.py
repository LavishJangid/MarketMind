"""Dataset quality and validation dashboard for registered MarketMind datasets."""

from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from app.ui.components import (
    KpiItem,
    render_empty_state,
    render_error_state,
    render_kpi_row,
    render_page_header,
)
from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.ingestion import load_dataset
from marketmind.quality import ColumnQualityProfile, profile_dataframe
from marketmind.quality_rules import ColumnQualityRule
from marketmind.registry import DatasetRecord, load_registry
from marketmind.validation_report import build_dataset_validation_report

logger = logging.getLogger(__name__)


def _dataset_label(record: DatasetRecord) -> str:
    """Return a readable dataset name without hiding its stable identifier."""
    return f"{record.metadata.name} · {record.metadata.dataset_id}"


def _collect_quality_rules(
    columns: tuple[ColumnQualityProfile, ...],
    dataset_id: str,
) -> dict[str, ColumnQualityRule]:
    """Collect optional, session-local quality rules for the selected dataset."""
    rules: dict[str, ColumnQualityRule] = {}
    with st.expander("Configure quality rules", expanded=False):
        st.caption(
            "Rules apply to this validation run only. They do not change the "
            "registered dataset or persist configuration."
        )
        for index, column in enumerate(columns):
            st.markdown(f"**{column.name}** · {column.dtype}")
            null_col, unique_col = st.columns(2)
            with null_col:
                enforce_nulls = st.checkbox(
                    "Limit null percentage",
                    key=f"mm_quality_null_enabled_{dataset_id}_{index}",
                )
            with unique_col:
                unique = st.checkbox(
                    "Values must be unique",
                    key=f"mm_quality_unique_{dataset_id}_{index}",
                )

            max_null_fraction = None
            if enforce_nulls:
                max_null_fraction = st.slider(
                    f"Maximum null fraction · {column.name}",
                    min_value=0.0,
                    max_value=1.0,
                    value=0.0,
                    step=0.05,
                    key=f"mm_quality_null_limit_{dataset_id}_{index}",
                )

            minimum = None
            maximum = None
            if column.minimum is not None and column.maximum is not None:
                enforce_range = st.checkbox(
                    "Enforce numeric range",
                    key=f"mm_quality_range_enabled_{dataset_id}_{index}",
                )
                if enforce_range:
                    min_col, max_col = st.columns(2)
                    with min_col:
                        minimum = st.number_input(
                            f"Minimum · {column.name}",
                            value=float(column.minimum),
                            key=f"mm_quality_min_{dataset_id}_{index}",
                        )
                    with max_col:
                        maximum = st.number_input(
                            f"Maximum · {column.name}",
                            value=float(column.maximum),
                            key=f"mm_quality_max_{dataset_id}_{index}",
                        )

            if enforce_nulls or unique or minimum is not None or maximum is not None:
                rules[column.name] = ColumnQualityRule(
                    max_null_fraction=max_null_fraction,
                    unique=unique,
                    minimum=minimum,
                    maximum=maximum,
                )
    return rules


def _render_schema_drift(report: object) -> None:
    """Render schema differences without implying that stored data was repaired."""
    drift = report.schema_drift
    st.subheader("Schema drift")
    if not drift.is_drifted:
        st.success("No schema drift detected. Stored and actual schemas match.")
        return

    st.warning("The stored schema differs from the actual Parquet schema.")
    if drift.missing_columns:
        st.markdown("**Missing columns**")
        st.write(", ".join(drift.missing_columns))
    if drift.unexpected_columns:
        st.markdown("**Unexpected columns**")
        st.write(", ".join(drift.unexpected_columns))
    if drift.type_mismatches:
        st.markdown("**Data type mismatches**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Column": item.column,
                        "Expected dtype": item.expected_dtype,
                        "Actual type": item.actual_type,
                    }
                    for item in drift.type_mismatches
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )


def render_dataset_quality_dashboard(settings: Settings) -> None:
    """Render read-only quality diagnostics for registered datasets."""
    render_page_header(
        title="Dataset Quality & Validation",
        subtitle=(
            "Profile registered datasets, inspect schema drift, and run optional "
            "column-level quality rules."
        ),
        badge="Data Quality",
    )

    try:
        records = tuple(load_registry(settings))
    except (DataContractError, OSError, ValueError) as exc:
        logger.exception("Unable to load datasets for the quality dashboard")
        render_error_state(
            title="Dataset Registry Error",
            message=str(exc),
            detail="Check the configured data directory and registry contents.",
        )
        return

    if not records:
        render_empty_state(
            title="No Registered Datasets",
            message=(
                "Register a dataset before running quality profiling and validation. "
                "No sample or fabricated metrics are displayed."
            ),
            detail=f"Configured data directory: {settings.data_dir}",
        )
        return

    records_by_id = {record.metadata.dataset_id: record for record in records}
    selected_id = st.selectbox(
        "Select dataset",
        options=list(records_by_id),
        format_func=lambda dataset_id: _dataset_label(records_by_id[dataset_id]),
        key="marketmind_quality_dataset",
    )

    try:
        dataframe = load_dataset(settings, selected_id)
        profile = profile_dataframe(dataframe)
        rules = _collect_quality_rules(profile.columns, selected_id)
        report = build_dataset_validation_report(settings, selected_id, rules)
    except Exception as exc:
        logger.exception("Dataset quality validation failed for %s", selected_id)
        render_error_state(
            title="Dataset Validation Unavailable",
            message=str(exc),
            detail=(
                "The dataset could not be profiled or its stored schema could not be "
                "validated. Check the registry entry and Parquet file."
            ),
        )
        return

    if report.schema_drift.is_drifted or not report.quality_validation.is_valid:
        status = "Failed"
    elif not rules or profile.row_count == 0 or profile.column_count == 0:
        status = "Warning"
    else:
        status = "Valid"

    violation_count = len(report.quality_validation.violations)
    render_kpi_row(
        [
            KpiItem(label="Rows", value=f"{profile.row_count:,}"),
            KpiItem(label="Columns", value=f"{profile.column_count:,}"),
            KpiItem(label="Duplicate rows", value=f"{profile.duplicate_row_count:,}"),
            KpiItem(label="Quality violations", value=f"{violation_count:,}"),
            KpiItem(label="Memory usage", value=f"{profile.memory_usage_bytes:,} B"),
            KpiItem(label="Constant columns", value=f"{profile.constant_column_count:,}"),
            KpiItem(label="Validation status", value=status),
        ]
    )

    st.subheader("Column quality profile")
    if profile.columns:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Column": column.name,
                        "Data type": column.dtype,
                        "Null count": column.null_count,
                        "Null %": f"{column.null_fraction:.1%}",
                        "Blank strings": column.blank_string_count,
                        "Unique values": column.unique_count,
                        "Constant": column.is_constant,
                        "Infinite values": column.non_finite_count,
                        "Memory (bytes)": column.memory_usage_bytes,
                        "Minimum": column.minimum,
                        "Maximum": column.maximum,
                        "Mean": column.mean,
                        "Median": column.median,
                    }
                    for column in profile.columns
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("This dataset has rows but no columns to profile.")

    _render_schema_drift(report)

    st.subheader("Quality rule results")
    if not rules:
        st.info(
            "No quality rules were enabled. Profiling and schema checks ran, "
            "but no configured quality-rule pass is claimed."
        )
    elif report.quality_validation.is_valid:
        st.success(f"All {len(rules)} configured column rule set(s) passed.")
    else:
        st.error(f"{violation_count} quality rule violation(s) detected.")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Column": item.column,
                        "Failed rule": item.rule,
                        "Observed": str(item.observed),
                        "Expected": str(item.expected),
                    }
                    for item in report.quality_validation.violations
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.caption(
        "Read-only validation: dataset rows and registry metadata are not modified. "
        "Configured rules apply only to the current Streamlit session."
    )
