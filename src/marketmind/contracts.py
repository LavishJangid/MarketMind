"""Shared, dependency-free data contracts."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType

from marketmind.errors import DataContractError


@dataclass(frozen=True, slots=True)
class DatasetMetadata:
    """Identity and provenance metadata for a dataset handled by the platform."""

    dataset_id: str
    name: str
    industry: str
    created_at: datetime
    source: str | None = None
    schema: Mapping[str, str] | None = None

    def __post_init__(self) -> None:
        for field_name in ("dataset_id", "name", "industry"):
            value = getattr(self, field_name)
            if not isinstance(value, str):
                raise DataContractError(f"{field_name} must be a string")
            if not value.strip():
                raise DataContractError(f"{field_name} cannot be empty")
        if not isinstance(self.created_at, datetime):
            raise DataContractError("created_at must be a datetime")
        if self.created_at.tzinfo is None or self.created_at.utcoffset() is None:
            raise DataContractError("created_at must include a timezone")
        if self.source is not None:
            if not isinstance(self.source, str):
                raise DataContractError("source must be a string or None")
            if not self.source.strip():
                raise DataContractError("source must be omitted or contain a non-empty value")
        if self.schema is not None:
            if not isinstance(self.schema, Mapping):
                raise DataContractError(
                    "schema must be a mapping of column names to dtypes or None"
                )
            normalized_schema: dict[str, str] = {}
            for column, dtype in self.schema.items():
                if not isinstance(column, str) or not column.strip():
                    raise DataContractError("schema column names must be non-empty strings")
                if not isinstance(dtype, str) or not dtype.strip():
                    raise DataContractError(
                        f"schema dtype for column {column!r} must be a non-empty string"
                    )
                normalized_schema[column] = dtype
            object.__setattr__(self, "schema", MappingProxyType(normalized_schema))
