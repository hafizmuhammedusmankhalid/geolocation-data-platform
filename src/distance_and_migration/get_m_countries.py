"""Fetch m countries.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import csv
import logging
import os
import sys
from pathlib import Path

import mysql.connector

LOGGER = logging.getLogger("get-m-countries")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("countries.csv"),
        help="CSV this appends its rows to (default: %(default)s)",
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

    try:
        # Connect to the database
        mydb = mysql.connector.connect(
            host=os.environ["MYSQL_HOST"],
            user=os.environ["MYSQL_USER"],
            password=os.environ["MYSQL_PASSWORD"],
            database=os.environ["MYSQL_DATABASE"],
        )

        cursor = mydb.cursor()

        # Execute the query
        query = (
            'SELECT m_country FROM fc_product WHERE status = "Publish" GROUP BY'
            " m_country"
        )
        cursor.execute(query)

        # Fetch all results
        results = cursor.fetchall()

        # Write results to CSV
        with open(args.output, mode="w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["m_country"])  # CSV header
            writer.writerows(results)

        LOGGER.info("Data has been successfully written to countries.csv")

    except mysql.connector.Error as err:
        LOGGER.info("Error: %s", err)

    finally:
        if mydb.is_connected():
            cursor.close()
            mydb.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
