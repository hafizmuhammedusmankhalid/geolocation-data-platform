"""Report which products have a complete postal address.

Builds a combined address from street, city, state, country and the
zip code extracted from ``display_address``, for every row of
``fc_product``, and writes two CSVs: the rows where every component
is present, and the rows where one is missing. It reads only -- the
original name said "update", which it never did.

Reads from the ``fc_product`` table in MySQL.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import re
import sys
import time
from pathlib import Path

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("report-address-completeness")

# ==== CONFIG ====
BATCH_SIZE = 10000


# ==== ZIP EXTRACTOR ====
def extract_zip(address: str) -> str:
    """Extract ZIP/postal code (numeric pattern) from an address string."""
    if not address:
        return ""
    match = re.search(r"\b\d{3,5}(?:\s?\d{2,3})?\b", address)
    return match.group(0).strip() if match else ""


# ==== PROGRESS BAR ====
def show_progress(current, total, prefix="Progress", length=40):
    percent = current / total
    filled = int(length * percent)
    bar = "¦" * filled + "-" * (length - filled)
    sys.stdout.write(f"\r{prefix}: |{bar}| {percent*100:6.2f}% ({current:,}/{total:,})")
    sys.stdout.flush()


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-available-addresses-records",
        type=Path,
        default=Path("data_available_addresses_records.csv"),
        help="output CSV: data available addresses records (default: %(default)s)",
    )
    parser.add_argument(
        "--data-missing-addresses-records",
        type=Path,
        default=Path("data_missing_addresses_records.csv"),
        help="output CSV: data missing addresses records (default: %(default)s)",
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

    # ==== DB CONNECTION ====
    try:
        mydb = mysql.connector.connect(
            host=os.environ["MYSQL_HOST"],
            user=os.environ["MYSQL_USER"],
            password=os.environ["MYSQL_PASSWORD"],
            database=os.environ["MYSQL_DATABASE"],
        )
        LOGGER.info("Database connected successfully.\n")
    except Exception:
        LOGGER.exception("Database connection failed")
        sys.exit()
    cursor = mydb.cursor(dictionary=True)
    # ==== GET TOTAL ROW COUNT ====
    cursor.execute("SELECT COUNT(*) AS total FROM fc_product;")
    total_rows = cursor.fetchone()["total"]
    LOGGER.info("Total rows to process: %s\n", total_rows)
    # ==== FILE SETUP ====
    available_file = args.data_available_addresses_records
    missing_file = args.data_missing_addresses_records
    for file in [available_file, missing_file]:
        if os.path.exists(file):
            os.remove(file)
    offset = 0
    total_available = 0
    total_missing = 0
    batch_num = 1
    start_time = time.time()
    # ==== MAIN LOOP ====
    while True:
        query = f"""
            SELECT id, street, m_city, m_state, m_country, display_address
            FROM fc_product
            LIMIT {BATCH_SIZE} OFFSET {offset};
        """
        cursor.execute(query)
        rows = cursor.fetchall()
        if not rows:
            break  # no more rows

        available_records = []
        missing_records = []

        for row in rows:
            try:
                zip_code = extract_zip(row.get("display_address", ""))
                parts = [
                    row.get("street", ""),
                    row.get("m_city", ""),
                    row.get("m_state", ""),
                    row.get("m_country", ""),
                    zip_code,
                ]

                if any(not p or p.strip() == "" for p in parts[:-1]):  # exclude ZIP
                    missing_records.append(
                        {
                            "id": row.get("id"),
                            "display_address": row.get("display_address"),
                            "combined_address": ", ".join([p for p in parts if p]),
                        }
                    )
                else:
                    full_address = ", ".join([p for p in parts if p])
                    available_records.append(
                        {
                            "id": row.get("id"),
                            "display_address": row.get("display_address"),
                            "combined_address": full_address,
                        }
                    )
            except Exception as e:
                missing_records.append(
                    {
                        "id": row.get("id"),
                        "display_address": row.get("display_address"),
                        "error": str(e),
                    }
                )

        # Append batch results to CSVs
        if available_records:
            pd.DataFrame(available_records).to_csv(
                available_file,
                mode="a",
                header=not os.path.exists(available_file),
                index=False,
            )
            total_available += len(available_records)

        if missing_records:
            pd.DataFrame(missing_records).to_csv(
                missing_file,
                mode="a",
                header=not os.path.exists(missing_file),
                index=False,
            )
            total_missing += len(missing_records)

        offset += BATCH_SIZE
        show_progress(min(offset, total_rows), total_rows, prefix="Processing")

        batch_num += 1
    cursor.close()
    mydb.close()
    # ==== DONE ====
    end_time = time.time()
    elapsed = end_time - start_time
    LOGGER.info("Processing complete in %s minutes.", elapsed / 60)
    LOGGER.info("Available records: %s", total_available)
    LOGGER.info("Missing records: %s", total_missing)
    LOGGER.info("Files saved:\n- %s\n- %s", available_file, missing_file)

    return 0


if __name__ == "__main__":
    sys.exit(main())
