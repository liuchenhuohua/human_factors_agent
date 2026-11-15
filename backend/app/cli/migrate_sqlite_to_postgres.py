import argparse
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.config import settings
from app.database_migrations import (
    DatabaseMigrationManager,
    normalize_sqlalchemy_database_url,
)
from app.domain_data_import import DomainDataImporter, DomainImportError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit and import SQLite domain data into PostgreSQL."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=settings.database_path,
        help="Source SQLite database path (defaults to HFA_DATABASE_PATH).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write to PostgreSQL. Without this flag the command is read-only.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        help="Optional path for the JSON audit report.",
    )
    args = parser.parse_args(argv)

    if settings.database_url is None:
        parser.error("HFA_DATABASE_URL must contain a PostgreSQL URL")
    database_url = normalize_sqlalchemy_database_url(
        settings.database_url.get_secret_value()
    )
    if make_url(database_url).get_backend_name() != "postgresql":
        parser.error("HFA_DATABASE_URL must contain a PostgreSQL URL")

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        if args.apply:
            DatabaseMigrationManager(database_url).upgrade()
        report = DomainDataImporter(args.source, engine).run(apply=args.apply)
    except DomainImportError as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        engine.dispose()

    rendered = report.to_json()
    print(rendered)
    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    return 2 if report.has_conflicts else 0


if __name__ == "__main__":
    raise SystemExit(main())
