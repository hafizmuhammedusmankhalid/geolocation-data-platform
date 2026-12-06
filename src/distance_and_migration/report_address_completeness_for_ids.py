"""Report address completeness for a supplied list of product ids.

The same check as ``report_address_completeness.py``, but driven
from a CSV of ids rather than scanning the whole table, and
stricter: a row with no zip code counts as incomplete here.

Takes its input from ``production_ids.csv``.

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
from pathlib import Path
from time import sleep

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("report-address-completeness-for-ids")


# ==== ZIP EXTRACTOR ====
def extract_zip(address: str) -> str:
    """Extract ZIP/postal code (numeric pattern) from an address string."""
    if not address:
        return ""
    match = re.search(r"\b\d{3,5}(?:\s?\d{2,3})?\b", address)
    return match.group(0).strip() if match else ""


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("production_ids.csv"),
        help="input CSV (default: %(default)s)",
    )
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

    # ==== READ IDS FROM CSV ====
    try:
        ids_df = pd.read_csv(args.input)
        id_list = ids_df.iloc[:, 0].dropna().astype(int).tolist()
        LOGGER.info("Total IDs loaded from CSV: %s", len(id_list))
    except Exception:
        LOGGER.exception("Failed to read production_ids.csv")
        exit()
    # ==== DB CONNECTION ====
    try:
        mydb = mysql.connector.connect(
            host=os.environ["MYSQL_HOST"],
            user=os.environ["MYSQL_USER"],
            password=os.environ["MYSQL_PASSWORD"],
            database=os.environ["MYSQL_DATABASE"],
        )
        LOGGER.info("Database connected successfully.")
    except Exception:
        LOGGER.exception("Database connection failed")
        exit()
    cursor = mydb.cursor(dictionary=True)
    # ==== OUTPUT FILE PATHS ====
    available_path = args.data_available_addresses_records
    missing_path = args.data_missing_addresses_records
    # Initialize empty CSVs with headers
    pd.DataFrame(columns=["id", "display_address", "combined_address"]).to_csv(
        available_path, index=False
    )
    pd.DataFrame(columns=["id", "display_address", "combined_address"]).to_csv(
        missing_path, index=False
    )
    # ==== PROCESS IN CHUNKS ====
    chunk_size = 1000
    total = len(id_list)
    processed = 0
    available_total = 0
    missing_total = 0
    for i in range(0, total, chunk_size):
        chunk = id_list[i : i + chunk_size]
        placeholders = ",".join(["%s"] * len(chunk))
        query = f"""
            SELECT id, street, m_city, m_state, m_country, display_address
            FROM fc_product
            WHERE id IN ({placeholders});
        """
        cursor.execute(query, chunk)
        rows = cursor.fetchall()

        available_records = []
        missing_records = []

        for row in rows:
            try:
                zip_code = extract_zip(row.get("display_address", "") or "")

                parts = {
                    "street": row.get("street", "").strip(),
                    "city": row.get("m_city", "").strip(),
                    "state": row.get("m_state", "").strip(),
                    "zip": zip_code.strip(),
                    "country": row.get("m_country", "").strip(),
                }

                combined_address = ", ".join([v for v in parts.values() if v])

                # Mark as missing if ANY field is missing OR ZIP is empty
                if (
                    not all(
                        [
                            parts["street"],
                            parts["city"],
                            parts["state"],
                            parts["country"],
                        ]
                    )
                ) or not parts["zip"]:
                    missing_records.append(
                        {
                            "id": row.get("id"),
                            "display_address": row.get("display_address"),
                            "combined_address": combined_address,
                        }
                    )
                else:
                    available_records.append(
                        {
                            "id": row.get("id"),
                            "display_address": row.get("display_address"),
                            "combined_address": combined_address,
                        }
                    )

            except Exception as e:
                missing_records.append(
                    {
                        "id": row.get("id"),
                        "display_address": row.get("display_address"),
                        "combined_address": f"Error: {e}",
                    }
                )

        # ==== SAVE RESULTS AFTER EACH CHUNK ====
        if available_records:
            pd.DataFrame(available_records).to_csv(
                available_path, mode="a", header=False, index=False
            )
            available_total += len(available_records)
        if missing_records:
            pd.DataFrame(missing_records).to_csv(
                missing_path, mode="a", header=False, index=False
            )
            missing_total += len(missing_records)

        processed += len(chunk)
        percent = (processed / total) * 100

        LOGGER.info(
            "Chunk %s processed: %s/%s (%s%)",
            i // chunk_size + 1,
            processed,
            total,
            percent,
        )
        LOGGER.info(
            "Available so far: %s | Missing so far: %s", available_total, missing_total
        )
        sleep(0.2)  # small delay to make progress readable
    cursor.close()
    mydb.close()
    LOGGER.info("Processing complete!")
    LOGGER.info("Total Available: %s", available_total)
    LOGGER.info("Total Missing: %s", missing_total)
    LOGGER.info("Files saved:")
    LOGGER.info(" - %s", available_path)
    LOGGER.info(" - %s", missing_path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
