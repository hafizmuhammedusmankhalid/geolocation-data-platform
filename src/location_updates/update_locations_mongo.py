"""Update locations in MongoDB.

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
from unidecode import unidecode

LOGGER = logging.getLogger("update-locations-mongo")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def update_mongo_vrs_document(
    product_id, m_city_title, m_state_title, m_country_title, status, property_key
):
    if APPLY:
        mydb.vacation_rentals.find_one_and_update(
            {"_id": product_id},
            {
                "$set": {
                    "m_city": m_city_title,
                    "m_state": m_state_title,
                    "m_country": m_country_title,
                    "status": status,
                }
            },
        )


def update_mongo_hotels_document(
    product_id, m_city_title, m_state_title, m_country_title, status, property_key
):
    if APPLY:
        mydb.hotels.find_one_and_update(
            {"_id": product_id},
            {
                "$set": {
                    "m_city": m_city_title,
                    "m_state": m_state_title,
                    "m_country": m_country_title,
                    "status": status,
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
    for document in collection_hotels.find({"m_country": "Jordan"}):

        product_id = document["_id"]

        mycursor.execute(
            "SELECT m_city, m_state, m_country, status, property_key FROM fc_product"
            " where id = " + str(product_id) + ";"
        )
        results = mycursor.fetchall()

        m_city = str(results[0][0])
        m_city = unidecode(m_city)
        m_state = str(results[0][1])
        m_state = unidecode(m_state)
        m_country = str(results[0][2])
        m_country = unidecode(m_country)
        status = str(results[0][3])
        property_key = str(results[0][4])

        if m_city == "None" or m_city == "nan" or m_city == "none" or m_city == "Nan":
            m_city = ""

        if (
            m_state == "None"
            or m_state == "nan"
            or m_state == "none"
            or m_state == "Nan"
        ):
            m_state = ""

        if (
            m_country == "None"
            or m_country == "nan"
            or m_country == "none"
            or m_country == "Nan"
        ):
            m_country = ""

        m_city_title = m_city.title()
        m_state_title = m_state.title()
        m_country_title = m_country.title()

        m_city = m_city.lower()
        m_city.replace(" ", "")

        m_state = m_state.lower()
        m_state.replace(" ", "")

        m_country = m_country.lower()
        m_country.replace(" ", "")

        LOGGER.info(product_id)
        LOGGER.info("%s %s %s %s", m_city_title, m_state_title, m_country_title, status)
        update_mongo_hotels_document(
            product_id,
            m_city_title,
            m_state_title,
            m_country_title,
            status,
            property_key,
        )
    for document in collection_vrs.find({"m_country": "Jordan"}):

        product_id = document["_id"]

        mycursor.execute(
            "SELECT m_city, m_state, m_country, status, property_key FROM fc_product"
            " where id = " + str(product_id) + ";"
        )
        results = mycursor.fetchall()

        m_city = str(results[0][0])
        m_city = unidecode(m_city)
        m_state = str(results[0][1])
        m_state = unidecode(m_state)
        m_country = str(results[0][2])
        m_country = unidecode(m_country)
        status = str(results[0][3])
        property_key = str(results[0][4])

        if m_city == "None" or m_city == "nan" or m_city == "none" or m_city == "Nan":
            m_city = ""

        if (
            m_state == "None"
            or m_state == "nan"
            or m_state == "none"
            or m_state == "Nan"
        ):
            m_state = ""

        if (
            m_country == "None"
            or m_country == "nan"
            or m_country == "none"
            or m_country == "Nan"
        ):
            m_country = ""

        m_city_title = m_city.title()
        m_state_title = m_state.title()
        m_country_title = m_country.title()

        LOGGER.info(product_id)
        LOGGER.info("%s %s %s %s", m_city_title, m_state_title, m_country_title, status)
        update_mongo_vrs_document(
            product_id,
            m_city_title,
            m_state_title,
            m_country_title,
            status,
            property_key,
        )
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
