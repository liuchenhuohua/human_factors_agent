import argparse
import os
import sys
from contextlib import ExitStack
from pathlib import Path

os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")

from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.checkpoint_data_import import CheckpointImportError
from app.checkpoint_runtime import normalize_psycopg_connection_string
from app.config import settings
from app.database_migrations import (
    DatabaseMigrationManager,
    normalize_sqlalchemy_database_url,
)
from app.domain_data_import import DomainImportError
from app.migration_bundle import MigrationBundleError, MigrationBundleVerifier
from app.migration_bundle_restore import MigrationBundleRestorer
from app.storage_runtime import (
    ObjectStorageConfigurationError,
    build_object_storage_runtime,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify and restore a migration bundle into PostgreSQL."
    )
    parser.add_argument("bundle", type=Path, help="Migration bundle ZIP path.")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Restore data. Without this flag the command is read-only.",
    )
    parser.add_argument("--report", type=Path, help="Optional JSON audit report path.")
    args = parser.parse_args(argv)

    if settings.database_url is None:
        parser.error("HFA_DATABASE_URL must contain a PostgreSQL URL")
    raw_url = settings.database_url.get_secret_value()
    database_url = normalize_sqlalchemy_database_url(raw_url)
    if make_url(database_url).get_backend_name() != "postgresql":
        parser.error("HFA_DATABASE_URL must contain a PostgreSQL URL")

    try:
        storage_runtime = build_object_storage_runtime(settings)
    except ObjectStorageConfigurationError as error:
        print(str(error), file=sys.stderr)
        return 1
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        MigrationBundleVerifier().verify(args.bundle)
        if args.apply:
            DatabaseMigrationManager(database_url).upgrade()
        with ExitStack() as resources:
            checkpointer = resources.enter_context(
                PostgresSaver.from_conn_string(
                    normalize_psycopg_connection_string(raw_url)
                )
            )
            if args.apply:
                checkpointer.setup()
            report = MigrationBundleRestorer(
                args.bundle,
                engine,
                checkpointer,
                storage_runtime.documents,
                storage_runtime.datasets,
            ).run(apply=args.apply)
    except (
        CheckpointImportError,
        DomainImportError,
        MigrationBundleError,
    ) as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception as error:
        print(f"Migration bundle restore failed: {error}", file=sys.stderr)
        return 1
    finally:
        storage_runtime.close()
        engine.dispose()

    rendered = report.to_json()
    print(rendered)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    return 2 if report.has_conflicts else 0


if __name__ == "__main__":
    raise SystemExit(main())
