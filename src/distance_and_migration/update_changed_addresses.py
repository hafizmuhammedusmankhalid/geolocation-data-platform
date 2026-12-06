"""Write the corrected addresses from a CSV back to MySQL in batches.

The address-normalisation stage of this pipeline emits its results as a
set of CSV parts, each holding a product id and the rebuilt
``combined_address`` for it. This script applies those values to
``fc_product.display_address``.

The table is live and large, so the update is deliberately unexciting:

* Rows go up in batches through ``executemany``, one commit per batch,
  rather than one statement and one commit per row. Fewer, shorter
  transactions is what keeps this from fighting the application for row
  locks.
* ``Lock wait timeout`` is treated as expected rather than exceptional.
  A batch that times out is retried after a pause that widens with each
  attempt; only after the retries are used up is it reported as failed
  and skipped, so one hot row cannot stall the whole run.
* Nothing is written unless ``--apply`` is passed. The default run reads
  the CSVs, reports what it would change, and touches nothing.

Connection details come from MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD and
MYSQL_DATABASE; see .env.example.

Usage:
    python update_changed_addresses.py --input "merged_part_*.csv"
    python update_changed_addresses.py --input "merged_part_*.csv" --apply
"""

from __future__ import annotations

import argparse
import glob
import logging
import os
import sys
import time
from pathlib import Path

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("update-changed-addresses")

DEFAULT_PATTERN = "merged_part_*.csv"
DEFAULT_BATCH_SIZE = 200
MAX_ATTEMPTS = 10
BASE_RETRY_SECONDS = 5

UPDATE_SQL = "UPDATE fc_product SET display_address = %s WHERE id = %s"

REQUIRED_COLUMNS = ["id", "combined_address"]


def connect() -> "mysql.connector.MySQLConnection":
    """Open a MySQL connection from the environment."""
    return mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )


def load_updates(pattern: str) -> list[tuple[str, int]]:
    """Read every CSV part matching `pattern` into update parameters.

    Returns (display_address, product_id) tuples in the order the
    UPDATE statement expects them, so they can go straight to
    executemany. Rows missing either value are dropped: an empty address
    would overwrite a good one with nothing.
    """
    paths = sorted(Path(p) for p in glob.glob(pattern))
    if not paths:
        raise FileNotFoundError(f"no CSV parts match {pattern!r}")

    frames = []
    for path in paths:
        LOGGER.info("reading %s", path)
        frames.append(pd.read_csv(path, usecols=REQUIRED_COLUMNS))

    merged = pd.concat(frames, ignore_index=True)
    before = len(merged)
    merged = merged.dropna(subset=REQUIRED_COLUMNS)
    if len(merged) != before:
        LOGGER.warning(
            "dropped %d row(s) with a missing id or address", before - len(merged)
        )

    return [
        (str(address), int(product_id))
        for product_id, address in merged.itertuples(index=False, name=None)
    ]


def is_lock_timeout(error: Exception) -> bool:
    """Whether this error is the transient lock-wait timeout."""
    return "Lock wait timeout" in str(error)


def apply_batch(
    connection: "mysql.connector.MySQLConnection",
    batch: list[tuple[str, int]],
) -> bool:
    """Apply one batch, retrying while the only problem is lock contention.

    Returns True if the batch was committed. A batch that keeps timing
    out is given up on and reported, rather than retried for ever.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        cursor = connection.cursor()
        try:
            cursor.executemany(UPDATE_SQL, batch)
            connection.commit()
            return True
        except mysql.connector.Error as error:
            connection.rollback()
            if not is_lock_timeout(error):
                LOGGER.error("batch failed, not retrying: %s", error)
                return False
            pause = BASE_RETRY_SECONDS * attempt
            LOGGER.warning(
                "lock wait timeout on attempt %d/%d, retrying in %ds",
                attempt,
                MAX_ATTEMPTS,
                pause,
            )
            time.sleep(pause)
        finally:
            cursor.close()

    LOGGER.error(
        "gave up on a batch of %d row(s) after %d attempts", len(batch), MAX_ATTEMPTS
    )
    return False


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default=DEFAULT_PATTERN,
        help=f"glob for the CSV parts to apply (default: {DEFAULT_PATTERN})",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help=f"rows per transaction (default: {DEFAULT_BATCH_SIZE})",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually write to the database; without it nothing is changed",
    )
    parser.add_argument("--verbose", action="store_true", help="log every batch")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    try:
        updates = load_updates(args.input)
    except (FileNotFoundError, ValueError) as error:
        LOGGER.error("%s", error)
        return 2

    batches = [
        updates[start : start + args.batch_size]
        for start in range(0, len(updates), args.batch_size)
    ]
    LOGGER.info(
        "%d address(es) to apply in %d batch(es) of up to %d",
        len(updates),
        len(batches),
        args.batch_size,
    )

    if not args.apply:
        for address, product_id in updates[:10]:
            LOGGER.info("would set id=%s display_address=%r", product_id, address)
        LOGGER.info("dry run: nothing written. Pass --apply to write.")
        return 0

    started = time.time()
    applied = 0
    failed = 0
    connection = connect()
    try:
        for number, batch in enumerate(batches, start=1):
            if apply_batch(connection, batch):
                applied += len(batch)
            else:
                failed += len(batch)
            LOGGER.debug("batch %d/%d done", number, len(batches))
            if number % 25 == 0 or number == len(batches):
                LOGGER.info(
                    "progress %d/%d rows (%.1f%%) in %.1f min",
                    applied + failed,
                    len(updates),
                    100 * (applied + failed) / len(updates),
                    (time.time() - started) / 60,
                )
    finally:
        connection.close()

    LOGGER.info(
        "finished: %d updated, %d skipped, %.2f min",
        applied,
        failed,
        (time.time() - started) / 60,
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
