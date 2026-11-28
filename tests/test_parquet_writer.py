from __future__ import annotations

import errno
import os
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

import pandas as pd
import pytest

import marketmind.registry as registry_api
from marketmind.config import Settings
from marketmind.contracts import DatasetMetadata
from marketmind.errors import DataContractError
from marketmind.registry import DatasetRecord


def _record(path: str = "datasets/orders/orders.parquet") -> DatasetRecord:
    metadata = DatasetMetadata(
        dataset_id="dataset-001",
        name="Orders",
        industry="retail",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    return DatasetRecord(metadata, PurePosixPath(path))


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


def test_write_dataset_parquet_round_trips_and_does_not_mutate_registry(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = pd.DataFrame(
        {"order_id": [10, 11], "amount": [12.5, 8.0], "region": ["west", "east"]}
    )

    destination = registry_api.write_dataset_parquet(settings, record, dataframe)

    assert destination == (settings.data_dir / "datasets/orders/orders.parquet").resolve()
    pd.testing.assert_frame_equal(pd.read_parquet(destination), dataframe)
    assert not (settings.data_dir / "registry.json").exists()


def test_write_dataset_parquet_allows_empty_dataframe_with_schema(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    dataframe = pd.DataFrame(
        {"order_id": pd.Series(dtype="int64"), "name": pd.Series(dtype="string")}
    )

    destination = registry_api.write_dataset_parquet(settings, record, dataframe)

    pd.testing.assert_frame_equal(pd.read_parquet(destination), dataframe)


def test_write_dataset_parquet_refuses_overwrite_by_default(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    destination = registry_api.write_dataset_parquet(
        settings, record, pd.DataFrame({"value": [1]})
    )
    original = destination.read_bytes()

    with pytest.raises(FileExistsError, match="already exists"):
        registry_api.write_dataset_parquet(settings, record, pd.DataFrame({"value": [2]}))

    assert destination.read_bytes() == original


def test_write_dataset_parquet_no_clobber_when_destination_appears_at_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    destination = settings.data_dir / "datasets" / "orders" / "orders.parquet"
    concurrent_contents = b"concurrent writer data"
    original_link = os.link
    link_calls: list[tuple[str, str]] = []

    def race_to_create_destination(source: str, target: str | Path, **kwargs: object) -> None:
        target_path = Path(target)
        assert not target_path.exists()
        target_path.write_bytes(concurrent_contents)
        link_calls.append((source, str(target_path)))
        original_link(source, target, **kwargs)

    monkeypatch.setattr(os, "link", race_to_create_destination)
    monkeypatch.setattr(
        os,
        "replace",
        lambda *_args: (_ for _ in ()).throw(AssertionError("no-overwrite must not replace")),
    )

    with pytest.raises(FileExistsError):
        registry_api.write_dataset_parquet(
            settings, record, pd.DataFrame({"value": [1]})
        )

    assert len(link_calls) == 1
    assert destination.read_bytes() == concurrent_contents
    assert list(destination.parent.glob(".orders.parquet.*.tmp")) == []


def test_write_dataset_parquet_explicit_overwrite_replaces_file(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    registry_api.write_dataset_parquet(settings, record, pd.DataFrame({"value": [1]}))

    destination = registry_api.write_dataset_parquet(
        settings, record, pd.DataFrame({"value": [2, 3]}), overwrite=True
    )

    pd.testing.assert_frame_equal(pd.read_parquet(destination), pd.DataFrame({"value": [2, 3]}))


def test_write_dataset_parquet_rejects_invalid_record_and_dataframe(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    with pytest.raises(DataContractError, match="DatasetRecord"):
        registry_api.write_dataset_parquet(settings, object(), pd.DataFrame())  # type: ignore[arg-type]
    with pytest.raises(DataContractError, match="pandas DataFrame"):
        registry_api.write_dataset_parquet(settings, _record(), [{"value": 1}])  # type: ignore[arg-type]
    assert not settings.data_dir.exists()


def test_write_dataset_parquet_rejects_traversal(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    invalid_record = object.__new__(DatasetRecord)
    object.__setattr__(invalid_record, "metadata", _record().metadata)
    object.__setattr__(invalid_record, "storage_path", PurePosixPath("../outside.parquet"))

    with pytest.raises(DataContractError, match="traversal"):
        registry_api.write_dataset_parquet(
            settings, invalid_record, pd.DataFrame({"value": [1]})
        )
    assert not settings.data_dir.exists()


def test_write_dataset_parquet_rejects_symlink_destination_outside_root(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "data"
    outside_dir = tmp_path / "outside"
    data_dir.mkdir()
    outside_dir.mkdir()
    _create_symlink_or_skip(data_dir / "linked", outside_dir)
    settings = Settings(data_dir=data_dir)

    with pytest.raises(DataContractError, match="outside the configured data root"):
        registry_api.write_dataset_parquet(
            settings, _record("linked/orders.parquet"), pd.DataFrame({"value": [1]})
        )

    assert list(outside_dir.iterdir()) == []
    assert not (data_dir / "registry.json").exists()


@pytest.mark.parametrize("failure", ["serialization", "replace"])
def test_write_dataset_parquet_failure_preserves_existing_file_and_cleans_temp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    settings = Settings(data_dir=tmp_path / "data")
    record = _record()
    destination = registry_api.write_dataset_parquet(
        settings, record, pd.DataFrame({"value": [1]})
    )
    original = destination.read_bytes()

    if failure == "serialization":
        def fail_serialization(
            dataframe: pd.DataFrame, path: str | Path, **_kwargs: object
        ) -> None:
            Path(path).write_bytes(b"partial parquet data")
            raise OSError("serialization failed")

        monkeypatch.setattr(pd.DataFrame, "to_parquet", fail_serialization)
    else:
        monkeypatch.setattr(
            os,
            "replace",
            lambda *_args: (_ for _ in ()).throw(OSError("replace failed")),
        )

    with pytest.raises(OSError, match=f"{failure} failed"):
        registry_api.write_dataset_parquet(
            settings, record, pd.DataFrame({"value": [2]}), overwrite=True
        )

    assert destination.read_bytes() == original
    assert list(destination.parent.glob(".orders.parquet.*.tmp")) == []


def test_write_dataset_parquet_preserves_existing_registry_bytes(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    registry = data_dir / "registry.json"
    registry.write_bytes(b'{"schema_version":1,"datasets":[]}\n')
    original = registry.read_bytes()

    registry_api.write_dataset_parquet(
        Settings(data_dir=data_dir), _record(), pd.DataFrame({"value": [1]})
    )

    assert registry.read_bytes() == original
