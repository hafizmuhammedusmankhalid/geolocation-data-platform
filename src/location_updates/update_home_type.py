"""Update home type.

This script changes data. Pass ``--apply`` to make the changes; without
it the script reads, reports what it would write, and changes nothing.

Configuration comes from the environment: ``MYSQL_DB``, ``MYSQL_HOST``,
``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import pymysql

LOGGER = logging.getLogger("update-home-type")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False

# ==== CONFIG ====
HOTELS_COLLECTION = "hotels"
VRS_COLLECTION = "vacation_rentals"


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("update_home_type_hotel.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="perform the writes; without this the script changes nothing",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="log every record",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )
    global APPLY
    APPLY = args.apply
    if not APPLY:
        # Stamp every record. The messages around each write were
        # written for a real run -- "MySQL updated ID 5" -- and must
        # not read as a change that happened.
        for handler in logging.getLogger().handlers:
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s  %(levelname)-7s [dry run] %(message)s",
                    datefmt="%H:%M:%S",
                )
            )
        LOGGER.info("nothing will be written; pass --apply to make changes")

    # MySQL
    MYSQL_HOST = os.environ["MYSQL_HOST"]
    MYSQL_USER = os.environ["MYSQL_USER"]
    MYSQL_PASSWORD = os.environ["MYSQL_PASSWORD"]
    MYSQL_DB = os.environ["MYSQL_DB"]
    # MongoDB
    # ==== STEP 1: Read CSV ====
    df = pd.read_csv(args.input)
    if "id" not in df.columns:
        raise ValueError("CSV file must contain an 'id' column.")
    ids = df["id"].dropna().astype(int).tolist()
    if not ids:
        raise ValueError("No valid IDs found in CSV.")
    LOGGER.info("Found %s IDs to update.", len(ids))
    # ==== STEP 2: Update MySQL ====
    LOGGER.info("Updating MySQL...")
    mysql_conn = pymysql.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DB,
        cursorclass=pymysql.cursors.DictCursor,
    )
    mysql_cursor = mysql_conn.cursor()
    for product_id in ids:
        sql = (
            "UPDATE fc_product SET home_type = %s, is_sync_to_mongo = %s WHERE id = %s"
        )
        if APPLY:
            mysql_cursor.execute(sql, ("Hotel", 1188, product_id))
        mysql_conn.commit()
        LOGGER.info("MySQL: Updated product ID %s to home_type='Hotel'.", product_id)
    mysql_cursor.close()
    mysql_conn.close()
    LOGGER.info("Update complete.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
