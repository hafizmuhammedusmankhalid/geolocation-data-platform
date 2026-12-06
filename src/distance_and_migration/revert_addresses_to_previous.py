"""Put each product's previous address back, undoing an address update.

This script changes data. Pass ``--apply`` to make the changes; without
it the script reads, reports what it would write, and changes nothing.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
import time
from math import ceil
from pathlib import Path

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("revert-addresses-to-previous")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False

# === CONFIG ===
BATCH_SIZE = 200
MAX_RETRIES = 10
RETRY_DELAY = 5  # seconds


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("production_ids.csv"),
        help="CSV of product ids to roll back (default: %(default)s)",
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

    # === MYSQL CONNECTION ===
    mydb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mydb.cursor()
    # === READ IDS ===
    df = pd.read_csv(args.input)
    ids = df["id"].tolist()
    total_batches = ceil(len(ids) / BATCH_SIZE)
    LOGGER.info("Total IDs: %s, Total batches: %s", len(ids), total_batches)
    # === PROCESS IN BATCHES ===
    for batch_num in range(total_batches):
        start = batch_num * BATCH_SIZE
        end = start + BATCH_SIZE
        batch_ids = ids[start:end]

        id_tuple = tuple(batch_ids)
        if len(id_tuple) == 1:
            id_tuple = f"({id_tuple[0]})"

        select_query = f"""
            SELECT id, display_address
            FROM fc_product
            WHERE id IN {id_tuple}
        """

        try:
            cursor.execute(select_query)
            results = cursor.fetchall()
        except Exception as e:
            LOGGER.info("Error fetching batch %s: %s", batch_num + 1, e)
            continue

        for prod_id, display_address in results:
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    update_query = """
                        UPDATE fc_product
                        SET display_address_old = %s
                        WHERE id = %s
                    """
                    if APPLY:
                        cursor.execute(update_query, (display_address, prod_id))
                    mydb.commit()
                    break  # success ? exit retry loop

                except mysql.connector.errors.DatabaseError as e:
                    if "Lock wait timeout" in str(e):
                        LOGGER.info(
                            f"Lock wait timeout on ID {prod_id} (attempt"
                            f" {attempt}/{MAX_RETRIES}), retrying in {RETRY_DELAY}s"
                        )
                        time.sleep(RETRY_DELAY)
                        continue
                    else:
                        LOGGER.info("Unexpected DB error on ID %s: %s", prod_id, e)
                        break
                except Exception as e:
                    LOGGER.info("General error on ID %s: %s", prod_id, e)
                    break
            else:
                LOGGER.info(
                    "Failed to update ID %s after %s retries", prod_id, MAX_RETRIES
                )

        LOGGER.info(
            "Batch %s/%s updated (%s rows)",
            batch_num + 1,
            total_batches,
            len(batch_ids),
        )
    cursor.close()
    mydb.close()
    LOGGER.info("All done!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
