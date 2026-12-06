"""Check addresses.

Reads from the ``fc_product`` table in MySQL. Takes its input from
``data_available_addresses_records.csv``, ``status_publish.csv``.

Configuration comes from the environment: ``MYSQL_DATABASE``,
``MYSQL_HOST``, ``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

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

import mysql.connector
import pandas as pd

LOGGER = logging.getLogger("check-addresses")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("status_publish.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--unique",
        type=Path,
        default=Path("unique.csv"),
        help="output CSV: unique (default: %(default)s)",
    )
    parser.add_argument(
        "--address-details-found-in-duplicates",
        type=Path,
        default=Path("address_details_found_in_duplicates.csv"),
        help="output CSV: address details found in duplicates (default: %(default)s)",
    )
    parser.add_argument(
        "--address-details-not-found-in-duplicates",
        type=Path,
        default=Path("address_details_not_found_in_duplicates.csv"),
        help="output CSV: address details not in duplicates (default: %(default)s)",
    )
    parser.add_argument(
        "--data-available-addresses-records",
        type=Path,
        default=Path("data_available_addresses_records.csv"),
        help="input CSV: data available addresses records (default: %(default)s)",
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
    # ==== READ CSV FILES ====
    status_publish_df = pd.read_csv(args.input)
    available_addresses_df = pd.read_csv(
        args.data_available_addresses_records, usecols=["id"]
    )
    available_ids_set = set(available_addresses_df["id"].tolist())  # fast lookup
    # ==== PREPARE OUTPUT FILES WITH HEADERS ====
    unique_file = args.unique
    found_file = args.address_details_found_in_duplicates
    not_found_file = args.address_details_not_found_in_duplicates
    status_columns = status_publish_df.columns.tolist()
    Path(unique_file).write_text(",".join(status_columns) + "\n")
    Path(found_file).write_text(",".join(status_columns + ["found_ids"]) + "\n")
    Path(not_found_file).write_text(",".join(status_columns + ["not_found_ids"]) + "\n")
    total = len(status_publish_df)
    LOGGER.info("Total rows in status_publish.csv: %s", total)
    # ==== PROCESS ROWS ====
    for idx, row in status_publish_df.iterrows():
        original_id = row["id"]
        property_key = row["property_key"]

        # Query all IDs for this property_key
        cursor.execute(
            "SELECT id FROM fc_product WHERE property_key = %s", (property_key,)
        )
        result_ids = [r["id"] for r in cursor.fetchall()]

        if len(result_ids) == 1 and result_ids[0] == original_id:
            # Unique save row as-is
            with open(unique_file, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=status_columns)
                writer.writerow(row.to_dict())
        else:
            # Duplicates exist collect lists
            found_list = []
            not_found_list = []
            for dup_id in result_ids:
                if dup_id == original_id:
                    continue  # skip original id
                if dup_id in available_ids_set:
                    found_list.append(dup_id)
                else:
                    not_found_list.append(dup_id)

            if found_list:
                row_data = row.to_dict()
                row_data["found_ids"] = str(found_list)
                with open(found_file, "a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(
                        f, fieldnames=status_columns + ["found_ids"]
                    )
                    writer.writerow(row_data)

            if not_found_list:
                row_data = row.to_dict()
                row_data["not_found_ids"] = str(not_found_list)
                with open(not_found_file, "a", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(
                        f, fieldnames=status_columns + ["not_found_ids"]
                    )
                    writer.writerow(row_data)

        if (idx + 1) % 100 == 0 or (idx + 1) == total:
            percent = round(((idx + 1) / total) * 100, 2)
            LOGGER.info("Processed %s/%s rows (%s%)", idx + 1, total, percent)
    # ==== CLOSE DB ====
    cursor.close()
    mydb.close()
    LOGGER.info("All done! Output files created:")
    LOGGER.info("- %s", unique_file)
    LOGGER.info("- %s", found_file)
    LOGGER.info("- %s", not_found_file)

    return 0


if __name__ == "__main__":
    sys.exit(main())
