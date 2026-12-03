"""Read-only comparison of registered Bank Marketing datasets."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from marketmind.banking_metrics import summarize_bank_campaign
from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.ingestion import load_dataset
from marketmind.registry import load_registry


@dataclass(frozen=True, slots=True)
class BankDatasetComparison:
    """Immutable summary row for one registered banking dataset."""

    dataset_id: str
    dataset_name: str
    contact_count: int | None
    subscriptions: int | None
    conversion_rate: float | None
    observation_start: str | None
    observation_end: str | None
    unavailable_reason: str | None


def compare_registered_bank_datasets(
    settings: Settings,
) -> tuple[BankDatasetComparison, ...]:
    """Compare registered banking datasets independently and without mutation.

    Invalid datasets remain in the result with an explanatory reason, so one
    unreadable or incompatible dataset never prevents other datasets from being
    compared. Optional observation bounds are derived only from a valid date
    column; month/day-only fields are not promoted into invented dates.
    """
    if not isinstance(settings, Settings):
        raise DataContractError("settings must be a Settings instance")

    records = tuple(
        record
        for record in load_registry(settings)
        if record.metadata.industry.strip().casefold()
        in {"banking", "banking & marketing"}
    )
    results: list[BankDatasetComparison] = []
    for record in records:
        dataset_id = record.metadata.dataset_id
        try:
            dataframe = load_dataset(settings, dataset_id)
            summary = summarize_bank_campaign(dataframe)
            observation_start: str | None = None
            observation_end: str | None = None
            if "date" in dataframe.columns:
                dates = pd.to_datetime(
                    dataframe["date"], errors="coerce", utc=True
                ).dropna()
                if not dates.empty:
                    observation_start = dates.min().date().isoformat()
                    observation_end = dates.max().date().isoformat()
            results.append(
                BankDatasetComparison(
                    dataset_id=dataset_id,
                    dataset_name=record.metadata.name,
                    contact_count=summary.contact_count,
                    subscriptions=summary.subscriptions,
                    conversion_rate=summary.conversion_rate,
                    observation_start=observation_start,
                    observation_end=observation_end,
                    unavailable_reason=None,
                )
            )
        except Exception as exc:
            results.append(
                BankDatasetComparison(
                    dataset_id=dataset_id,
                    dataset_name=record.metadata.name,
                    contact_count=None,
                    subscriptions=None,
                    conversion_rate=None,
                    observation_start=None,
                    observation_end=None,
                    unavailable_reason=str(exc),
                )
            )
    return tuple(
        sorted(results, key=lambda item: (item.dataset_name.casefold(), item.dataset_id))
    )
