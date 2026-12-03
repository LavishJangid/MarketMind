# MarketMind

MarketMind is a modular, multi-industry business intelligence and data science
platform. It combines a read-only dataset registry, validated preparation and
analytics modules, and a Streamlit dashboard for Retail, Banking, and Hospitality.

## Features

- **Dataset foundation:** immutable metadata contracts, registry validation,
  safe storage-path resolution, Parquet ingestion/inspection, schema-drift
  detection, data profiling, and quality validation reports.
- **Retail & E-commerce:** sales, customer, cohort, repeat-purchase, product,
  geography, weekday, and concentration analytics.
- **Banking & Marketing:** campaign response, segment, contact-frequency,
  timing, model diagnostics, registered-dataset comparison, and derived CSV
  exports.
- **Hospitality:** validated Hotel Booking Demand preparation, booking and
  cancellation metrics, channel/segment performance, monthly demand, lead-time
  bands, guest composition, room-type analysis, and chronological baseline
  forecasting.
- **Dataset Catalog:** a cross-industry, read-only inventory with schema
  availability, Parquet row counts/storage sizes, validation states, and
  per-dataset diagnostics.

The Streamlit app uses only registered datasets. Missing or invalid data is
reported explicitly; dashboards do not substitute sample values or fabricate
metrics. ADR-based room-revenue values are descriptive proxies, not audited
revenue. Occupancy is not calculated without a room-inventory denominator.

## Development setup

Python 3.12 or newer is required.

```console
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev]"
pytest
ruff check .
```

On macOS or Linux, activate the environment with `source .venv/bin/activate`.

## Run the dashboard

```console
streamlit run app/main.py
```

Set `MARKETMIND_DATA_DIR` to the directory containing the versioned
`registry.json` and registered Parquet datasets. The application can also run
with an empty registry and will show explicit empty states.

## Project documentation

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for milestone scopes, decisions,
and verification history. Tests run on Python 3.12 through the GitHub Actions
Tests workflow.
