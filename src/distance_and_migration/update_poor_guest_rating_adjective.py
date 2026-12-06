"""Update poor guest rating adjective.

Reads from the ``fc_product`` table in MySQL. Writes to the ``hotels``
collection in MongoDB. Takes its input from ``hotels.csv``.

This script changes data: it writes documents in MongoDB. Pass
``--apply`` to make the changes; without it the script reads, reports
what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_URI``,
``MYSQL_DATABASE``, ``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See
``.env.example``.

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
import pymongo

LOGGER = logging.getLogger("update-poor-guest-rating-adjective")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def update_mongo_hotels_document(product_id, grs_adjective_new):
    if APPLY:
        mydb.hotels.find_one_and_update(
            {"_id": product_id}, {"$set": {"grs_adjective_new": grs_adjective_new}}
        )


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
        "--output",
        type=Path,
        default=Path("grs_updates_prod_hotels.csv"),
        help="CSV this writes to (default: %(default)s)",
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

    # Declared global because the functions above read these names.
    global mydb

    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mydb = myclient["travelplatform"]
    dblist = myclient.list_database_names()
    if "travelplatform" in dblist:
        LOGGER.info("The database exists.")
    df = pd.read_csv(args.input, encoding="utf-8")
    for index, row in df.iterrows():

        product_id = int(row["_id"])

        mysqldb = mysql.connector.connect(
            host=os.environ["MYSQL_HOST"],
            user=os.environ["MYSQL_USER"],
            password=os.environ["MYSQL_PASSWORD"],
            database=os.environ["MYSQL_DATABASE"],
        )
        mycursor = mysqldb.cursor()
        mycursor.execute(
            "SELECT grs_adjective_new FROM fc_product where id = "
            + str(product_id)
            + ";"
        )
        results = mycursor.fetchall()

        grs_adjective_new = str(results[0][0])

        if (
            grs_adjective_new == "None"
            or grs_adjective_new == "nan"
            or grs_adjective_new == "NULL"
            or grs_adjective_new == "Null"
            or grs_adjective_new == 0
        ):
            grs_adjective_new = ""

        with open(args.output, "a", encoding="utf8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([product_id, grs_adjective_new])

        LOGGER.info(product_id)
        LOGGER.info(grs_adjective_new)
        update_mongo_hotels_document(product_id, grs_adjective_new)
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
