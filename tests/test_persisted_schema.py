from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest

from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.errors import DataContractError
from marketmind.ingestion import ingest_dataset
from marketmind.registry import (
    REGISTRY_FILENAME,
    DatasetRecord,
    load_registry,
    register_dataset,
)


def _metadata(
    dataset_id: str = "dataset-schema",
    *,
    schema: dict[str, str] | None = None,
) -> DatasetMetadata:
    return DatasetMetadata(
        dataset_id=dataset_id,
        name="Orders",
        industry="retail",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        schema=schema,
    )


def _record(*, schema: dict[str, str] | None = None) -> DatasetRecord:
    return DatasetRecord(
        _metadata(schema=schema),
        PurePosixPath("datasets/orders.parquet"),
    )


def test_dataset_metadata_schema_is_optional_and_immutable() -> None:
    metadata = _metadata(schema={"order_id": "int64", "amount": "float64"})

    assert dict(metadata.schema or {}) == {
        "order_id": "int64",
        "amount": "float64",
    }
    with pytest.raises(TypeError):
        metadata.schema["order_id"] = "object"  # type: ignore[index]


@pytest.mark.parametrize(
    "schema",
    [
        [],
        {"": "int64"},
        {"order_id": ""},
        {"order_id": 123},
        {1: "int64"},
    ],
)
def test_dataset_metadata_rejects_invalid_schema(schema: object) -> None:
    with pytest.raises(DataContractError):
        _metadata(schema=schema)  # type: ignore[arg-type]


def test_registry_round_trips_optional_schema_metadata(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record(schema={"order_id": "int64", "amount": "float64"})

    register_dataset(settings, record)
    loaded = load_registry(settings)

    assert len(loaded) == 1
    assert dict(loaded[0].metadata.schema or {}) == dict(record.metadata.schema or {})
    payload = json.loads((settings.data_dir / REGISTRY_FILENAME).read_text())
    assert payload["datasets"][0]["metadata"]["schema"] == {
        "order_id": "int64",
        "amount": "float64",
    }


def test_registry_keeps_schema_absent_for_older_metadata(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    register_dataset(settings, _record())

    loaded = load_registry(settings)

    assert loaded[0].metadata.schema is None
    payload = json.loads((settings.data_dir / REGISTRY_FILENAME).read_text())
    assert "schema" not in payload["datasets"][0]["metadata"]


def test_ingestion_infers_and_persists_exact_dataframe_schema(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2], dtype="int64"),
            "amount": pd.Series([10.5, 14.0], dtype="float64"),
            "note": pd.Series(["first", None], dtype="object"),
        }
    )

    returned = ingest_dataset(settings, record, dataframe)

    expected = {"order_id": "int64", "amount": "float64", "note": "object"}
    assert dict(returned.metadata.schema or {}) == expected
    persisted = load_registry(settings)[0]
    assert dict(persisted.metadata.schema or {}) == expected
    assert persisted.storage_path == record.storage_path


def test_attached_schema_is_validated_before_any_write(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record(schema={"order_id": "int64", "amount": "float64"})
    dataframe = pd.DataFrame(
        {"order_id": pd.Series([1], dtype="int64"), "amount": ["wrong dtype"]}
    )

    with pytest.raises(DataContractError, match="dtype mismatches"):
        ingest_dataset(settings, record, dataframe)

    assert not settings.data_dir.exists()


def test_expected_schema_overrides_metadata_schema_for_validation(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record(schema={"order_id": "object"})
    dataframe = pd.DataFrame({"order_id": pd.Series([1], dtype="int64")})

    returned = ingest_dataset(
        settings,
        record,
        dataframe,
        expected_schema={"order_id": "int64"},
    )

    assert dict(returned.metadata.schema or {}) == {"order_id": "int64"}


def test_registry_rejects_malformed_persisted_schema(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    register_dataset(settings, _record())
    registry_path = settings.data_dir / REGISTRY_FILENAME
    payload = json.loads(registry_path.read_text())
    payload["datasets"][0]["metadata"]["schema"] = {"order_id": ""}
    registry_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(DataContractError, match="schema dtype"):
        load_registry(settings)


def test_metadata_only_update_preserves_existing_schema_when_omitted(
    tmp_path: Path,
) -> None:
    from marketmind.registry import update_dataset_metadata

    settings = Settings(data_dir=tmp_path / "data")
    record = _record(schema={"order_id": "int64"})
    register_dataset(settings, record)
    replacement = DatasetMetadata(
        dataset_id=record.metadata.dataset_id,
        name="Updated Orders",
        industry="retail",
        created_at=datetime(2026, 2, 1, tzinfo=UTC),
    )

    updated = update_dataset_metadata(settings, record.metadata.dataset_id, replacement)

    assert updated.metadata.name == "Updated Orders"
    assert dict(updated.metadata.schema or {}) == {"order_id": "int64"}
    assert load_registry(settings)[0] == updated
