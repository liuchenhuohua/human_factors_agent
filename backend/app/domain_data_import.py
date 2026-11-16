import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine, URL

from app.database_schema import DOMAIN_TABLES


class DomainImportError(RuntimeError):
    pass


@dataclass(frozen=True)
class TableImportReport:
    table: str
    source_present: bool
    source_rows: int
    planned_inserts: int
    inserted_rows: int
    identical_rows: int
    conflict_fingerprints: list[str]
    source_checksum: str


@dataclass(frozen=True)
class DomainImportReport:
    mode: str
    status: str
    generated_at: str
    source_database: str
    target_database: str
    source_checksum: str
    tables: list[TableImportReport]

    @property
    def has_conflicts(self) -> bool:
        return any(table.conflict_fingerprints for table in self.tables)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


class DomainDataImporter:
    def __init__(self, source_path: Path, target_engine: Engine) -> None:
        self._source_path = source_path.expanduser().resolve()
        self._target_engine = target_engine

    def run(self, *, apply: bool = False) -> DomainImportReport:
        if not self._source_path.is_file():
            raise DomainImportError(
                f"SQLite source database does not exist: {self._source_path}"
            )

        source_uri = f"file:{self._source_path.as_posix()}?mode=ro"
        try:
            with closing(sqlite3.connect(source_uri, uri=True)) as source:
                source.row_factory = sqlite3.Row
                source_tables = _sqlite_table_names(source)
                with self._target_engine.connect() as target:
                    with target.begin():
                        self._require_target_schema(target)
                        if apply and target.dialect.name == "postgresql":
                            self._lock_target_tables(target)
                        reports, pending = self._compare(
                            source,
                            source_tables,
                            target,
                        )
                        has_conflicts = any(
                            report.conflict_fingerprints for report in reports
                        )
                        if apply and not has_conflicts:
                            for table in DOMAIN_TABLES:
                                rows = pending[table.name]
                                if rows:
                                    target.execute(sa.insert(table), rows)
        except DomainImportError:
            raise
        except Exception as error:
            raise DomainImportError("Domain data import failed") from error

        status = "conflicts" if has_conflicts else "imported" if apply else "planned"
        completed_reports = [
            TableImportReport(
                **{
                    **asdict(report),
                    "inserted_rows": (
                        report.planned_inserts
                        if apply and not has_conflicts
                        else 0
                    ),
                }
            )
            for report in reports
        ]
        return DomainImportReport(
            mode="apply" if apply else "dry-run",
            status=status,
            generated_at=datetime.now(timezone.utc).isoformat(),
            source_database=str(self._source_path),
            target_database=redacted_database_url(self._target_engine.url),
            source_checksum=_overall_checksum(completed_reports),
            tables=completed_reports,
        )

    def _compare(
        self,
        source: sqlite3.Connection,
        source_tables: set[str],
        target: Connection,
    ) -> tuple[list[TableImportReport], dict[str, list[dict[str, object]]]]:
        reports: list[TableImportReport] = []
        pending: dict[str, list[dict[str, object]]] = {}
        for table in DOMAIN_TABLES:
            if table.name not in source_tables:
                reports.append(
                    TableImportReport(
                        table=table.name,
                        source_present=False,
                        source_rows=0,
                        planned_inserts=0,
                        inserted_rows=0,
                        identical_rows=0,
                        conflict_fingerprints=[],
                        source_checksum=_rows_checksum([]),
                    )
                )
                pending[table.name] = []
                continue

            source_rows = _read_source_rows(source, table)
            target_rows = [
                dict(row)
                for row in target.execute(sa.select(table)).mappings().all()
            ]
            planned, identical, conflicts = _classify_rows(
                table,
                source_rows,
                target_rows,
            )
            reports.append(
                TableImportReport(
                    table=table.name,
                    source_present=True,
                    source_rows=len(source_rows),
                    planned_inserts=len(planned),
                    inserted_rows=0,
                    identical_rows=identical,
                    conflict_fingerprints=conflicts,
                    source_checksum=_rows_checksum(source_rows),
                )
            )
            pending[table.name] = planned
        return reports, pending

    def _require_target_schema(self, target: Connection) -> None:
        existing = set(sa.inspect(target).get_table_names())
        missing = [table.name for table in DOMAIN_TABLES if table.name not in existing]
        if missing:
            raise DomainImportError(
                "Target database schema is incomplete: " + ", ".join(missing)
            )

    @staticmethod
    def _lock_target_tables(target: Connection) -> None:
        table_names = ", ".join(f'"{table.name}"' for table in DOMAIN_TABLES)
        target.exec_driver_sql(
            f"LOCK TABLE {table_names} IN SHARE ROW EXCLUSIVE MODE"
        )


def redacted_database_url(database_url: URL) -> str:
    return database_url.render_as_string(hide_password=True)


def _sqlite_table_names(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    ).fetchall()
    return {row[0] for row in rows}


def _read_source_rows(
    connection: sqlite3.Connection,
    table: sa.Table,
) -> list[dict[str, object]]:
    columns = [column.name for column in table.columns]
    primary_keys = [column.name for column in table.primary_key.columns]
    selected = ", ".join(f'"{column}"' for column in columns)
    ordering = ", ".join(f'"{column}"' for column in primary_keys)
    rows = connection.execute(
        f'SELECT {selected} FROM "{table.name}" ORDER BY {ordering}'
    ).fetchall()
    return [{column: row[column] for column in columns} for row in rows]


def _classify_rows(
    table: sa.Table,
    source_rows: list[dict[str, object]],
    target_rows: list[dict[str, object]],
) -> tuple[list[dict[str, object]], int, list[str]]:
    key_columns = [column.name for column in table.primary_key.columns]
    target_by_key = {
        _row_key(row, key_columns): row
        for row in target_rows
    }
    unique_constraints = [
        [column.name for column in constraint.columns]
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint)
    ]
    target_unique = {
        tuple(columns): {
            _row_key(row, columns): row
            for row in target_rows
        }
        for columns in unique_constraints
    }
    planned: list[dict[str, object]] = []
    identical = 0
    conflicts: list[str] = []
    for row in source_rows:
        primary_key = _row_key(row, key_columns)
        existing = target_by_key.get(primary_key)
        if existing is not None:
            if existing == row:
                identical += 1
            else:
                conflicts.append(_key_fingerprint(table.name, primary_key))
            continue

        unique_conflict = False
        for columns, indexed_rows in target_unique.items():
            unique_key = _row_key(row, list(columns))
            if unique_key in indexed_rows:
                conflicts.append(
                    _key_fingerprint(
                        f"{table.name}:{','.join(columns)}",
                        unique_key,
                    )
                )
                unique_conflict = True
                break
        if not unique_conflict:
            planned.append(row)
    return planned, identical, conflicts


def _row_key(row: dict[str, object], columns: list[str]) -> tuple[object, ...]:
    return tuple(row[column] for column in columns)


def _key_fingerprint(scope: str, key: tuple[object, ...]) -> str:
    payload = json.dumps([scope, *key], ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _rows_checksum(rows: list[dict[str, object]]) -> str:
    payload = json.dumps(
        rows,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _overall_checksum(reports: list[TableImportReport]) -> str:
    payload = "\n".join(
        f"{report.table}:{report.source_checksum}" for report in reports
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
