"""Split a list of products into published and unpublished CSVs.

Takes its input from ``data_missing_addresses_records.csv``. Writes its
results to ``status_not_publish.csv``, ``status_publish.csv``.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
import time
from pathlib import Path

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("split-products-by-publish-status")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data_missing_addresses_records.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--status-publish",
        type=Path,
        default=Path("status_publish.csv"),
        help="output CSV: status publish (default: %(default)s)",
    )
    parser.add_argument(
        "--status-not-publish",
        type=Path,
        default=Path("status_not_publish.csv"),
        help="output CSV: status not publish (default: %(default)s)",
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
    mydb = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    cursor = mydb.cursor(dictionary=True)
    # ==== READ INPUT CSV ====
    df = pd.read_csv(args.input, usecols=["id", "display_address"])
    total = len(df)
    LOGGER.info("Total records to process: %s\n", total)
    # ==== CONFIG ====
    chunk_size = 10000  # smaller batch size for safety
    Path("status_publish.csv").write_text("id,display_address,status,property_key\n")
    Path("status_not_publish.csv").write_text(
        "id,display_address,status,property_key\n"
    )
    start_time = time.time()
    # ==== PROCESS IN BATCHES ====
    for start in range(0, total, chunk_size):
        end = min(start + chunk_size, total)
        chunk = df.iloc[start:end]
        ids = chunk["id"].tolist()

        # ---- Parameterized query ----
        placeholders = ",".join(["%s"] * len(ids))
        query = (
            "SELECT id, status, property_key FROM fc_product WHERE id IN"
            f" ({placeholders})"
        )
        cursor.execute(query, ids)
        results = cursor.fetchall()
        result_map = {row["id"]: row for row in results}

        publish_records = []
        not_publish_records = []

        # ---- Map results ----
        for _, row in chunk.iterrows():
            record_id = row["id"]
            display_address = row["display_address"]
            db_row = result_map.get(record_id)

            if db_row:
                status = db_row["status"]
                property_key = db_row["property_key"]
                record = {
                    "id": record_id,
                    "display_address": display_address,
                    "status": status,
                    "property_key": property_key,
                }
                if status == "Publish":
                    publish_records.append(record)
                else:
                    not_publish_records.append(record)
            else:
                not_publish_records.append(
                    {
                        "id": record_id,
                        "display_address": display_address,
                        "status": "Not Found",
                        "property_key": None,
                    }
                )

        # ---- Save after each batch ----
        if publish_records:
            pd.DataFrame(publish_records).to_csv(
                args.status_publish, mode="a", index=False, header=False
            )
        if not_publish_records:
            pd.DataFrame(not_publish_records).to_csv(
                args.status_not_publish, mode="a", index=False, header=False
            )

        progress = (end / total) * 100
        LOGGER.info(
            f" Processed {end}/{total} ({progress:.2f}%) — Saved batch"
            f" {start + 1}-{end}"
        )
    # ==== CLOSE ====
    cursor.close()
    mydb.close()
    elapsed = round(time.time() - start_time, 2)
    LOGGER.info(
        "\n All %s records processed successfully in %s seconds.", total, elapsed
    )
    LOGGER.info("Output files:")
    LOGGER.info(" - status_publish.csv")
    LOGGER.info(" - status_not_publish.csv")

    return 0


if __name__ == "__main__":
    sys.exit(main())
