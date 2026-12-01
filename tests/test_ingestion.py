from __future__ import annotations

import errno
import json
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest
from pyarrow.lib import ArrowInvalid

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


def _create_symlink_or_skip(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except NotImplementedError:
        pytest.skip("This operating system does not support symlinks")
    except OSError as exc:
        unsupported_errnos = {
            errno.EACCES,
            errno.EPERM,
            getattr(errno, "ENOTSUP", errno.EPERM),
            getattr(errno, "EOPNOTSUPP", errno.EPERM),
        }
        unsupported_winerrors = {50, 1314}
        if (
            exc.errno in unsupported_errnos
            or getattr(exc, "winerror", None) in unsupported_winerrors
        ):
            pytest.skip(f"Environment prevents symlink creation: {exc}")
        raise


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

    assert returned.metadata.dataset_id == record.metadata.dataset_id
    assert dict(returned.metadata.schema or {}) == {
        "order_id": "int64",
        "amount": "float64",
    }
    destination = settings.data_dir / "industry" / "retail" / "orders.parquet"
    pd.testing.assert_frame_equal(pd.read_parquet(destination), dataframe)
    records = load_registry(settings)
    assert records[0] == unrelated
    assert records[1] == returned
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


def test_load_dataset_reads_selected_record_without_modifying_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    first_record = _record("dataset-first", "datasets/first.parquet", name="First")
    selected_record = _record("dataset-selected", "datasets/selected.parquet", name="Selected")
    first_dataframe = pd.DataFrame({"value": [1]})
    selected_dataframe = _dataframe()
    ingestion_api.ingest_dataset(settings, first_record, first_dataframe)
    ingestion_api.ingest_dataset(settings, selected_record, selected_dataframe)
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()
    destination = settings.data_dir / "datasets" / "selected.parquet"
    dataset_bytes = destination.read_bytes()

    resolved_records: list[DatasetRecord] = []
    original_resolver = ingestion_api.resolve_storage_path

    def track_resolution(current_settings: Settings, record: DatasetRecord) -> Path:
        resolved_records.append(record)
        return original_resolver(current_settings, record)

    monkeypatch.setattr(ingestion_api, "resolve_storage_path", track_resolution)

    loaded = ingestion_api.load_dataset(settings, "dataset-selected")

    pd.testing.assert_frame_equal(loaded, selected_dataframe)
    assert len(resolved_records) == 1
    assert resolved_records[0].metadata.dataset_id == selected_record.metadata.dataset_id
    assert dict(resolved_records[0].metadata.schema or {}) == {
        "order_id": "int64",
        "amount": "float64",
    }
    assert registry_path.read_bytes() == registry_bytes
    assert destination.read_bytes() == dataset_bytes


@pytest.mark.parametrize("dataset_id", [None, "", "   ", 42])
def test_load_dataset_rejects_invalid_dataset_ids_without_mutation(
    tmp_path: Path, dataset_id: object
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    with pytest.raises(DataContractError, match="dataset_id must be a non-empty string"):
        ingestion_api.load_dataset(settings, dataset_id)  # type: ignore[arg-type]

    assert not settings.data_dir.exists()


def test_load_dataset_rejects_unknown_id_without_changing_registry(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    register_dataset(settings, _record())
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()

    with pytest.raises(DataContractError, match="not registered"):
        ingestion_api.load_dataset(settings, "missing-dataset")

    assert registry_path.read_bytes() == registry_bytes


def test_load_dataset_propagates_missing_dataset_file_error(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    register_dataset(settings, record)
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()

    with pytest.raises(FileNotFoundError):
        ingestion_api.load_dataset(settings, record.metadata.dataset_id)

    assert registry_path.read_bytes() == registry_bytes


def test_load_dataset_propagates_invalid_parquet_error_without_mutation(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    register_dataset(settings, record)
    destination = settings.data_dir / record.storage_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(b"not a parquet file")
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()
    dataset_bytes = destination.read_bytes()

    with pytest.raises(ArrowInvalid):
        ingestion_api.load_dataset(settings, record.metadata.dataset_id)

    assert registry_path.read_bytes() == registry_bytes
    assert destination.read_bytes() == dataset_bytes


def test_load_dataset_propagates_registry_format_error_without_rewriting_bytes(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    settings.data_dir.mkdir(parents=True)
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = b"{malformed registry"
    registry_path.write_bytes(registry_bytes)

    with pytest.raises(RegistryFormatError):
        ingestion_api.load_dataset(settings, "dataset-001")

    assert registry_path.read_bytes() == registry_bytes


def test_load_dataset_rejects_registered_path_symlink_outside_data_root(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    outside_dir = tmp_path / "outside"
    data_dir.mkdir()
    outside_dir.mkdir()
    outside_dataset = outside_dir / "orders.parquet"
    outside_dataset.write_bytes(b"outside dataset bytes")
    _create_symlink_or_skip(data_dir / "linked", outside_dir)
    settings = Settings(data_dir=data_dir)
    record = _record(storage_path="linked/orders.parquet")
    registry_path = data_dir / "registry.json"
    registry_payload = {
        "schema_version": 1,
        "datasets": [
            {
                "metadata": {
                    "dataset_id": record.metadata.dataset_id,
                    "name": record.metadata.name,
                    "industry": record.metadata.industry,
                    "created_at": record.metadata.created_at.isoformat(),
                },
                "storage_path": str(record.storage_path),
            }
        ],
    }
    registry_path.write_text(json.dumps(registry_payload), encoding="utf-8")
    registry_bytes = registry_path.read_bytes()
    outside_bytes = outside_dataset.read_bytes()

    with pytest.raises(DataContractError, match="outside the configured data root"):
        ingestion_api.load_dataset(settings, record.metadata.dataset_id)

    assert registry_path.read_bytes() == registry_bytes
    assert outside_dataset.read_bytes() == outside_bytes
    assert list(outside_dir.iterdir()) == [outside_dataset]


def test_inspect_dataset_reads_metadata_without_loading_or_mutating_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = _dataframe()
    destination = settings.data_dir / record.storage_path
    destination.parent.mkdir(parents=True)
    dataframe.to_parquet(destination, engine="pyarrow")
    register_dataset(settings, record)
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()
    dataset_bytes = destination.read_bytes()
    before = sorted(path.relative_to(settings.data_dir) for path in settings.data_dir.rglob("*"))

    def fail_read_parquet(*args: object, **kwargs: object) -> pd.DataFrame:
        raise AssertionError("inspect_dataset must not load a DataFrame")

    monkeypatch.setattr(pd, "read_parquet", fail_read_parquet)
    result = ingestion_api.inspect_dataset(settings, record.metadata.dataset_id)

    assert result.dataset_id == "dataset-001"
    assert result.row_count == 2
    assert result.column_count == 2
    assert [(column.name, column.data_type) for column in result.columns] == [
        ("order_id", "int64"),
        ("amount", "double"),
    ]
    assert result.file_size_bytes == len(dataset_bytes)
    assert registry_path.read_bytes() == registry_bytes
    assert destination.read_bytes() == dataset_bytes
    after = sorted(path.relative_to(settings.data_dir) for path in settings.data_dir.rglob("*"))
    assert after == before
    with pytest.raises(AttributeError):
        result.row_count = 99  # type: ignore[misc]


def test_inspect_dataset_supports_zero_row_parquet(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series(dtype="int64"),
            "amount": pd.Series(dtype="float64"),
        }
    )
    destination = settings.data_dir / record.storage_path
    destination.parent.mkdir(parents=True)
    dataframe.to_parquet(destination, engine="pyarrow")
    register_dataset(settings, record)

    result = ingestion_api.inspect_dataset(settings, record.metadata.dataset_id)

    assert result.row_count == 0
    assert result.column_count == 2
    assert [column.name for column in result.columns] == ["order_id", "amount"]


@pytest.mark.parametrize("dataset_id", [None, "", " \t", 123, object()])
def test_inspect_dataset_rejects_invalid_ids(tmp_path: Path, dataset_id: object) -> None:
    with pytest.raises(DataContractError, match="non-empty string"):
        ingestion_api.inspect_dataset(Settings(data_dir=tmp_path / "data"), dataset_id)  # type: ignore[arg-type]


def test_inspect_dataset_rejects_unknown_id(tmp_path: Path) -> None:
    with pytest.raises(DataContractError, match="is not registered"):
        ingestion_api.inspect_dataset(Settings(data_dir=tmp_path / "data"), "missing")


def test_inspect_dataset_propagates_missing_file_and_bad_parquet(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    register_dataset(settings, record)
    with pytest.raises(FileNotFoundError):
        ingestion_api.inspect_dataset(settings, record.metadata.dataset_id)

    destination = settings.data_dir / record.storage_path
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"not a parquet file")
    with pytest.raises(ArrowInvalid):
        ingestion_api.inspect_dataset(settings, record.metadata.dataset_id)


def test_inspect_dataset_propagates_malformed_registry(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    settings.data_dir.mkdir(parents=True)
    registry_path = settings.data_dir / "registry.json"
    registry_path.write_bytes(b"{malformed")
    with pytest.raises(RegistryFormatError):
        ingestion_api.inspect_dataset(settings, "dataset-001")
    assert registry_path.read_bytes() == b"{malformed"


def test_inspect_dataset_rejects_symlink_outside_data_root(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    outside_dir = tmp_path / "outside"
    data_dir.mkdir()
    outside_dir.mkdir()
    outside_file = outside_dir / "orders.parquet"
    outside_file.write_bytes(b"unchanged")
    _create_symlink_or_skip(data_dir / "linked", outside_dir)
    settings = Settings(data_dir=data_dir)
    record = _record(storage_path="linked/orders.parquet")
    registry_payload = {
        "schema_version": 1,
        "datasets": [{
            "metadata": {
                "dataset_id": record.metadata.dataset_id,
                "name": record.metadata.name,
                "industry": record.metadata.industry,
                "created_at": record.metadata.created_at.isoformat(),
            },
            "storage_path": str(record.storage_path),
        }],
    }
    (data_dir / "registry.json").write_text(json.dumps(registry_payload), encoding="utf-8")

    with pytest.raises(DataContractError, match="outside the configured data root"):
        ingestion_api.inspect_dataset(settings, record.metadata.dataset_id)
    assert outside_file.read_bytes() == b"unchanged"



def test_preview_dataset_returns_only_requested_rows_without_pandas_full_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = pd.DataFrame({"order_id": range(25), "amount": [float(x) for x in range(25)]})
    destination = settings.data_dir / record.storage_path
    destination.parent.mkdir(parents=True)
    dataframe.to_parquet(destination, engine="pyarrow")
    register_dataset(settings, record)
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()
    dataset_bytes = destination.read_bytes()

    def fail_read_parquet(*args: object, **kwargs: object) -> pd.DataFrame:
        raise AssertionError("preview_dataset must use bounded PyArrow batches")

    monkeypatch.setattr(pd, "read_parquet", fail_read_parquet)
    preview = ingestion_api.preview_dataset(settings, record.metadata.dataset_id, limit=7)

    pd.testing.assert_frame_equal(preview, dataframe.head(7))
    assert registry_path.read_bytes() == registry_bytes
    assert destination.read_bytes() == dataset_bytes


def test_preview_dataset_preserves_schema_for_empty_parquet(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    empty = pd.DataFrame(
        {"order_id": pd.Series(dtype="int64"), "amount": pd.Series(dtype="float64")}
    )
    ingestion_api.ingest_dataset(settings, record, empty)

    preview = ingestion_api.preview_dataset(settings, record.metadata.dataset_id)

    pd.testing.assert_frame_equal(preview, empty)


@pytest.mark.parametrize("limit", [None, True, False, 0, -1, 1001, 1.5, "10"])
def test_preview_dataset_rejects_invalid_limits_without_mutation(
    tmp_path: Path, limit: object
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    with pytest.raises(DataContractError, match="limit must be an integer between 1 and 1000"):
        ingestion_api.preview_dataset(settings, "dataset-001", limit=limit)  # type: ignore[arg-type]

    assert not settings.data_dir.exists()


@pytest.mark.parametrize("dataset_id", [None, "", "   ", 42])
def test_preview_dataset_rejects_invalid_dataset_ids(
    tmp_path: Path, dataset_id: object
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    with pytest.raises(DataContractError, match="dataset_id must be a non-empty string"):
        ingestion_api.preview_dataset(settings, dataset_id)  # type: ignore[arg-type]

    assert not settings.data_dir.exists()


def test_preview_dataset_rejects_unknown_id_and_propagates_missing_file(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    register_dataset(settings, record)

    with pytest.raises(DataContractError, match="not registered"):
        ingestion_api.preview_dataset(settings, "unknown")

    with pytest.raises(FileNotFoundError):
        ingestion_api.preview_dataset(settings, record.metadata.dataset_id)


def test_preview_dataset_propagates_invalid_parquet_without_mutation(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    register_dataset(settings, record)
    destination = settings.data_dir / record.storage_path
    destination.parent.mkdir(parents=True)
    destination.write_bytes(b"not parquet")
    original = destination.read_bytes()
    registry_path = settings.data_dir / "registry.json"
    registry_bytes = registry_path.read_bytes()

    with pytest.raises(ArrowInvalid):
        ingestion_api.preview_dataset(settings, record.metadata.dataset_id)

    assert destination.read_bytes() == original
    assert registry_path.read_bytes() == registry_bytes


def test_ingest_dataset_validates_schema_before_writing_and_registering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = _dataframe()
    original = dataframe.copy(deep=True)

    def write_must_not_run(*_args: object, **_kwargs: object) -> Path:
        pytest.fail("Parquet writing must not run when schema validation fails")

    def register_must_not_run(*_args: object, **_kwargs: object) -> DatasetRecord:
        pytest.fail("registration must not run when schema validation fails")

    monkeypatch.setattr(ingestion_api, "write_dataset_parquet", write_must_not_run)
    monkeypatch.setattr(ingestion_api, "register_dataset", register_must_not_run)

    with pytest.raises(DataContractError, match="missing columns: customer_id"):
        ingestion_api.ingest_dataset(
            settings,
            record,
            dataframe,
            expected_schema={
                "order_id": "int64",
                "amount": "float64",
                "customer_id": "object",
            },
        )

    pd.testing.assert_frame_equal(dataframe, original)
    assert not settings.data_dir.exists()


@pytest.mark.parametrize(
    ("dataframe", "expected_schema", "nullable_columns", "message"),
    [
        (
            pd.DataFrame({"order_id": [1], "amount": [2.5]}),
            {"order_id": "int64", "amount": "int64"},
            (),
            "dtype mismatches: amount expected int64, got float64",
        ),
        (
            pd.DataFrame(
                {"order_id": pd.Series([1, None], dtype="Int64"), "amount": [2.5, 3.5]}
            ),
            {"order_id": "Int64", "amount": "float64"},
            (),
            "null violations: order_id",
        ),
    ],
    ids=["dtype-mismatch", "required-null"],
)
def test_ingest_dataset_rejects_invalid_schema_without_filesystem_changes(
    tmp_path: Path,
    dataframe: pd.DataFrame,
    expected_schema: dict[str, str],
    nullable_columns: tuple[str, ...],
    message: str,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    with pytest.raises(DataContractError, match=message):
        ingestion_api.ingest_dataset(
            settings,
            _record(),
            dataframe,
            expected_schema=expected_schema,
            nullable_columns=nullable_columns,
        )

    assert not settings.data_dir.exists()


def test_ingest_dataset_accepts_declared_nullable_columns(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = pd.DataFrame(
        {
            "order_id": pd.Series([1, 2], dtype="int64"),
            "customer_note": pd.Series(["gift", None], dtype="object"),
        }
    )

    returned = ingestion_api.ingest_dataset(
        settings,
        record,
        dataframe,
        expected_schema={"order_id": "int64", "customer_note": "object"},
        nullable_columns=("customer_note",),
    )

    assert dict(returned.metadata.schema or {}) == {
        "order_id": "int64",
        "customer_note": "object",
    }
    stored = pd.read_parquet(settings.data_dir / record.storage_path, engine="pyarrow")
    assert stored["order_id"].tolist() == [1, 2]
    assert stored["customer_note"].iloc[0] == "gift"
    assert pd.isna(stored["customer_note"].iloc[1])
    assert load_registry(settings) == (returned,)


def test_ingest_dataset_infers_schema_when_expected_schema_is_omitted(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = _dataframe()

    returned = ingestion_api.ingest_dataset(settings, record, dataframe)

    assert dict(returned.metadata.schema or {}) == {
        "order_id": "int64",
        "amount": "float64",
    }
    pd.testing.assert_frame_equal(
        pd.read_parquet(settings.data_dir / record.storage_path, engine="pyarrow"),
        dataframe,
    )


def test_ingest_dataset_rejects_nullable_columns_without_schema_before_mutation(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")

    with pytest.raises(DataContractError, match="cannot be supplied without expected_schema"):
        ingestion_api.ingest_dataset(
            settings,
            _record(),
            _dataframe(),
            nullable_columns=("amount",),
        )

    assert not settings.data_dir.exists()
