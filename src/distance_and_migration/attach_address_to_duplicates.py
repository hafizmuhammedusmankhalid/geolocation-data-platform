"""Attach each duplicate group's address to its representative record.

Reads the duplicate groups, takes the first id in each group's
``found_ids`` list, and looks up that id's combined address. Groups
whose first id has no address are skipped.

Takes its input from ``address_details_found_in_duplicates.csv``,
``data_available_addresses_records.csv``. Writes its results to
``found_duplicates_with_combined_address.csv``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import ast
import logging
import sys
from pathlib import Path

import pandas as pd

LOGGER = logging.getLogger("attach-address-to-duplicates")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("address_details_found_in_duplicates.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--data-available-addresses-records",
        type=Path,
        default=Path("data_available_addresses_records.csv"),
        help="input CSV: data available addresses records (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("found_duplicates_with_combined_address.csv"),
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

    # ==== READ FILES ====
    found_duplicates_df = pd.read_csv(args.input, usecols=["id", "found_ids"])
    available_addresses_df = pd.read_csv(
        args.data_available_addresses_records, usecols=["id", "combined_address"]
    )
    # Create dictionary for fast lookup
    address_lookup = dict(
        zip(available_addresses_df["id"], available_addresses_df["combined_address"])
    )
    output_rows = []
    LOGGER.info("Total records in found duplicates: %s", len(found_duplicates_df))
    for idx, row in found_duplicates_df.iterrows():
        try:
            main_id = row["id"]
            found_ids_str = row["found_ids"]

            # Safely convert string like "[123, 456]" to Python list
            found_ids = (
                ast.literal_eval(found_ids_str)
                if isinstance(found_ids_str, str)
                else []
            )

            if not found_ids:
                continue

            first_id = found_ids[0]

            combined_address = address_lookup.get(first_id, None)

            if combined_address:
                output_rows.append(
                    {"id": main_id, "combined_address": combined_address}
                )

        except Exception as e:
            LOGGER.info("Error at row %s: %s", idx + 1, e)
            continue

        # Optional progress display
        if (idx + 1) % 100 == 0 or (idx + 1) == len(found_duplicates_df):
            percent = round(((idx + 1) / len(found_duplicates_df)) * 100, 2)
            LOGGER.info(
                "Processed %s/%s (%s%)", idx + 1, len(found_duplicates_df), percent
            )
    # ==== SAVE OUTPUT ====
    output_df = pd.DataFrame(output_rows)
    output_df.to_csv(args.output, index=False)
    LOGGER.info("\n Completed successfully!")
    LOGGER.info("Saved as: found_duplicates_with_combined_address.csv")

    return 0


if __name__ == "__main__":
    sys.exit(main())
