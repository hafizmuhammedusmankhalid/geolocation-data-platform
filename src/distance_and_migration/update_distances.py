"""Update distances.

Reads from the ``fc_product`` table in MySQL. Writes to the ``hotels``,
``vacation_rentals`` collections in MongoDB. Takes its input from
``data_export_cities.csv``.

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
from pathlib import Path

import haversine as hs
import mysql.connector
import pandas as pd
import pymongo

LOGGER = logging.getLogger("update-distances")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def update_mongo_vrs_document(id, distance):
    if APPLY:
        my_mongo_db.vacation_rentals.find_one_and_update(
            {"_id": id},
            {
                "$set": {
                    "distance": distance,
                }
            },
        )


def update_mongo_hotels_document(id, distance):
    if APPLY:
        my_mongo_db.hotels.find_one_and_update(
            {"_id": id},
            {
                "$set": {
                    "distance": distance,
                }
            },
        )


def get_distance_from_search_location(
    hotels_latitude, hotels_longitude, city_latitude, city_longitude
):
    """
    Calculate Distance Between Two Coordinates
    args:
        Lat Long of city and response of that city which need to be compared with
    return:
        Distance in minutes
    """
    loc1 = (float(hotels_latitude), float(hotels_longitude))
    loc2 = (float(city_latitude), float(city_longitude))
    distance_in_km = hs.haversine(loc1, loc2)
    return distance_in_km


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data_export_cities.csv"),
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

    # Declared global because the functions above read these names.
    global my_mongo_db

    mydb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    mycursor = mydb.cursor()
    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    my_mongo_db = myclient["travelplatform"]
    dblist = myclient.list_database_names()
    if "travelplatform" in dblist:
        LOGGER.info("The database exists.")
    df = pd.read_csv(args.input, encoding="utf-8")
    for index, row in df.iterrows():

        m_city = str(row["m_city"])
        m_state = str(row["m_state"])
        m_country = str(row["m_country"])

        mycursor.execute(
            "SELECT id, lat, `long` FROM fc_product WHERE m_city= "
            + '"'
            + m_city
            + '"'
            + " and m_state= "
            + '"'
            + m_state
            + '"'
            + " and m_country = "
            + '"'
            + m_country
            + '"'
            + ";"
        )
        results = mycursor.fetchall()
        LOGGER.info(results)
        for iterate in results:
            try:
                LOGGER.info(iterate)
                id = int(iterate[0])
                hotels_latitude = float(iterate[1])
                hotels_longitude = float(iterate[2])
                LOGGER.info("%s %s %s", id, hotels_latitude, hotels_longitude)
                city_latitude = float(row["latitude"])
                city_longitude = float(row["longitude"])
                LOGGER.info(
                    "%s %s %s %s %s",
                    id,
                    hotels_latitude,
                    hotels_longitude,
                    city_latitude,
                    city_longitude,
                )
                distance = get_distance_from_search_location(
                    hotels_latitude, hotels_longitude, city_latitude, city_longitude
                )
                LOGGER.info(distance)

                if distance == 0.0 or distance == 0:
                    distance = 0.1

                query = (
                    "UPDATE fc_product SET distance = "
                    + str(distance)
                    + " WHERE id = "
                    + str(id)
                    + ";"
                )
                LOGGER.info(query)
                if APPLY:
                    mycursor.execute(query)
                mydb.commit()

                update_mongo_vrs_document(id, distance)
                update_mongo_hotels_document(id, distance)
            except Exception:
                LOGGER.exception("skipping record after an unexpected error")
                continue

    return 0


if __name__ == "__main__":
    sys.exit(main())
