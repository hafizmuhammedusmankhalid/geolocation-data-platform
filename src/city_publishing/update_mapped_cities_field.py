"""Update mapped cities field.

Writes to the ``production_cities`` collection in MongoDB. Takes its
input from ``mapped_city.csv``.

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

LOGGER = logging.getLogger("update-mapped-cities-field")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def update_mongo_document(doc_id, mappings):
    if APPLY:
        mydb.production_cities.find_one_and_update(
            {"_id": doc_id},
            {
                "$set": {
                    "mappings": mappings,
                }
            },
        )


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("mapped_city.csv"),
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
    global mydb

    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mydb = myclient["travelplatform"]
    dblist = myclient.list_database_names()
    if "travelplatform" in dblist:
        LOGGER.info("The database exists.")
    collection_production_cities = mydb["production_cities"]
    df = pd.read_csv(args.input, encoding="utf-8")
    for index, row in df.iterrows():

        m_city = str(row["prod_m_city"])
        m_state = str(row["prod_m_state"])
        m_country = str(row["prod_m_country"])
        mapped_state = str(row["m_state"])
        if mapped_state == "Nan":
            mapped_state = ""
        dic = {
            "mapped_city": str(row["m_city"]),
            "mapped_state": mapped_state,
            "mapped_counry": str(row["m_country"]),
            "mapped_latitude": float(row["latitude"]),
            "mapped_longitude": float(row["longitude"]),
            "mapped_count": int(0),
        }

        try:
            for document in collection_production_cities.find(
                {"city": m_city, "state": m_state, "country": m_country}
            ):
                doc_id = document["_id"]
                mappings = document["mappings"]
                mappings.append(dic)
            LOGGER.info(mappings)
            update_mongo_document(doc_id, mappings)
        except Exception:
            LOGGER.exception("skipping record after an unexpected error")
            continue
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
