from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest

import marketmind.ingestion as ingestion_api
from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.errors import DataContractError
from marketmind.registry import (
    DatasetRecord,
    RegistryFormatError,
    load_registry,
    register_dataset,
)


def _record(
    dataset_id: str = "dataset-001",
    storage_path: str = "datasets/orders/orders.parquet",
    *,
    name: str = "Orders",
) -> DatasetRecord:
    metadata = DatasetMetadata(
        dataset_id=dataset_id,
        name=name,
        industry="retail",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    return DatasetRecord(metadata, PurePosixPath(storage_path))


def _dataframe() -> pd.DataFrame:
    return pd.DataFrame({"order_id": [1, 2], "amount": [10.5, 14.0]})


def test_ingest_dataset_writes_parquet_and_registers_without_losing_records(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    unrelated = _record(
        "dataset-unrelated", "datasets/other/orders.parquet", name="Other Orders"
    )
    register_dataset(settings, unrelated)
    record = _record(storage_path="industry/retail/orders.parquet")
    dataframe = _dataframe()

    returned = ingestion_api.ingest_dataset(settings, record, dataframe)

    assert returned == record
    destination = settings.data_dir / "industry" / "retail" / "orders.parquet"
    pd.testing.assert_frame_equal(pd.read_parquet(destination), dataframe)
    records = load_registry(settings)
    assert records == (unrelated, record)
    assert records[1].metadata.dataset_id == "dataset-001"
    assert records[1].storage_path == PurePosixPath("industry/retail/orders.parquet")


@pytest.mark.parametrize(
    ("record", "dataframe"),
    [
        (object(), _dataframe()),
        (_record(), [{"order_id": 1}]),
    ],
)
def test_ingest_dataset_rejects_invalid_inputs_before_filesystem_mutation(
    tmp_path: Path,
    record: object,
    dataframe: object,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    with pytest.raises(DataContractError):
        ingestion_api.ingest_dataset(settings, record, dataframe)  # type: ignore[arg-type]

    assert not settings.data_dir.exists()


def test_ingest_dataset_writer_failure_prevents_registration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    def fail_write(*_args: object, **_kwargs: object) -> Path:
        raise OSError("parquet write failed")

    def registration_must_not_run(*_args: object, **_kwargs: object) -> DatasetRecord:
        pytest.fail("registry registration must not run after Parquet write failure")

    monkeypatch.setattr(ingestion_api, "write_dataset_parquet", fail_write)
    monkeypatch.setattr(ingestion_api, "register_dataset", registration_must_not_run)

    with pytest.raises(OSError, match="parquet write failed"):
        ingestion_api.ingest_dataset(settings, _record(), _dataframe())

    assert not settings.data_dir.exists()


def test_ingest_duplicate_id_rolls_back_only_new_file_and_preserves_registry(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    original_data_record = _record(storage_path="datasets/existing.parquet")
    original_dataset = settings.data_dir / "datasets" / "existing.parquet"
    original_dataset.parent.mkdir(parents=True)
    original_dataset.write_bytes(b"pre-existing dataset bytes")
    register_dataset(settings, original_data_record)
    registry_path = settings.data_dir / "registry.json"
    original_registry = registry_path.read_bytes()
    duplicate = _record(storage_path="datasets/new-copy.parquet", name="Another export")
    new_dataset = settings.data_dir / "datasets" / "new-copy.parquet"

    with pytest.raises(DataContractError, match="already registered"):
        ingestion_api.ingest_dataset(settings, duplicate, _dataframe())

    assert not new_dataset.exists()
    assert original_dataset.read_bytes() == b"pre-existing dataset bytes"
    assert registry_path.read_bytes() == original_registry
    assert load_registry(settings) == (original_data_record,)


def test_ingest_does_not_overwrite_or_delete_pre_existing_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    target = settings.data_dir / "datasets" / "orders" / "orders.parquet"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"pre-existing target")

    def registration_must_not_run(*_args: object, **_kwargs: object) -> DatasetRecord:
        pytest.fail("registry registration must not run when the dataset path exists")

    monkeypatch.setattr(ingestion_api, "register_dataset", registration_must_not_run)

    with pytest.raises(FileExistsError):
        ingestion_api.ingest_dataset(settings, record, _dataframe())

    assert target.read_bytes() == b"pre-existing target"
    assert not (settings.data_dir / "registry.json").exists()


@pytest.mark.parametrize(
    ("registry_bytes", "expected_ids"),
    [
        (b"{malformed json", None),
        (
            json.dumps(
                [
                    {
                        "dataset_id": "legacy-id",
                        "name": "Legacy Orders",
                        "industry": "retail",
                        "created_at": "2026-01-01T00:00:00+00:00",
                        "storage_path": "legacy/orders.parquet",
                    }
                ]
            ).encode(),
            ("legacy-id",),
        ),
    ],
    ids=["corrupt", "legacy"],
)
def test_ingest_registry_format_failure_rolls_back_and_preserves_registry(
    tmp_path: Path,
    registry_bytes: bytes,
    expected_ids: tuple[str, ...] | None,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    settings.data_dir.mkdir(parents=True)
    registry_path = settings.data_dir / "registry.json"
    registry_path.write_bytes(registry_bytes)
    record = _record()
    dataset_path = settings.data_dir / record.storage_path

    with pytest.raises(RegistryFormatError):
        ingestion_api.ingest_dataset(settings, record, _dataframe())

    assert registry_path.read_bytes() == registry_bytes
    assert not dataset_path.exists()
    if expected_ids is None:
        with pytest.raises(RegistryFormatError):
            load_registry(settings)
    else:
        loaded_ids = tuple(record.metadata.dataset_id for record in load_registry(settings))
        assert loaded_ids == expected_ids


def test_ingest_rollback_cleanup_failure_preserves_registration_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    registration_error = DataContractError("registry registration failed")
    destination = settings.data_dir / record.storage_path

    def fail_registration(*_args: object, **_kwargs: object) -> DatasetRecord:
        raise registration_error

    def fail_cleanup(path: Path, *_args: object, **_kwargs: object) -> None:
        if path == destination:
            raise PermissionError("rollback cleanup failed")
        original_unlink(path)

    original_unlink = Path.unlink
    monkeypatch.setattr(ingestion_api, "register_dataset", fail_registration)
    monkeypatch.setattr(Path, "unlink", fail_cleanup)

    with pytest.raises(DataContractError, match="registry registration failed") as exc_info:
        ingestion_api.ingest_dataset(settings, record, _dataframe())

    assert exc_info.value is registration_error
    assert any("rollback cleanup failed" in note for note in exc_info.value.__notes__)
    assert destination.exists()
    assert load_registry(settings) == ()

    monkeypatch.undo()
    destination.unlink()
