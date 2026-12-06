"""Split a CSV of addresses into duplicates and uniques.

Normalises each address first -- repeated comma-separated parts are
collapsed, so "Rome, Rome, Italy" and "Rome, Italy" match -- then
writes the duplicates and the uniques to separate CSVs, streaming a
row at a time so a large export does not have to fit in memory.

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

LOGGER = logging.getLogger("find-duplicate-addresses")

# === CONFIG ===
ID_COLUMN = "id"
ADDRESS_COLUMN = "combined_address"


# === CLEAN FUNCTION ===
def clean_address(addr):
    if pd.isna(addr):
        return ""
    parts = [p.strip() for p in addr.split(",") if p.strip()]
    cleaned_parts = []
    for p in parts:
        if not cleaned_parts or cleaned_parts[-1].lower() != p.lower():
            cleaned_parts.append(p)
    return ", ".join(cleaned_parts)


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data_available_addresses_records.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--duplicates",
        type=Path,
        default=Path("duplicates.csv"),
        help="output CSV: the duplicate addresses (default: %(default)s)",
    )
    parser.add_argument(
        "--not-duplicates",
        type=Path,
        default=Path("not_duplicates.csv"),
        help="output CSV: the unique addresses (default: %(default)s)",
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

    # === INIT OUTPUT FILES ===
    for file in [args.duplicates, args.not_duplicates]:
        if os.path.exists(file):
            os.remove(file)
    # Write headers first
    pd.DataFrame(columns=[ID_COLUMN, "combined_address"]).to_csv(
        args.duplicates, index=False, encoding="utf-8"
    )
    pd.DataFrame(columns=[ID_COLUMN, "combined_address"]).to_csv(
        args.not_duplicates, index=False, encoding="utf-8"
    )
    # === PROCESS DATA ROW-BY-ROW ===
    # Use encoding='utf-8' with fallback to 'latin1' for safety
    try:
        total_rows = sum(1 for _ in open(args.input, encoding="utf-8")) - 1
        df_iter = pd.read_csv(args.input, chunksize=1, encoding="utf-8")
    except UnicodeDecodeError:
        LOGGER.info("UTF-8 decoding failed; retrying with latin-1")
        total_rows = sum(1 for _ in open(args.input, encoding="latin1")) - 1
        df_iter = pd.read_csv(args.input, chunksize=1, encoding="latin1")
    seen_addresses = {}
    processed = 0
    for chunk in df_iter:
        row = chunk.iloc[0]
        addr = str(row[ADDRESS_COLUMN])
        cleaned = clean_address(addr)
        row_id = row[ID_COLUMN]

        if cleaned.lower() in seen_addresses:
            # Duplicate found
            pd.DataFrame(
                [[row_id, cleaned]], columns=[ID_COLUMN, "combined_address"]
            ).to_csv(
                args.duplicates, mode="a", header=False, index=False, encoding="utf-8"
            )
        else:
            # Unique for now
            seen_addresses[cleaned.lower()] = row_id
            pd.DataFrame(
                [[row_id, cleaned]], columns=[ID_COLUMN, "combined_address"]
            ).to_csv(
                args.not_duplicates,
                mode="a",
                header=False,
                index=False,
                encoding="utf-8",
            )

        processed += 1
        if processed % 100 == 0 or processed == total_rows:
            LOGGER.info("Progress: %s/%s rows processed...", processed, total_rows)
    LOGGER.info("Done: duplicates and unique records saved incrementally")

    return 0


if __name__ == "__main__":
    sys.exit(main())
