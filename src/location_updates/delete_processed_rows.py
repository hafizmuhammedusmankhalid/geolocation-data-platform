"""Delete processed rows.

Takes its input from ``hotels.csv``. Writes its results to
``hotels_cleaned.csv``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

LOGGER = logging.getLogger("delete-processed-rows")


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
        "--output",
        type=Path,
        default=Path("hotels_cleaned.csv"),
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

    # Load the CSV file
    df = pd.read_csv(args.input)
    # Find the index of the row containing 9337051
    target_value = 9337051
    target_index = df.apply(lambda row: target_value in row.values, axis=1)
    # Get the index position
    if target_index.any():
        first_match_idx = target_index.idxmax()
        # Drop all rows before and including the matched row
        df_cleaned = df.iloc[first_match_idx + 1 :]

        # Save to a new CSV file
        df_cleaned.to_csv(args.output, index=False)
        LOGGER.info("Rows before and including 9337051 have been removed.")
    else:
        LOGGER.info("Value 9337051 not found in the CSV.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
