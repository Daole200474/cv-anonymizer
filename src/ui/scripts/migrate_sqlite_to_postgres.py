"""Safely copy an existing UI SQLite database and its artifacts to PostgreSQL/S3.

Run from the repository root. The default mode is a read-only dry run against
the SQLite source; --execute requires a separately provisioned empty target.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ui import app as ui_app  # noqa: E402
from src.ui.file_storage import FileStorage  # noqa: E402
from src.ui.migration import MigrationError, build_plan, migrate_rows  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", required=True, type=Path, help="Existing UI SQLite database file")
    parser.add_argument(
        "--source-data-root",
        type=Path,
        help="Copied data/private root containing files referenced by the SQLite database",
    )
    parser.add_argument(
        "--allow-missing-raw",
        action="store_true",
        help="Keep records whose raw file was already removed by retention; report their count",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Write to PostgreSQL and upload artifacts; without this flag only plan/validate",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.sqlite.is_file():
        print("SQLite source file was not found.", file=sys.stderr)
        return 2
    if not os.getenv("DATABASE_URL") and not os.getenv("PGHOST"):
        print("Configure DATABASE_URL or PGHOST/PGDATABASE/PGUSER/PGPASSWORD for the PostgreSQL target.", file=sys.stderr)
        return 2
    if os.getenv("OBJECT_STORAGE_BACKEND", "").strip().casefold() != "s3":
        print("Set OBJECT_STORAGE_BACKEND=s3 and configure S3_BUCKET/AWS_REGION for the target.", file=sys.stderr)
        return 2

    source_uri = f"file:{quote(args.sqlite.resolve().as_posix(), safe='/:')}?mode=ro"
    source = sqlite3.connect(source_uri, uri=True)
    destination = None
    try:
        # db() creates/updates the target schema and returns a PG connection. It
        # does not copy rows; build_plan refuses to proceed unless target tables
        # are empty, even in dry-run mode.
        destination = ui_app.db()
        storage = FileStorage()
        plan = build_plan(
            source,
            destination,
            bucket=storage.bucket,
            source_data_root=args.source_data_root,
            allow_missing_raw=args.allow_missing_raw,
        )
        print("Preflight succeeded. Source row counts:")
        for table, count in plan.source_counts.items():
            print(f"  {table}: {count}")
        print(f"Referenced file artifacts: {len(plan.artifacts)}")
        print(f"Extracted JSON files to regenerate from database data: {plan.generated_extraction_count}")
        print(f"Raw files missing because of retention: {plan.missing_raw_count}")
        if not args.execute:
            print("Dry run only; no records or files were copied. Review the counts, back up the source, then rerun with --execute.")
            return 0

        print("This will write to the empty PostgreSQL target and upload files to the configured S3 bucket.")
        if input("Type MIGRATE to continue: ").strip() != "MIGRATE":
            print("Cancelled; source and target records were not changed.")
            return 1
        copied = migrate_rows(source, destination, storage, plan)
        print("Migration complete. Copied row counts:")
        for table, count in copied.items():
            print(f"  {table}: {count}")
        print("The SQLite source file and its data files were left unchanged.")
        return 0
    except MigrationError as exc:
        if destination is not None:
            try:
                destination.execute("ROLLBACK")
            except Exception:
                pass
        # MigrationError messages are stable, code-defined diagnostics. They
        # intentionally contain no DB values, artifact paths, or credentials.
        print(f"Migration stopped safely ({exc}). Check target configuration, schema, and source references.", file=sys.stderr)
        return 2
    except Exception as exc:
        if destination is not None:
            try:
                destination.execute("ROLLBACK")
            except Exception:
                pass
        # Do not include underlying driver errors: they can contain connection
        # strings or local artifact paths.
        print(f"Migration stopped safely ({type(exc).__name__}). Check target configuration, schema, and source references.", file=sys.stderr)
        return 2
    finally:
        source.close()
        if destination is not None:
            destination.close()


if __name__ == "__main__":
    raise SystemExit(main())
