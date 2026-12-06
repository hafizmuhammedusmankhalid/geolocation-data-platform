"""Count the distinct property keys of each main property type.

Takes its input from ``FE Usable Format - Stay.csv``.

Configuration comes from the environment: ``MONGO_URI``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import json
import logging
import os
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd
import pymongo

LOGGER = logging.getLogger("count-property-keys-by-type")


# Function to get stats without aggregation
def get_stats_loop(collection, query):
    type_to_keys = defaultdict(set)  # main_property_type ? set of property_key
    for doc in collection.find(query, {"property_key": 1, "main_property_type": 1}):
        property_key = doc.get("property_key")
        main_type = doc.get("main_property_type")
        if property_key and main_type:
            type_to_keys[main_type].add(property_key)
    # Convert sets to counts
    return {ptype: len(keys) for ptype, keys in type_to_keys.items()}


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("FE Usable Format - Stay.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--final-sheet-with-stats",
        type=Path,
        default=Path("final_sheet_with_stats.csv"),
        help="input CSV: final sheet with stats (default: %(default)s)",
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

    # MongoDB connection
    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mydb = myclient["travelplatform"]
    collection_vrs = mydb["vacation_rentals"]
    collection_hotels = mydb["hotels"]
    # Load CSV
    df = pd.read_csv(args.input, encoding="utf-8")
    # Output file
    output_file = args.final_sheet_with_stats
    # If output exists, resume progress
    if os.path.exists(output_file):
        df_out = pd.read_csv(output_file, encoding="utf-8")
    else:
        df_out = df.copy()
        df_out["hotels_stats"] = None
        df_out["vrs_stats"] = None
    # Process row-by-row and save after each row
    for index, row in df_out.iterrows():
        if pd.notna(row["hotels_stats"]) and pd.notna(row["vrs_stats"]):
            continue  # Skip already processed rows

        m_city = row["City"]
        m_state = row["State"]
        m_country = row["Country"]
        location_type = row["Type"]

        if location_type == "City":
            query = {"m_city": m_city, "m_state": m_state, "m_country": m_country}
        elif location_type == "State":
            query = {"m_state": m_state, "m_country": m_country}
        elif location_type == "Country":
            query = {"m_country": m_country}
        else:
            continue

        hotels_stats = get_stats_loop(collection_hotels, query)
        vrs_stats = get_stats_loop(collection_vrs, query)

        df_out.at[index, "hotels_stats"] = json.dumps(hotels_stats, ensure_ascii=False)
        df_out.at[index, "vrs_stats"] = json.dumps(vrs_stats, ensure_ascii=False)

        df_out.to_csv(output_file, index=False, encoding="utf-8")
        LOGGER.info(
            f"Saved row {index + 1}/{len(df_out)} - Hotels: {hotels_stats} | VRS:"
            f" {vrs_stats}"
        )
    LOGGER.info("Processing complete")

    return 0


if __name__ == "__main__":
    sys.exit(main())
