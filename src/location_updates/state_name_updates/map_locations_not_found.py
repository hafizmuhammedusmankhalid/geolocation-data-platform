"""Split a supplier's locations into mapped, needs-review and not-found.

Takes its input from ``traveloka_mapped_properties.csv``.

Configuration comes from the environment: ``MONGO_URI``. See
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

import pandas as pd
import pymongo

LOGGER = logging.getLogger("map-locations-not-found")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("traveloka_mapped_properties.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--supplier-f-mapped-properties",
        type=Path,
        default=Path("supplier_f_mapped_properties.csv"),
        help="output CSV: supplier f mapped properties (default: %(default)s)",
    )
    parser.add_argument(
        "--supplier-f-mapped-properties-review",
        type=Path,
        default=Path("supplier_f_mapped_properties_review.csv"),
        help="output CSV: supplier f mapped properties review (default: %(default)s)",
    )
    parser.add_argument(
        "--supplier-f-not-found-properties",
        type=Path,
        default=Path("supplier_f_not_found_properties.csv"),
        help="output CSV: supplier f not found properties (default: %(default)s)",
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

    # Load the CSV data
    df = pd.read_csv(args.input, encoding="utf-8")
    # Connect to MongoDB
    myclient = pymongo.MongoClient(os.environ["MONGO_URI"])
    mydb = myclient["integeration_config"]
    collection = mydb["platform_normalize_location"]
    # CSV headers
    headers = [
        "id",
        "m_city",
        "m_state",
        "m_country",
        "city",
        "state",
        "country",
        "lat",
        "long",
        "m_new_city",
        "m_new_state",
        "m_new_country",
        "matched_state",
    ]
    # Create the output files with headers
    with (
        open(
            args.supplier_f_mapped_properties, "w", encoding="utf-8", newline=""
        ) as mapped_file,
        open(
            args.supplier_f_mapped_properties_review, "w", encoding="utf-8", newline=""
        ) as review_file,
        open(
            args.supplier_f_not_found_properties, "w", encoding="utf-8", newline=""
        ) as not_found_file,
    ):

        mapped_writer = csv.writer(mapped_file)
        review_writer = csv.writer(review_file)
        not_found_writer = csv.writer(not_found_file)

        # Write headers
        mapped_writer.writerow(headers)
        review_writer.writerow(headers)
        not_found_writer.writerow(headers)

        # Iterate over the rows in the CSV
        for index, row in df.iterrows():
            # Use the *mapped* values for matching
            city = str(row["m_new_city"]).strip()
            country = str(row["m_new_country"]).strip()

            # ? Correct MongoDB query with "city" and "country" field names
            query = {"m_city": city, "m_country": country}
            matched_documents = list(collection.find(query))
            LOGGER.info(matched_documents)

            # Base data to write to CSV
            base_data = [
                row["id"],
                row["m_city"],
                row["m_state"],
                row["m_country"],
                row["city"],
                row["state"],
                row["country"],
                row["lat"],
                row["long"],
                row["m_new_city"],
                row["m_new_state"],
                row["m_new_country"],
            ]

            # Output logic
            if len(matched_documents) == 0:
                not_found_writer.writerow(base_data + ["Not Found"])
            elif len(matched_documents) == 1:
                matched_state = matched_documents[0].get("m_state", "Unknown")
                mapped_writer.writerow(base_data + [matched_state])
            else:
                matched_states = "; ".join(
                    [doc.get("m_state", "Unknown") for doc in matched_documents]
                )
                review_writer.writerow(base_data + [matched_states])

    return 0


if __name__ == "__main__":
    sys.exit(main())
