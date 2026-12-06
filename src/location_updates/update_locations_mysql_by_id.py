"""Update locations in MySQL by id.

Takes its input from ``hotels.csv``.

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

LOGGER = logging.getLogger("update-locations-mysql-by-id")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("hotels.csv"),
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

    # Load the CSV file
    df = pd.read_csv(args.input, encoding="utf-8")
    # Connect to MySQL
    mysqldb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mycursor = mysqldb.cursor()
    total_rows = len(df)
    # Iterate through the rows
    for index, row in df.iterrows():
        product_id = str(row["_id"])
        m_city = (
            unidecode(str(row["m_city"])) if str(row["m_city"]).lower() != "nan" else ""
        )
        m_state = (
            unidecode(str(row["m_state"]))
            if str(row["m_state"]).lower() != "nan"
            else ""
        )
        m_country = (
            unidecode(str(row["m_country"]))
            if str(row["m_country"]).lower() != "nan"
            else ""
        )

        m_city = m_city.title()
        m_state = m_state.title()
        m_country = m_country.title()

        query = """
            UPDATE fc_product
            SET m_city = %s, m_state = %s, m_country = %s
            WHERE id = %s
        """
        try:
            if APPLY:
                mycursor.execute(query, (m_city, m_state, m_country, product_id))
            mysqldb.commit()
            LOGGER.info(
                "[%s/%s] Updated product_id %s", index + 1, total_rows, product_id
            )
        except Exception as e:
            LOGGER.info(
                "[%s/%s] Error on product_id %s: %s",
                index + 1,
                total_rows,
                product_id,
                e,
            )
    # Close connection
    mycursor.close()
    mysqldb.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
