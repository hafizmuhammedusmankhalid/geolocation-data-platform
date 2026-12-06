"""Fill in each property's city, state and country.

Takes a CSV of product ids, looks each one up in the
``fc_product_address_new`` address table, and writes the same rows back
with ``city``, ``state`` and ``country`` columns added. Ids with no
address row get empty values rather than being dropped, so the output
lines up with the input.

Reads from the ``fc_product_address_new`` table in MySQL.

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

LOGGER = logging.getLogger("fill-property-locations")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("Properties with wrong coordinates or locations - Sheet1.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("Properties_with_locations.csv"),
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

    # Step 1: Read CSV
    csv_file = args.input
    df = pd.read_csv(csv_file)
    # Step 2: Connect to DB
    mydb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mydb.cursor(dictionary=True)
    # Step 3: Fetch data from DB
    city_list, state_list, country_list = [], [], []
    for product_id in df["id"]:
        cursor.execute(
            """
            SELECT city, state, country
            FROM fc_product_address_new
            WHERE productId = %s
        """,
            (product_id,),
        )

        row = cursor.fetchone()

        if row:
            city_list.append(row.get("city"))
            state_list.append(row.get("state"))
            country_list.append(row.get("country"))
        else:
            city_list.append(None)
            state_list.append(None)
            country_list.append(None)
    # Step 4: Add to DataFrame
    df["city"] = city_list
    df["state"] = state_list
    df["country"] = country_list
    # Step 5: Save updated CSV
    output_file = args.output
    df.to_csv(output_file, index=False)
    LOGGER.info("Updated file saved as %s", output_file)

    return 0


if __name__ == "__main__":
    sys.exit(main())
