import argparse
import sys
from pathlib import Path

from app.config import settings
from app.migration_bundle import (
    MigrationBundleBuilder,
    MigrationBundleError,
    MigrationBundleVerifier,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create or verify an auditable local migration bundle."
    )
    parser.add_argument("--output", type=Path, help="ZIP path to create.")
    parser.add_argument("--verify", type=Path, help="Verify an existing bundle.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace an existing --output file.",
    )
    args = parser.parse_args(argv)

    if bool(args.output) == bool(args.verify):
        parser.error("provide exactly one of --output or --verify")
    if args.output is not None and settings.object_storage_backend != "local":
        parser.error(
            "creating migration bundles from S3 is not supported yet; "
            "use HFA_OBJECT_STORAGE_BACKEND=local"
        )

    try:
        if args.verify is not None:
            report = MigrationBundleVerifier().verify(args.verify)
            print(report.model_dump_json(indent=2))
            return 0

        manifest = MigrationBundleBuilder(
            domain_database_path=settings.database_path,
            checkpoint_database_path=settings.checkpoint_database_path,
            document_storage_path=settings.document_storage_path,
            dataset_storage_path=settings.dataset_storage_path,
        ).build(args.output, overwrite=args.overwrite)
        print(manifest.model_dump_json(indent=2))
        return 0
    except MigrationBundleError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
