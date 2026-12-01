"""Immutable dataset validation reports combining schema and quality diagnostics."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from pandas import DataFrame

from marketmind.config import Settings
from marketmind.errors import DataContractError
from marketmind.ingestion import load_dataset
from marketmind.quality import DatasetQualityProfile, profile_dataframe
from marketmind.quality_rules import (
    ColumnQualityRule,
    QualityValidationResult,
    validate_dataframe_quality,
)
from marketmind.schema_drift import SchemaDriftResult, detect_schema_drift


@dataclass(frozen=True, slots=True)
class DatasetValidationReport:
    """Immutable schema and data-quality diagnostics for one registered dataset."""

    dataset_id: str
    schema_drift: SchemaDriftResult
    quality_profile: DatasetQualityProfile
    quality_validation: QualityValidationResult

    @property
    def is_valid(self) -> bool:
        """Whether the stored schema is unchanged and all configured rules pass."""
        return not self.schema_drift.is_drifted and self.quality_validation.is_valid


def build_dataset_validation_report(
    settings: Settings,
    dataset_id: str,
    rules: Mapping[str, ColumnQualityRule] | None = None,
) -> DatasetValidationReport:
    """Build a read-only report from a registered dataset and optional quality rules.

    Schema drift is checked against the Parquet footer. Dataset rows are then
    loaded to calculate quality profiles and evaluate configured rules. The
    report and all nested diagnostics are immutable; no files are modified.
    When rules are omitted, the quality validation section reports no rule
    violations, while profiling is still performed.
    """
    if not isinstance(settings, Settings):
        raise DataContractError("settings must be a Settings instance")
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise DataContractError("dataset_id must be a non-empty string")
    if rules is None:
        normalized_rules: Mapping[str, ColumnQualityRule] = MappingProxyType({})
    elif isinstance(rules, Mapping):
        normalized_rules = rules
    else:
        raise DataContractError("rules must be a mapping of column names to quality rules")

    schema_drift = detect_schema_drift(settings, dataset_id)
    dataframe: DataFrame = load_dataset(settings, dataset_id)
    quality_profile = profile_dataframe(dataframe)
    quality_validation = validate_dataframe_quality(dataframe, normalized_rules)

    return DatasetValidationReport(
        dataset_id=dataset_id,
        schema_drift=schema_drift,
        quality_profile=quality_profile,
        quality_validation=quality_validation,
    )
