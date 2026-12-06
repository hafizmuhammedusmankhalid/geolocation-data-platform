"""Migrate poor rated listings.

Takes its input from ``hotels.csv``.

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

LOGGER = logging.getLogger("migrate-poor-rated-listings")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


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
    collection_poor_listings = mydb["grs_adjective_poor_listings"]
    df = pd.read_csv(args.input, encoding="utf-8")
    for index, row in df.iterrows():
        product_id = int(row["_id"])
        for document in collection_hotels.find({"_id": product_id}):
            if APPLY:
                collection_poor_listings.insert_one(document)
    LOGGER.info("Script Completed !!!")

    return 0


if __name__ == "__main__":
    sys.exit(main())
