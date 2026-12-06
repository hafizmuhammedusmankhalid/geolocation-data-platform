"""Build the top-hotel and top-rental city lists in MongoDB.

Takes its input from ``cities.csv``.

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

LOGGER = logging.getLogger("build-top-city-lists")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("cities.csv"),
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
    collection_hotels = mydb["hotels"]
    collection_top_hotels = mydb["top_hotels"]
    df = pd.read_csv(args.input, encoding="utf-8")
    import_source_ids = ["29", "31", "33", "34", "35"]
    for index, row in df.iterrows():
        m_city = str(row["m_city"])
        m_state = str(row["m_state"])
        m_country = str(row["m_country"])
        query = {
            "m_city": m_city,
            "m_state": m_state,
            "m_country": m_country,
            "tagging_flag": 1,
            "import_source_id": {"$in": import_source_ids},
        }
        LOGGER.info(query)
        flag = 0
        for document in (
            collection_hotels.find(query)
            .sort([("grs_new", -1), ("star_rating", -1)])
            .limit(50)
        ):
            try:
                flag = 1
                LOGGER.info(document)
                if APPLY:
                    collection_top_hotels.insert_one(document)
            except Exception:
                LOGGER.exception("skipping record after an unexpected error")
                continue
        if flag == 1:
            continue
        else:
            query = {
                "m_city": m_city,
                "m_state": m_state,
                "m_country": m_country,
                "import_source_id": {"$in": import_source_ids},
            }
            for document in (
                collection_hotels.find(query)
                .sort([("grs_new", -1), ("star_rating", -1)])
                .limit(50)
            ):
                try:
                    flag = 1
                    LOGGER.info(document)
                    if APPLY:
                        collection_top_hotels.insert_one(document)
                except Exception:
                    LOGGER.exception("skipping record after an unexpected error")
                    continue
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
