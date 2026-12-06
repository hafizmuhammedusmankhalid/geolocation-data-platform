"""Write the corrected state names from a CSV back to MySQL.

Takes its input from ``States_Final.csv``.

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
from pathlib import Path

import mysql.connector
import pandas as pd
from unidecode import unidecode

LOGGER = logging.getLogger("update-state-names-in-mysql")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("States_Final.csv"),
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

    df = pd.read_csv(args.input, encoding="utf-8").fillna("")
    # Connect to the database
    mysqldb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mycursor = mysqldb.cursor()
    # Process each row
    for index, row in df.iterrows():
        correct_state = unidecode(str(row["correct_state"]))
        correct_country = unidecode(str(row["correct_country"]))
        old_state = unidecode(str(row["state"]))
        old_country = unidecode(str(row["country"]))

        try:
            query = """
                UPDATE fc_product
                SET m_state = %s, m_country = %s
                WHERE m_state = %s AND m_country = %s
            """
            values = (
                correct_state.title(),
                correct_country.title(),
                old_state,
                old_country,
            )
            if APPLY:
                mycursor.execute(query, values)
            mysqldb.commit()
            LOGGER.info(
                f"Updated: {old_state}, {old_country} -> {correct_state.title()},"
                f" {correct_country.title()}"
            )

        except mysql.connector.Error as err:
            LOGGER.info(
                f"[Error] Row {index}: Could not update '{old_state}, {old_country}' =>"
                f" {correct_state}, {correct_country}"
            )
            LOGGER.info("Error: %s", err)
    mysqldb.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
