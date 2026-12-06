"""Update cities.

Takes its input from ``distance_2.csv``.

This script changes data: it writes documents in MongoDB. Pass
``--apply`` to make the changes; without it the script reads, reports
what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_URI``. See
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

import pandas as pd
import pymongo

LOGGER = logging.getLogger("update-cities")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("distance_2.csv"),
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

    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mydb = myclient["travelplatform"]
    dblist = myclient.list_database_names()
    if "travelplatform" in dblist:
        LOGGER.info("The database exists.")
    collection = mydb["production_cities"]
    df = pd.read_csv(args.input, encoding="utf-8")
    doc_count = 61858
    for index, row in df.iterrows():
        row_type = str(row["a_lat"])

        if row_type == "nan":
            m_city = str(row["m_city"])
            m_state = str(row["m_state"])
            m_country = str(row["m_country"])
            count = int(row["count"])
            latitude = float(row["latitude"])
            longitude = float(row["longitude"])
            viewport_bound = str(row["bounds"])
            alat = str(row["a_lat"])
            along = str(row["a_long"])
            blat = str(row["b_lat"])
            blong = str(row["b_long"])
            coordinates = []
            coordinates.append(longitude)
            coordinates.append(latitude)
            radius_query = {"type": "Point", "coordinates": coordinates}
            data = {
                "_id": doc_count,
                "city": m_city,
                "state": m_state,
                "country": m_country,
                "latitude": latitude,
                "longitude": longitude,
                "properties_count": count,
                "viewport_bound": viewport_bound,
                "a_lat": alat,
                "a_long": along,
                "b_long": blong,
                "b_lat": blat,
                "location": radius_query,
                "mappings": [],
            }

        else:
            m_city = str(row["m_city"])
            m_state = str(row["m_state"])
            m_country = str(row["m_country"])
            count = int(row["count"])
            latitude = float(row["latitude"])
            longitude = float(row["longitude"])
            viewport_bound = str(row["bounds"])
            alat = float(row["a_lat"])
            along = float(row["a_long"])
            blat = float(row["b_lat"])
            blong = float(row["b_long"])
            coordinates = []
            coordinates.append(longitude)
            coordinates.append(latitude)
            radius_query = {"type": "Point", "coordinates": coordinates}
            data = {
                "_id": doc_count,
                "city": m_city,
                "state": m_state,
                "country": m_country,
                "latitude": latitude,
                "longitude": longitude,
                "properties_count": count,
                "viewport_bound": viewport_bound,
                "a_lat": alat,
                "a_long": along,
                "b_long": blong,
                "b_lat": blat,
                "location": radius_query,
                "mappings": [],
            }

        if APPLY:
            collection.insert_one(data)
        doc_count += 1
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
