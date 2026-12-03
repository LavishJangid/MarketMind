"""Cross-industry registered dataset catalog and validation status view."""

from __future__ import annotations

import logging

import pandas as pd
import streamlit as st

from app.ui.components import render_empty_state, render_error_state, render_page_header
from marketmind.catalog import DatasetCatalogEntry, build_dataset_catalog
from marketmind.config import Settings

logger = logging.getLogger(__name__)


def _catalog_frame(entries: tuple[DatasetCatalogEntry, ...]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Dataset ID": item.dataset_id,
                "Name": item.name,
                "Industry": item.industry,
                "Created At": item.created_at.isoformat(),
                "Schema": "Available" if item.schema_available else "Not recorded",
                "Rows": item.row_count,
                "Storage Size (bytes)": item.storage_size_bytes,
                "Validation": item.validation_state,
                "Details": item.validation_detail or "—",
            }
            for item in entries
        ]
    )


def render_dataset_catalog(settings: Settings) -> None:
    """Render a read-only cross-industry catalog with industry/state filters."""
    render_page_header(
        title="Dataset Catalog",
        subtitle=(
            "A read-only inventory of registered datasets, stored schemas, "
            "Parquet metadata, and validation state."
        ),
        badge="Cross-Industry Catalog",
    )
    try:
        entries = build_dataset_catalog(settings)
    except Exception as exc:
        logger.exception("Unable to build the cross-industry dataset catalog")
        render_error_state(
            title="Dataset Catalog Unavailable",
            message=str(exc),
        )
        return

    if not entries:
        render_empty_state(
            title="No Datasets Registered",
            message=(
                "Register datasets from a supported industry to populate the "
                "cross-industry catalog. No sample records are displayed."
            ),
            detail=f"Configured data directory: {settings.data_dir}",
        )
        return

    industry_options = ["All"] + sorted({item.industry for item in entries})
    state_options = ["All", "Valid", "Failed", "Unavailable"]
    industry_filter = st.selectbox(
        "Filter by industry",
        options=industry_options,
        key="marketmind_catalog_industry",
    )
    state_filter = st.selectbox(
        "Filter by validation state",
        options=state_options,
        key="marketmind_catalog_validation",
    )
    filtered = tuple(
        item
        for item in entries
        if (industry_filter == "All" or item.industry == industry_filter)
        and (state_filter == "All" or item.validation_state == state_filter)
    )
    valid_count = sum(item.validation_state == "Valid" for item in entries)
    unavailable_count = sum(
        item.validation_state == "Unavailable" for item in entries
    )
    st.metric("Registered Datasets", f"{len(entries):,}")
    st.metric("Valid Datasets", f"{valid_count:,}")
    st.metric("Validation Unavailable", f"{unavailable_count:,}")

    if not filtered:
        render_empty_state(
            title="No Datasets Match These Filters",
            message="Change the industry or validation-state filter to see other records.",
        )
        return
    st.dataframe(
        _catalog_frame(filtered),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "Validation is read-only. Missing or incompatible datasets remain listed "
        "with their own unavailable reason; one failure does not hide other records."
    )
