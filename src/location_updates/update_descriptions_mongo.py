"""Update descriptions in MongoDB.

Reads from the ``fc_product`` table in MySQL. Writes to the ``hotels``,
``vacation_rentals`` collections in MongoDB.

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
import logging
import os
import sys

import mysql.connector
import pymongo

LOGGER = logging.getLogger("update-descriptions-mongo")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def update_mongo_vrs_document(product_id, description, dynamic_description):
    if APPLY:
        mydb.vacation_rentals.find_one_and_update(
            {"_id": product_id},
            {
                "$set": {
                    "description": description,
                    "dynamic_description": dynamic_description,
                }
            },
        )


def update_mongo_hotels_document(product_id, description, dynamic_description):
    if APPLY:
        mydb.hotels.find_one_and_update(
            {"_id": product_id},
            {
                "$set": {
                    "description": description,
                    "dynamic_description": dynamic_description,
                }
            },
        )


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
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
    collection_vrs = mydb["vacation_rentals"]
    collection_hotels = mydb["hotels"]
    mysqldb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mycursor = mysqldb.cursor()
    for document in collection_hotels.find(
        {"import_source_id": "42", "description": "", "dynamic_description": ""}
    ):

        product_id = document["_id"]

        mycursor.execute(
            "SELECT description, dynamic_description FROM fc_product where id = "
            + str(product_id)
            + ";"
        )
        results = mycursor.fetchall()

        description = str(results[0][0])
        dynamic_description = str(results[0][1])

        if (
            description == "None"
            or description == "nan"
            or description == "none"
            or description == ""
        ):
            description = ""

        if (
            dynamic_description == "None"
            or dynamic_description == "nan"
            or dynamic_description == "none"
            or dynamic_description == ""
        ):
            dynamic_description = ""

        LOGGER.info(product_id)
        LOGGER.info("%s %s", description, dynamic_description)
        update_mongo_hotels_document(product_id, description, dynamic_description)
    for document in collection_vrs.find(
        {"import_source_id": "42", "description": "", "dynamic_description": ""}
    ):

        product_id = document["_id"]

        mycursor.execute(
            "SELECT description, dynamic_description FROM fc_product where id = "
            + str(product_id)
            + ";"
        )
        results = mycursor.fetchall()

        description = str(results[0][0])
        dynamic_description = str(results[0][1])

        if (
            description == "None"
            or description == "nan"
            or description == "none"
            or description == ""
        ):
            description = ""

        if (
            dynamic_description == "None"
            or dynamic_description == "nan"
            or dynamic_description == "none"
            or dynamic_description == ""
        ):
            dynamic_description = ""

        LOGGER.info(product_id)
        LOGGER.info("%s %s", description, dynamic_description)
        update_mongo_vrs_document(product_id, description, dynamic_description)
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
