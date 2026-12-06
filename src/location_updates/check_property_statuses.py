"""Report the MySQL status of each product in a CSV.

Takes its input from ``data_export_properties_staging.csv``.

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
import pandas as pd

LOGGER = logging.getLogger("check-property-statuses")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data_export_properties_staging.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("properties_statuses_staging.csv"),
        help="CSV this writes to (default: %(default)s)",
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

    df = pd.read_csv(args.input, encoding="utf-8")
    mysqldb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mycursor = mysqldb.cursor()
    for index, row in df.iterrows():

        product_id = str(row["_id"])

        query = ""
        query = "SELECT status FROM fc_product WHERE id = " + str(product_id) + ";"
        LOGGER.info(query)
        mycursor.execute(query)
        results = mycursor.fetchall()
        if str(results[0][0]) != "Publish":
            with open(args.output, "a", encoding="utf8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow([product_id, results[0][0]])

    return 0


if __name__ == "__main__":
    sys.exit(main())
