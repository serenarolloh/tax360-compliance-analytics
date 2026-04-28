#!/usr/bin/env python3
"""
scripts/seed_db.py

Seed the Tax360 PostgreSQL database with synthetic or existing CSV data.

Usage:
    # Full synthetic generation (1 000 taxpayers, 20 000 invoices):
    python scripts/seed_db.py

    # Custom size:
    python scripts/seed_db.py --taxpayers 5000 --invoices 100000

    # From existing CSVs (skip generation):
    python scripts/seed_db.py --from-csv

    # Clear DB first, then seed:
    python scripts/seed_db.py --clear
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

# Ensure project root is on sys.path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
)
logger = logging.getLogger("seed_db")


def wait_for_db(max_retries: int = 15, delay: float = 2.0) -> bool:
    from backend.app.core.database import check_connection
    for attempt in range(max_retries):
        if check_connection():
            logger.info("Database is up.")
            return True
        logger.info("Waiting for database… attempt %d/%d", attempt + 1, max_retries)
        time.sleep(delay)
    return False


def run(args: argparse.Namespace) -> None:
    if not wait_for_db():
        logger.error("Database not available after retries. Aborting.")
        sys.exit(1)

    # Create tables
    from backend.app.core.database import create_tables
    create_tables()
    logger.info("Tables verified / created.")

    from backend.app.core.database import SessionLocal
    db = SessionLocal()

    try:
        if args.from_csv:
            from backend.app.services.synthetic_data_service import seed_from_existing_csvs
            summary = seed_from_existing_csvs(db, base_dir=args.data_dir)
        else:
            from backend.app.services.synthetic_data_service import seed_from_generator
            summary = seed_from_generator(
                db,
                n_taxpayers=args.taxpayers,
                n_invoices=args.invoices,
                seed=args.seed,
                base_dir=args.data_dir,
                clear_existing=args.clear,
            )

        logger.info("Seed complete:")
        for k, v in summary.items():
            logger.info("  %-35s %s", k, v)

    except Exception as exc:
        logger.exception("Seeding failed: %s", exc)
        sys.exit(1)
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Tax360 database")
    parser.add_argument("--taxpayers", type=int, default=1000, help="Number of synthetic taxpayers")
    parser.add_argument("--invoices",  type=int, default=20000, help="Number of synthetic invoices")
    parser.add_argument("--seed",      type=int, default=42,   help="Random seed")
    parser.add_argument("--data-dir",  type=str, default="data/sample", help="CSV data directory")
    parser.add_argument("--from-csv",  action="store_true", help="Load from existing CSVs (skip generation)")
    parser.add_argument("--clear",     action="store_true", help="Truncate existing data before seeding")
    args = parser.parse_args()
    run(args)


if __name__ == "__main__":
    main()
