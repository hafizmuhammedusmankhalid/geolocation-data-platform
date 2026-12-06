"""Fix huge distance.

Takes its input from ``hotels_ids.csv``.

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
from unidecode import unidecode

LOGGER = logging.getLogger("fix-huge-distance")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


# --------------------------
# Helper functions
# --------------------------
def fix_tag(tag_data):
    for obj in tag_data:
        if "landmark_priority" in obj:
            try:
                obj["landmark_name_priority"] = obj.pop("landmark_priority")
            except KeyError:
                obj["landmark_name_priority"] = obj.pop("landmark_name_piority")
    return tag_data


def modify_connectivity_tags(connectivity_tags):
    seen_connectivity_names = set()
    unique_tags = []

    for tag in connectivity_tags:
        if "airport_name" in tag:
            tag["connectivity_name"] = tag.pop("airport_name")
            try:
                tag["connectivity_name_priority"] = tag.pop("airport_name_piority")
            except KeyError:
                tag["connectivity_name_priority"] = tag.pop("airport_priority")
            tag["distance_from_connectivity"] = tag.pop("distance_from_airport")
            tag["walktime_distance_from_connectivity"] = tag.pop(
                "walktime_distance_from_airport"
            )
        elif "station_name" in tag:
            tag["connectivity_name"] = tag.pop("station_name")
            try:
                tag["connectivity_name_priority"] = tag.pop("station_name_piority")
            except KeyError:
                tag["connectivity_name_priority"] = tag.pop("station_priority")
            tag["distance_from_connectivity"] = tag.pop("distance_from_station")
            tag["walktime_distance_from_connectivity"] = tag.pop(
                "walktime_distance_from_station"
            )

        normalized_name = unidecode(tag["connectivity_name"]).lower().replace(" ", "")
        if normalized_name not in seen_connectivity_names:
            seen_connectivity_names.add(normalized_name)
            unique_tags.append(tag)

    return unique_tags


def filter_by_distance(tag_list, distance_field, max_distance):
    if not isinstance(tag_list, list) or len(tag_list) == 0:
        return []
    return [
        item
        for item in tag_list
        if distance_field in item and item[distance_field] <= max_distance
    ]


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("hotels_ids.csv"),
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

    # --------------------------
    # Read CSV
    # --------------------------
    df = pd.read_csv(args.input, encoding="utf-8")
    # --------------------------
    # MongoDB connection
    # --------------------------
    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    my_mongo_db = myclient["travelplatform"]
    collection_vrs = my_mongo_db["vacation_rentals"]
    collection_hotels = my_mongo_db["hotels"]
    # --------------------------
    # Iterate through CSV IDs
    # --------------------------
    for index, row in df.iterrows():
        try:
            product_id = int(row["_id"])
        except Exception:
            LOGGER.exception("skipping record after an unexpected error")
            continue

        # Try VRS first
        doc = collection_vrs.find_one({"_id": product_id})
        collection_found = collection_vrs

        # Try Hotels next
        if not doc:
            doc = collection_hotels.find_one({"_id": product_id})
            collection_found = collection_hotels

        if not doc:
            LOGGER.info("ID not found: %s", product_id)
            continue

        # --------------------------
        # MAIN TAG VARIABLES
        # --------------------------
        airport_tag = doc.get("airport_tag", [])
        station_tag = doc.get("station_tag", [])
        landmark_tag = doc.get("landmark_tag", [])
        shopping_tag = doc.get("shopping_tag", [])
        food_tag = doc.get("food_tag", [])
        parks_tag = doc.get("parks_tag", [])

        # --------------------------
        # FILTER BY DISTANCE
        # --------------------------
        station_tag = filter_by_distance(station_tag, "distance_from_station", 10)
        landmark_tag = filter_by_distance(landmark_tag, "distance_from_landmark", 20)
        shopping_tag = filter_by_distance(shopping_tag, "distance_from_landmark", 5)
        food_tag = filter_by_distance(food_tag, "distance_from_landmark", 5)
        parks_tag = filter_by_distance(parks_tag, "distance_from_landmark", 5)

        # --------------------------
        # PRE-GENERATED FILTERS
        # --------------------------
        pre_generated_filters = doc.get("pre_generated_filters", {})

        # Update only the fields you want, keep the rest intact
        pre_generated_filters["connectivity_tags"] = modify_connectivity_tags(
            airport_tag[:3] + station_tag[:2]
        )
        pre_generated_filters["landmark_tags"] = fix_tag(landmark_tag)
        pre_generated_filters["shopping_tags"] = fix_tag(shopping_tag)
        pre_generated_filters["food_tag"] = fix_tag(food_tag)
        pre_generated_filters["parks_tag"] = fix_tag(parks_tag)

        # --------------------------
        # UPDATE DOCUMENT IN MONGO
        # --------------------------
        if APPLY:
            collection_found.update_one(
                {"_id": product_id},
                {
                    "$set": {
                        "station_tag": station_tag,
                        "landmark_tag": landmark_tag,
                        "shopping_tag": shopping_tag,
                        "food_tag": food_tag,
                        "parks_tag": parks_tag,
                        "pre_generated_filters": pre_generated_filters,
                    }
                },
            )

        LOGGER.info("Updated ID: %s", product_id)

    return 0


if __name__ == "__main__":
    sys.exit(main())
