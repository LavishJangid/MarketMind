"""Retail sales overview dashboard backed by registered Parquet datasets."""

from __future__ import annotations

import logging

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
from marketmind.ingestion import load_dataset
from marketmind.registry import DatasetRecord, load_registry
from marketmind.retail_metrics import aggregate_daily_sales, summarize_retail_sales
from marketmind.retail_products import aggregate_product_performance

logger = logging.getLogger(__name__)


def _format_dataset_label(record: DatasetRecord) -> str:
    return f"{record.metadata.name} · {record.metadata.dataset_id}"


def render_retail_dashboard(settings: Settings) -> None:
    """Render registered retail dataset selection and sales/product analytics."""
    render_page_header(
        title="Retail & E-commerce",
        subtitle="Sales performance overview from validated, registered retail transactions.",
        badge="Retail Analytics",
    )

    try:
        retail_records = tuple(
            record
            for record in load_registry(settings)
            if normalize_industry_key(record.metadata.industry) == "retail"
        )
    except Exception as exc:
        logger.exception("Unable to load the retail dataset registry")
        render_error_state(
            title="Retail Dataset Registry Error",
            message=str(exc),
            detail="Check the configured data directory and registry contents.",
        )
        return

    if not retail_records:
        render_empty_state(
            title="No Retail Datasets Registered",
            message=(
                "Register a prepared retail transaction dataset to enable sales KPIs "
                "and revenue trends. No sample or simulated metrics are shown."
            ),
            detail=f"Configured data directory: {settings.data_dir}",
        )
        return

    records_by_id = {record.metadata.dataset_id: record for record in retail_records}
    dataset_ids = list(records_by_id)
    selected_id = st.selectbox(
        "Select Retail Dataset",
        options=dataset_ids,
        format_func=lambda dataset_id: _format_dataset_label(records_by_id[dataset_id]),
        key="marketmind_retail_dataset",
    )

    try:
        transactions = load_dataset(settings, selected_id)
        summary = summarize_retail_sales(transactions)
        daily_sales = aggregate_daily_sales(transactions)
        product_performance = aggregate_product_performance(transactions)
    except Exception as exc:
        logger.exception("Unable to build retail analytics for dataset %s", selected_id)
        render_error_state(
            title="Retail Dataset Could Not Be Analyzed",
            message=str(exc),
            detail=(
                "The selected dataset must contain prepared retail transaction "
                "columns and be readable as a registered Parquet file."
            ),
        )
        return

    if transactions.empty:
        render_empty_state(
            title="Retail Dataset Contains No Transactions",
            message="The selected dataset is valid but contains no sales rows.",
            detail=f"Dataset: {selected_id}",
        )
        return

    render_kpi_row(
        [
            KpiItem(
                label="Gross Revenue",
                value=f"{summary.gross_revenue:,.2f}",
                help_text="Sum of quantity multiplied by unit price, in the source currency.",
            ),
            KpiItem(label="Units Sold", value=f"{summary.units_sold:,}"),
            KpiItem(label="Invoices", value=f"{summary.invoice_count:,}"),
            KpiItem(label="Products", value=f"{summary.product_count:,}"),
            KpiItem(
                label="Average Order Value",
                value=f"{summary.average_order_value:,.2f}",
                help_text="Gross revenue divided by distinct invoice count.",
            ),
        ]
    )

    st.subheader("Daily Revenue Trend")
    if daily_sales.empty:
        render_empty_state(
            title="No Daily Sales Available",
            message="No valid daily revenue observations are available for this dataset.",
        )
        return

    figure = px.line(
        daily_sales,
        x="date",
        y="gross_revenue",
        markers=True,
        labels={"date": "Invoice Date", "gross_revenue": "Gross Revenue"},
    )
    figure.update_layout(**plotly_layout_defaults("Daily Gross Revenue"))
    st.plotly_chart(figure, use_container_width=True)

    st.subheader("Product Performance")
    if product_performance.empty:
        render_empty_state(
            title="No Product Performance Available",
            message="No product-level sales observations are available for this dataset.",
        )
        return

    maximum_products = min(20, len(product_performance))
    product_limit = st.slider(
        "Top products to display",
        min_value=1,
        max_value=maximum_products,
        value=min(10, maximum_products),
        key="marketmind_retail_product_limit",
    )
    top_products = product_performance.head(product_limit).copy()
    st.caption(
        f"Showing the top {len(top_products)} of {len(product_performance)} products "
        "ranked by gross revenue."
    )
    st.dataframe(
        top_products,
        hide_index=True,
        use_container_width=True,
        column_config={
            "stock_code": st.column_config.TextColumn("Product Code"),
            "description": st.column_config.TextColumn("Description"),
            "units_sold": st.column_config.NumberColumn("Units Sold", format="%d"),
            "gross_revenue": st.column_config.NumberColumn(
                "Gross Revenue", format="%.2f"
            ),
            "invoice_count": st.column_config.NumberColumn("Invoices", format="%d"),
            "average_selling_price": st.column_config.NumberColumn(
                "Avg. Selling Price", format="%.2f"
            ),
        },
    )

    product_figure = px.bar(
        top_products,
        x="stock_code",
        y="gross_revenue",
        hover_data=[
            "description",
            "units_sold",
            "invoice_count",
            "average_selling_price",
        ],
        category_orders={"stock_code": top_products["stock_code"].tolist()},
        labels={
            "stock_code": "Product Code",
            "gross_revenue": "Gross Revenue",
            "description": "Description",
            "units_sold": "Units Sold",
            "invoice_count": "Invoices",
            "average_selling_price": "Avg. Selling Price",
        },
    )
    product_figure.update_layout(
        **plotly_layout_defaults("Top Products by Gross Revenue")
    )
    st.plotly_chart(product_figure, use_container_width=True)
