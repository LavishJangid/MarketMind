"""Retail sales overview dashboard backed by registered Parquet datasets."""

from __future__ import annotations

import logging

import plotly.express as px
import plotly.graph_objects as go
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
from marketmind.retail_cohorts import (
    build_cohort_retention_matrix,
    calculate_customer_cohort_retention,
)
from marketmind.retail_concentration import calculate_product_revenue_concentration
from marketmind.retail_customer_concentration import (
    calculate_customer_revenue_concentration,
)
from marketmind.retail_customers import calculate_customer_rfm
from marketmind.retail_metrics import aggregate_daily_sales, summarize_retail_sales
from marketmind.retail_orders import (
    aggregate_invoice_performance,
    summarize_order_economics,
)
from marketmind.retail_products import aggregate_product_performance
from marketmind.retail_repeat import (
    aggregate_customer_purchase_frequency,
    summarize_repeat_purchase_behavior,
)
from marketmind.retail_weekdays import aggregate_weekday_sales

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
        revenue_concentration = calculate_product_revenue_concentration(transactions)
        invoice_performance = aggregate_invoice_performance(transactions)
        order_summary = summarize_order_economics(transactions)
        weekday_sales = aggregate_weekday_sales(transactions)
        if "customer_id" in transactions.columns:
            purchase_frequency = aggregate_customer_purchase_frequency(transactions)
            repeat_summary = summarize_repeat_purchase_behavior(transactions)
            customer_concentration = calculate_customer_revenue_concentration(
                transactions
            )
        else:
            purchase_frequency = None
            repeat_summary = None
            customer_concentration = None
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

    st.subheader("Customer RFM Analysis")
    if "customer_id" not in transactions.columns:
        render_empty_state(
            title="Customer IDs Unavailable",
            message=(
                "This dataset does not contain customer identifiers, so customer-level "
                "RFM metrics cannot be calculated. Sales and product analytics remain available."
            ),
        )
    else:
        try:
            customer_rfm = calculate_customer_rfm(transactions)
        except Exception as exc:
            logger.exception(
                "Unable to calculate customer RFM for dataset %s", selected_id
            )
            render_error_state(
                title="Customer RFM Analysis Unavailable",
                message=str(exc),
                detail=(
                    "Check customer identifiers and transaction dates in the selected dataset."
                ),
            )
        else:
            if customer_rfm.empty:
                render_empty_state(
                    title="No Identified Customers",
                    message=(
                        "No valid customer identifiers are available in this dataset. "
                        "Customer-level metrics are omitted rather than inferred."
                    ),
                )
            else:
                analysis_date = transactions["invoice_date"].max().normalize()
                st.caption(
                    "Raw RFM metrics; no quantile scores or segment labels are assigned. "
                    f"Reference date: {analysis_date.date()} (latest transaction date)."
                )
                st.metric("Identified Customers", f"{len(customer_rfm):,}")

                ranked_customers = customer_rfm.sort_values(
                    ["monetary_value", "customer_id"],
                    ascending=[False, True],
                    kind="mergesort",
                )
                maximum_customers = min(50, len(ranked_customers))
                customer_limit = st.slider(
                    "Top customers by monetary value",
                    min_value=1,
                    max_value=maximum_customers,
                    value=min(20, maximum_customers),
                    key="marketmind_retail_customer_limit",
                )
                top_customers = ranked_customers.head(customer_limit)
                st.caption(
                    f"Showing the top {len(top_customers)} of {len(ranked_customers)} "
                    "identified customers by monetary value."
                )
                st.dataframe(
                    top_customers,
                    hide_index=True,
                    use_container_width=True,
                    column_config={
                        "customer_id": st.column_config.NumberColumn(
                            "Customer ID", format="%d"
                        ),
                        "first_purchase_date": st.column_config.DateColumn(
                            "First Purchase"
                        ),
                        "last_purchase_date": st.column_config.DateColumn(
                            "Last Purchase"
                        ),
                        "recency_days": st.column_config.NumberColumn(
                            "Recency (Days)", format="%d"
                        ),
                        "frequency": st.column_config.NumberColumn(
                            "Frequency (Invoices)", format="%d"
                        ),
                        "monetary_value": st.column_config.NumberColumn(
                            "Monetary Value", format="%.2f"
                        ),
                    },
                )

                customer_figure = px.scatter(
                    customer_rfm,
                    x="frequency",
                    y="monetary_value",
                    color="recency_days",
                    hover_data=["customer_id"],
                    labels={
                        "frequency": "Frequency (Distinct Invoices)",
                        "monetary_value": "Monetary Value",
                        "recency_days": "Recency (Days)",
                        "customer_id": "Customer ID",
                    },
                )
                customer_figure.update_layout(
                    **plotly_layout_defaults("Customer Frequency vs Monetary Value")
                )
                st.plotly_chart(customer_figure, use_container_width=True)

    st.subheader("Customer Cohort Retention")
    if "customer_id" not in transactions.columns:
        render_empty_state(
            title="Customer IDs Unavailable",
            message=(
                "Cohort retention requires customer identifiers. "
                "Sales and product analytics remain available."
            ),
        )
    else:
        try:
            cohort_data = calculate_customer_cohort_retention(transactions)
            cohort_matrix = build_cohort_retention_matrix(transactions)
        except Exception as exc:
            logger.exception(
                "Unable to calculate customer cohort retention for dataset %s",
                selected_id,
            )
            render_error_state(
                title="Customer Cohort Analysis Unavailable",
                message=str(exc),
                detail="Check customer identifiers and transaction dates in the selected dataset.",
            )
        else:
            if cohort_data.empty or cohort_matrix.empty:
                render_empty_state(
                    title="No Customer Cohort Data",
                    message=(
                        "No valid customer identifiers are available for cohort analysis. "
                        "Unobserved cohort ages are not treated as zero retention."
                    ),
                )
            else:
                cohort_count = int(cohort_data["cohort_month"].nunique())
                st.metric("Customer Cohorts", f"{cohort_count:,}")
                partial_months = cohort_data.loc[
                    cohort_data["is_partial_month"], "activity_month"
                ].drop_duplicates()
                if not partial_months.empty:
                    latest_partial = partial_months.max().strftime("%B %Y")
                    st.warning(
                        f"{latest_partial} is a partial observation month; "
                        "latest-month retention may be understated."
                    )
                st.caption(
                    "Rows are acquisition cohorts; columns are months since first purchase. "
                    "Blank cells mean the cohort age has not yet been observed."
                )

                cohort_figure = go.Figure(
                    data=go.Heatmap(
                        z=cohort_matrix.to_numpy(dtype=float),
                        x=cohort_matrix.columns.tolist(),
                        y=cohort_matrix.index.strftime("%Y-%m").tolist(),
                        zmin=0,
                        zmax=1,
                        colorscale="Blues",
                        colorbar={"title": "Retention"},
                        hovertemplate=(
                            "Cohort: %{y}<br>Months since first purchase: %{x}"
                            "<br>Retention: %{z:.1%}<extra></extra>"
                        ),
                    )
                )
                cohort_figure.update_layout(
                    **plotly_layout_defaults("Monthly Customer Cohort Retention")
                )
                st.plotly_chart(cohort_figure, use_container_width=True)
                st.dataframe(
                    cohort_data,
                    hide_index=True,
                    use_container_width=True,
                    column_config={
                        "cohort_month": st.column_config.DateColumn("Cohort Month"),
                        "activity_month": st.column_config.DateColumn("Activity Month"),
                        "cohort_index": st.column_config.NumberColumn(
                            "Months Since First Purchase", format="%d"
                        ),
                        "cohort_size": st.column_config.NumberColumn(
                            "Cohort Size", format="%d"
                        ),
                        "active_customers": st.column_config.NumberColumn(
                            "Active Customers", format="%d"
                        ),
                        "retention_rate": st.column_config.NumberColumn(
                            "Retention Rate", format="percent"
                        ),
                        "is_partial_month": st.column_config.CheckboxColumn(
                            "Partial Month"
                        ),
                    },
                )

    st.subheader("Revenue Concentration (80/20 Analysis)")
    if revenue_concentration.empty:
        render_empty_state(
            title="No Revenue Concentration Available",
            message=(
                "No product-level revenue observations are available for this dataset."
            ),
        )
    else:
        required_products = revenue_concentration.loc[
            revenue_concentration["is_within_threshold"]
        ]
        catalog_share = len(required_products) / len(revenue_concentration)
        st.metric("Products to 80% Revenue", f"{len(required_products):,}")
        st.metric("Catalog Share for 80% Revenue", f"{catalog_share:.1%}")
        st.caption(
            "The first product that reaches or crosses 80% cumulative revenue "
            "is included in the required-product count."
        )
        st.dataframe(
            revenue_concentration,
            hide_index=True,
            use_container_width=True,
            column_config={
                "product_rank": st.column_config.NumberColumn(
                    "Product Rank", format="%d"
                ),
                "stock_code": st.column_config.TextColumn("Product Code"),
                "description": st.column_config.TextColumn("Description"),
                "gross_revenue": st.column_config.NumberColumn(
                    "Gross Revenue", format="%.2f"
                ),
                "revenue_share": st.column_config.NumberColumn(
                    "Revenue Share", format="percent"
                ),
                "cumulative_revenue_share": st.column_config.NumberColumn(
                    "Cumulative Revenue Share", format="percent"
                ),
                "cumulative_product_share": st.column_config.NumberColumn(
                    "Cumulative Catalog Share", format="percent"
                ),
                "is_within_threshold": st.column_config.CheckboxColumn(
                    "Needed for 80% Revenue"
                ),
            },
        )
        concentration_figure = px.line(
            revenue_concentration,
            x="product_rank",
            y="cumulative_revenue_share",
            markers=True,
            labels={
                "product_rank": "Product Rank (Revenue Descending)",
                "cumulative_revenue_share": "Cumulative Revenue Share",
            },
        )
        concentration_figure.add_hline(
            y=0.8,
            line_dash="dash",
            annotation_text="80% revenue target",
        )
        concentration_figure.update_layout(
            **plotly_layout_defaults("Cumulative Product Revenue Concentration")
        )
        st.plotly_chart(concentration_figure, use_container_width=True)

    st.subheader("Basket & Order Economics")
    if invoice_performance.empty:
        render_empty_state(
            title="No Order Economics Available",
            message="No invoice-level basket observations are available for this dataset.",
        )
    else:
        render_kpi_row(
            [
                KpiItem(
                    label="Median Order Value",
                    value=f"{order_summary.median_order_value:,.2f}",
                    help_text="Median gross revenue across distinct invoices.",
                ),
                KpiItem(
                    label="Average Units per Order",
                    value=f"{order_summary.average_units_per_order:,.2f}",
                ),
                KpiItem(
                    label="Average Products per Order",
                    value=f"{order_summary.average_products_per_order:,.2f}",
                ),
                KpiItem(label="Orders Analysed", value=f"{order_summary.order_count:,}"),
            ]
        )
        st.dataframe(
            invoice_performance,
            hide_index=True,
            use_container_width=True,
            column_config={
                "invoice_no": st.column_config.TextColumn("Invoice"),
                "invoice_date": st.column_config.DatetimeColumn("Invoice Date"),
                "gross_revenue": st.column_config.NumberColumn(
                    "Gross Revenue", format="%.2f"
                ),
                "units_sold": st.column_config.NumberColumn("Units Sold", format="%d"),
                "product_count": st.column_config.NumberColumn(
                    "Distinct Products", format="%d"
                ),
                "line_count": st.column_config.NumberColumn("Line Items", format="%d"),
            },
        )
        order_value_figure = px.histogram(
            invoice_performance,
            x="gross_revenue",
            nbins=min(30, len(invoice_performance)),
            labels={
                "gross_revenue": "Order Gross Revenue",
                "count": "Number of Orders",
            },
        )
        order_value_figure.update_layout(
            **plotly_layout_defaults("Order Value Distribution")
        )
        st.plotly_chart(order_value_figure, use_container_width=True)

    st.subheader("Sales by Day of Week")
    if weekday_sales.empty:
        render_empty_state(
            title="No Weekday Sales Available",
            message="No observed weekday sales are available for this dataset.",
        )
    else:
        st.dataframe(
            weekday_sales,
            hide_index=True,
            use_container_width=True,
            column_config={
                "weekday_number": st.column_config.NumberColumn(
                    "Weekday Number (Monday = 0)", format="%d"
                ),
                "weekday_name": st.column_config.TextColumn("Weekday"),
                "gross_revenue": st.column_config.NumberColumn(
                    "Gross Revenue", format="%.2f"
                ),
                "units_sold": st.column_config.NumberColumn("Units Sold", format="%d"),
                "invoice_count": st.column_config.NumberColumn(
                    "Distinct Invoices", format="%d"
                ),
                "average_order_value": st.column_config.NumberColumn(
                    "Average Order Value", format="%.2f"
                ),
            },
        )
        weekday_figure = px.bar(
            weekday_sales,
            x="weekday_name",
            y="gross_revenue",
            category_orders={
                "weekday_name": [
                    "Monday",
                    "Tuesday",
                    "Wednesday",
                    "Thursday",
                    "Friday",
                    "Saturday",
                    "Sunday",
                ]
            },
            labels={
                "weekday_name": "Weekday",
                "gross_revenue": "Gross Revenue",
            },
        )
        weekday_figure.update_layout(
            **plotly_layout_defaults("Gross Revenue by Weekday")
        )
        st.plotly_chart(weekday_figure, use_container_width=True)

    st.subheader("Repeat Purchase & Customer Loyalty")
    if purchase_frequency is None or repeat_summary is None:
        render_empty_state(
            title="Customer IDs Unavailable",
            message=(
                "Repeat-purchase metrics require customer identifiers. "
                "Sales, product, and order analytics remain available."
            ),
        )
    elif purchase_frequency.empty or repeat_summary.identified_customer_count == 0:
        render_empty_state(
            title="No Identified Customers for Repeat Analysis",
            message=(
                "No valid customer identifiers are available. "
                "Repeat-purchase rates are not inferred."
            ),
        )
    else:
        render_kpi_row(
            [
                KpiItem(
                    label="Identified Customers",
                    value=f"{repeat_summary.identified_customer_count:,}",
                ),
                KpiItem(
                    label="Repeat Customers",
                    value=f"{repeat_summary.repeat_customer_count:,}",
                ),
                KpiItem(
                    label="Repeat Customer Rate",
                    value=f"{repeat_summary.repeat_customer_rate:.1%}",
                ),
                KpiItem(
                    label="Avg Invoices per Customer",
                    value=f"{repeat_summary.average_invoices_per_customer:.2f}",
                ),
                KpiItem(
                    label="Repeat Revenue Share",
                    value=f"{repeat_summary.repeat_revenue_share:.1%}",
                ),
            ]
        )
        st.dataframe(
            purchase_frequency,
            hide_index=True,
            use_container_width=True,
            column_config={
                "invoice_frequency": st.column_config.NumberColumn(
                    "Distinct Invoices per Customer", format="%d"
                ),
                "customer_count": st.column_config.NumberColumn(
                    "Customer Count", format="%d"
                ),
                "customer_share": st.column_config.NumberColumn(
                    "Customer Share", format="percent"
                ),
            },
        )
        repeat_figure = px.bar(
            purchase_frequency,
            x="invoice_frequency",
            y="customer_count",
            labels={
                "invoice_frequency": "Distinct Invoices per Customer",
                "customer_count": "Number of Customers",
            },
        )
        repeat_figure.update_layout(
            **plotly_layout_defaults("Customer Purchase Frequency Distribution")
        )
        st.plotly_chart(repeat_figure, use_container_width=True)

    st.subheader("Customer Revenue Concentration")
    if customer_concentration is None or customer_concentration.empty:
        render_empty_state(
            title="Customer Revenue Concentration Unavailable",
            message=(
                "Customer revenue concentration requires identified customer IDs. "
                "Sales and product analytics remain available."
            ),
        )
    else:
        top_customer_group = customer_concentration.loc[
            customer_concentration["is_in_top_group"]
        ]
        top_customer_revenue_share = float(
            top_customer_group["revenue_share"].sum()
        )
        st.metric(
            "Top 10% Customer Revenue Share",
            f"{top_customer_revenue_share:.1%}",
        )
        st.metric(
            "Customers in Top 10% Group",
            f"{len(top_customer_group):,}",
        )
        st.dataframe(
            customer_concentration,
            hide_index=True,
            use_container_width=True,
            column_config={
                "customer_rank": st.column_config.NumberColumn(
                    "Customer Rank", format="%d"
                ),
                "customer_id": st.column_config.NumberColumn(
                    "Customer ID", format="%d"
                ),
                "monetary_value": st.column_config.NumberColumn(
                    "Gross Revenue", format="%.2f"
                ),
                "revenue_share": st.column_config.NumberColumn(
                    "Revenue Share", format="percent"
                ),
                "cumulative_revenue_share": st.column_config.NumberColumn(
                    "Cumulative Revenue Share", format="percent"
                ),
                "cumulative_customer_share": st.column_config.NumberColumn(
                    "Cumulative Customer Share", format="percent"
                ),
                "is_in_top_group": st.column_config.CheckboxColumn(
                    "In Top 10% Group"
                ),
            },
        )
        customer_concentration_figure = px.line(
            customer_concentration,
            x="customer_rank",
            y="cumulative_revenue_share",
            markers=True,
            labels={
                "customer_rank": "Customer Rank (Revenue Descending)",
                "cumulative_revenue_share": "Cumulative Revenue Share",
            },
        )
        customer_concentration_figure.update_layout(
            **plotly_layout_defaults("Cumulative Customer Revenue Concentration")
        )
        st.plotly_chart(
            customer_concentration_figure,
            use_container_width=True,
        )
