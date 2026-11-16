import hashlib
import json
import os
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer


class CheckpointImportError(RuntimeError):
    pass


@dataclass(frozen=True)
class CheckpointImportReport:
    mode: str
    status: str
    source_database: str
    source_checksum: str
    source_checkpoints: int
    source_writes: int
    planned_checkpoints: int
    imported_checkpoints: int
    identical_checkpoints: int
    conflict_fingerprints: list[str]

    @property
    def has_conflicts(self) -> bool:
        return bool(self.conflict_fingerprints)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


@dataclass(frozen=True)
class _Write:
    task_id: str
    task_path: str
    index: int
    channel: str
    value: Any


@dataclass(frozen=True)
class _Checkpoint:
    thread_id: str
    namespace: str
    checkpoint_id: str
    parent_checkpoint_id: str | None
    checkpoint: dict[str, Any]
    metadata: dict[str, Any]
    writes: tuple[_Write, ...]

    @property
    def config(self) -> dict[str, dict[str, str]]:
        return {
            "configurable": {
                "thread_id": self.thread_id,
                "checkpoint_ns": self.namespace,
                "checkpoint_id": self.checkpoint_id,
            }
        }


class CheckpointDataImporter:
    """Move complete LangGraph SQLite history through the saver interface."""

    def __init__(
        self,
        source_path: Path,
        target: BaseCheckpointSaver[Any],
    ) -> None:
        self._source_path = source_path.expanduser().resolve()
        self._target = target
        self._serde = JsonPlusSerializer(allowed_msgpack_modules=None)

    def run(self, *, apply: bool = False) -> CheckpointImportReport:
        checkpoints, write_count = self._read_source()
        planned: list[_Checkpoint] = []
        identical = 0
        conflicts: list[str] = []

        for source in checkpoints:
            target = self._target.get_tuple(source.config)
            if target is None:
                planned.append(source)
            elif self._matches(source, target):
                identical += 1
            else:
                conflicts.append(_fingerprint(source))

        imported = 0
        if apply and not conflicts:
            for checkpoint in planned:
                self._write_checkpoint(checkpoint)
                imported += 1

        status = "conflicts" if conflicts else "imported" if apply else "planned"
        return CheckpointImportReport(
            mode="apply" if apply else "dry-run",
            status=status,
            source_database=str(self._source_path),
            source_checksum=_file_digest(self._source_path),
            source_checkpoints=len(checkpoints),
            source_writes=write_count,
            planned_checkpoints=len(planned),
            imported_checkpoints=imported,
            identical_checkpoints=identical,
            conflict_fingerprints=conflicts,
        )

    def _read_source(self) -> tuple[list[_Checkpoint], int]:
        if not self._source_path.is_file():
            raise CheckpointImportError(
                f"Checkpoint database does not exist: {self._source_path}"
            )
        source_uri = f"file:{self._source_path.as_posix()}?mode=ro"
        try:
            with closing(sqlite3.connect(source_uri, uri=True)) as connection:
                connection.row_factory = sqlite3.Row
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                if "checkpoints" not in tables:
                    raise CheckpointImportError(
                        "Checkpoint database has no checkpoints table"
                    )
                checkpoint_columns = _columns(connection, "checkpoints")
                required = {
                    "thread_id",
                    "checkpoint_ns",
                    "checkpoint_id",
                    "parent_checkpoint_id",
                    "type",
                    "checkpoint",
                    "metadata",
                }
                if not required.issubset(checkpoint_columns):
                    raise CheckpointImportError(
                        "Checkpoint database schema is not supported"
                    )
                writes = self._read_writes(connection, tables)
                rows = connection.execute(
                    "SELECT thread_id, checkpoint_ns, checkpoint_id, "
                    "parent_checkpoint_id, type, checkpoint, metadata "
                    "FROM checkpoints ORDER BY thread_id, checkpoint_ns, checkpoint_id"
                ).fetchall()
        except CheckpointImportError:
            raise
        except (sqlite3.Error, ValueError, TypeError) as error:
            raise CheckpointImportError("Could not read checkpoint database") from error

        checkpoint_keys = {
            (str(row["thread_id"]), str(row["checkpoint_ns"]), str(row["checkpoint_id"]))
            for row in rows
        }
        if set(writes) - checkpoint_keys:
            raise CheckpointImportError("Checkpoint database has orphan pending writes")

        checkpoints: list[_Checkpoint] = []
        try:
            for row in rows:
                key = (
                    str(row["thread_id"]),
                    str(row["checkpoint_ns"]),
                    str(row["checkpoint_id"]),
                )
                parent_id = (
                    str(row["parent_checkpoint_id"])
                    if row["parent_checkpoint_id"] is not None
                    else None
                )
                parent_key = (key[0], key[1], parent_id)
                if parent_id is not None and parent_key not in checkpoint_keys:
                    raise CheckpointImportError(
                        "Checkpoint database has a missing parent checkpoint"
                    )
                metadata_blob = row["metadata"]
                if isinstance(metadata_blob, str):
                    metadata_text = metadata_blob
                elif metadata_blob is not None:
                    metadata_text = bytes(metadata_blob).decode("utf-8")
                else:
                    metadata_text = "{}"
                metadata = json.loads(metadata_text)
                checkpoint = self._serde.loads_typed(
                    (str(row["type"]), bytes(row["checkpoint"]))
                )
                if not isinstance(metadata, dict) or not isinstance(checkpoint, dict):
                    raise CheckpointImportError(
                        "Checkpoint database contains unsupported values"
                    )
                if checkpoint.get("id") != key[2]:
                    raise CheckpointImportError(
                        "Checkpoint row ID does not match its serialized value"
                    )
                checkpoints.append(
                    _Checkpoint(
                        thread_id=key[0],
                        namespace=key[1],
                        checkpoint_id=key[2],
                        parent_checkpoint_id=parent_id,
                        checkpoint=checkpoint,
                        metadata=metadata,
                        writes=tuple(writes.get(key, [])),
                    )
                )
        except CheckpointImportError:
            raise
        except Exception as error:
            raise CheckpointImportError(
                "Could not deserialize checkpoint database"
            ) from error
        return checkpoints, sum(len(items) for items in writes.values())

    def _read_writes(
        self,
        connection: sqlite3.Connection,
        tables: set[str],
    ) -> dict[tuple[str, str, str], list[_Write]]:
        if "writes" not in tables:
            return {}
        columns = _columns(connection, "writes")
        required = {
            "thread_id",
            "checkpoint_ns",
            "checkpoint_id",
            "task_id",
            "idx",
            "channel",
            "type",
            "value",
        }
        if not required.issubset(columns):
            raise CheckpointImportError("Checkpoint writes schema is not supported")
        task_path = "task_path" if "task_path" in columns else "'' AS task_path"
        rows = connection.execute(
            "SELECT thread_id, checkpoint_ns, checkpoint_id, task_id, "
            f"{task_path}, idx, channel, type, value FROM writes "
            "ORDER BY thread_id, checkpoint_ns, checkpoint_id, task_path, task_id, idx"
        )
        result: dict[tuple[str, str, str], list[_Write]] = defaultdict(list)
        for row in rows:
            key = (
                str(row["thread_id"]),
                str(row["checkpoint_ns"]),
                str(row["checkpoint_id"]),
            )
            result[key].append(
                _Write(
                    task_id=str(row["task_id"]),
                    task_path=str(row["task_path"]),
                    index=int(row["idx"]),
                    channel=str(row["channel"]),
                    value=self._serde.loads_typed(
                        (str(row["type"]), bytes(row["value"]))
                    ),
                )
            )
        return result

    def _matches(self, source: _Checkpoint, target: Any) -> bool:
        parent_id = None
        if target.parent_config is not None:
            parent_id = target.parent_config["configurable"].get("checkpoint_id")
        target_writes = target.pending_writes or []
        source_writes = [
            (write.task_id, write.channel, write.value) for write in source.writes
        ]
        return (
            source.parent_checkpoint_id == parent_id
            and _same_value(source.checkpoint, target.checkpoint, self._serde)
            and _same_value(source.metadata, target.metadata, self._serde)
            and _same_value(source_writes, target_writes, self._serde)
        )

    def _write_checkpoint(self, source: _Checkpoint) -> None:
        config: dict[str, dict[str, str]] = {
            "configurable": {
                "thread_id": source.thread_id,
                "checkpoint_ns": source.namespace,
            }
        }
        if source.parent_checkpoint_id is not None:
            config["configurable"]["checkpoint_id"] = source.parent_checkpoint_id
        saved = self._target.put(
            config,
            source.checkpoint,
            source.metadata,
            source.checkpoint.get("channel_versions", {}),
        )
        grouped: dict[tuple[str, str], list[tuple[str, Any]]] = defaultdict(list)
        for write in source.writes:
            grouped[(write.task_id, write.task_path)].append(
                (write.channel, write.value)
            )
        for (task_id, task_path), writes in grouped.items():
            self._target.put_writes(saved, writes, task_id, task_path)


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]) for row in connection.execute(f'PRAGMA table_info("{table}")')}


def _same_value(left: Any, right: Any, serde: JsonPlusSerializer) -> bool:
    try:
        if left == right:
            return True
    except Exception:
        pass
    try:
        return serde.dumps_typed(left) == serde.dumps_typed(right)
    except Exception:
        return False


def _fingerprint(checkpoint: _Checkpoint) -> str:
    value = f"{checkpoint.thread_id}\0{checkpoint.namespace}\0{checkpoint.checkpoint_id}"
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
