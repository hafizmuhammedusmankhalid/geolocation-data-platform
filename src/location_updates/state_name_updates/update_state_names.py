"""Update state names.

This script changes data. Pass ``--apply`` to make the changes; without
it the script reads, reports what it would write, and changes nothing.

Configuration comes from the environment: ``DG_DB_DATABASE``,
``DG_DB_PASSWORD``, ``DG_DB_USERNAME``, ``MYSQL_HOST``. See
``.env.example``.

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

LOGGER = logging.getLogger("update-state-names")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("supplier_h_mapped_properties.csv"),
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

    # Database credentials
    DG_DB_HOST = os.environ["MYSQL_HOST"]
    DG_DB_USERNAME = os.environ["DG_DB_USERNAME"]
    DG_DB_PASSWORD = os.environ["DG_DB_PASSWORD"]
    DG_DB_DATABASE = os.environ["DG_DB_DATABASE"]
    # CSV file path (update this to your actual file path)
    csv_file_path = args.input
    # Read the CSV file
    df = pd.read_csv(csv_file_path)
    # Create connection
    connection = pymysql.connect(
        host=DG_DB_HOST,
        user=DG_DB_USERNAME,
        password=DG_DB_PASSWORD,
        database=DG_DB_DATABASE,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with connection.cursor() as cursor:
            for index, row in df.iterrows():
                product_id = row["id"]
                matched_state = row["matched_state"]
                LOGGER.info("%s %s", product_id, matched_state)

                # First update query
                query1 = "UPDATE fc_product SET m_state = %s WHERE id = %s"
                if APPLY:
                    cursor.execute(query1, (matched_state, product_id))

                # Second update query
                query2 = (
                    "UPDATE fc_product_address_new SET state = %s, m_state = %s WHERE"
                    " productId = %s"
                )
                if APPLY:
                    cursor.execute(query2, (matched_state, matched_state, product_id))

            # Commit changes
            connection.commit()
            LOGGER.info("Update completed successfully.")

    except Exception:
        LOGGER.exception("Error occurred")

    finally:
        connection.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
