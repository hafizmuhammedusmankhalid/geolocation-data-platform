"""Geocode each address through the Mapbox API.

Calls an HTTP API.

Configuration comes from the environment: ``API_URL``. See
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

import requests

LOGGER = logging.getLogger("geocode-addresses-with-mapbox")

IMPORT_SOURCE_ID = 31


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("supplier_f_not_found_total.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("supplier_f_mapped_with_location.csv"),
        help="CSV this writes to (default: %(default)s)",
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

    # API and file setup
    API_URL = os.environ["API_URL"]
    # Ensure output file exists and has headers
    with open(args.input, newline="", encoding="utf-8") as infile:
        reader = csv.DictReader(infile)
        input_headers = reader.fieldnames + ["m_city", "m_state", "m_country"]
    if not os.path.exists(args.output):
        with open(args.output, "w", newline="", encoding="utf-8") as outfile:
            writer = csv.DictWriter(outfile, fieldnames=input_headers)
            writer.writeheader()
    # Read and process input file row by row
    with open(args.input, newline="", encoding="utf-8") as infile:
        reader = csv.DictReader(infile)
        for row in reader:
            source_product_id = row["id"]
            latitude = float(row["lat"])
            longitude = float(row["long"])

            payload = {
                "source_product_id": source_product_id,
                "import_source_id": IMPORT_SOURCE_ID,
                "latitude": latitude,
                "longitude": longitude,
            }

            try:
                LOGGER.info(payload)
                response = requests.post(API_URL, json=payload)
                response_data = response.json()

                mapped_data = response_data.get("data", {})
                row["m_city"] = mapped_data.get("m_city", "")
                row["m_state"] = mapped_data.get("m_state", "")
                row["m_country"] = mapped_data.get("m_country", "")
            except Exception as e:
                LOGGER.info("Error for ID %s: %s", source_product_id, e)
                row["m_city"] = ""
                row["m_state"] = ""
                row["m_country"] = ""

            # Append result to the output file
            with open(args.output, "a", newline="", encoding="utf-8") as outfile:
                writer = csv.DictWriter(outfile, fieldnames=input_headers)
                writer.writerow(row)

            LOGGER.info("Processed ID %s", source_product_id)
    LOGGER.info("\nProcessing complete. Output saved in %s", args.output)

    return 0


if __name__ == "__main__":
    sys.exit(main())
