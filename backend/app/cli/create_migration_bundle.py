import argparse
import sys
from pathlib import Path

from app.config import settings
from app.migration_bundle import (
    MigrationBundleBuilder,
    MigrationBundleError,
    MigrationBundleVerifier,
)
from app.object_storage import ObjectStorageError
from app.storage_runtime import (
    ObjectStorageConfigurationError,
    build_object_storage_runtime,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Create or verify an auditable migration bundle."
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
    if args.output is not None and settings.database_url is not None:
        parser.error(
            "creating migration bundles currently requires SQLite domain storage; "
            "unset HFA_DATABASE_URL"
        )

    storage_runtime = None
    try:
        if args.verify is not None:
            report = MigrationBundleVerifier().verify(args.verify)
            print(report.model_dump_json(indent=2))
            return 0

        storage_runtime = build_object_storage_runtime(settings)
        manifest = MigrationBundleBuilder(
            domain_database_path=settings.database_path,
            checkpoint_database_path=settings.checkpoint_database_path,
            document_storage=storage_runtime.documents,
            dataset_storage=storage_runtime.datasets,
        ).build(args.output, overwrite=args.overwrite)
        print(manifest.model_dump_json(indent=2))
        return 0
    except (
        MigrationBundleError,
        ObjectStorageConfigurationError,
        ObjectStorageError,
    ) as error:
        print(str(error), file=sys.stderr)
        return 1
    finally:
        if storage_runtime is not None:
            storage_runtime.close()


if __name__ == "__main__":
    raise SystemExit(main())
