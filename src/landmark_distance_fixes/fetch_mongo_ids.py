"""Fetch MongoDB ids.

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

from pymongo import MongoClient

LOGGER = logging.getLogger("fetch-mongo-ids")


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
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

    # MongoDB connection string
    mongo_uri = os.environ["MONGO_URI"]
    try:
        LOGGER.info("Connecting to MongoDB...")
        client = MongoClient(mongo_uri)
        client.admin.command("ping")
        LOGGER.info("Connected to MongoDB successfully.")
    except Exception:
        LOGGER.exception("Failed to connect to MongoDB")
        sys.exit(1)
    # Database
    db_name = "travelplatform"
    db = client[db_name]
    LOGGER.info("Using database: %s", db_name)
    collections = ["hotels", "vacation_rentals"]
    batch_size = 5000  # fetch and write 5000 docs at a time
    for collection_name in collections:
        collection = db[collection_name]
        LOGGER.info("\nProcessing collection: %s", collection_name)

        # Estimated document count
        try:
            total_docs = collection.estimated_document_count()
            LOGGER.info("Estimated total documents: %s", total_docs)
        except Exception:
            total_docs = 0
            LOGGER.info("Could not estimate total documents.")

        file_name = f"{collection_name}_ids.csv"

        with open(file_name, mode="w", newline="") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(["_id"])  # header

            processed = 0
            cursor = collection.find({}, {"_id": 1}, batch_size=batch_size)

            batch = []
            for doc in cursor:
                batch.append([doc["_id"]])
                processed += 1

                # Write batch to file
                if len(batch) >= batch_size:
                    writer.writerows(batch)
                    batch = []

                # Log progress every batch_size
                if processed % batch_size == 0 or (
                    total_docs > 0 and processed == total_docs
                ):
                    if total_docs > 0:
                        LOGGER.info(
                            f"[{collection_name}] Processed {processed}/{total_docs} "
                            f"({processed/total_docs*100:.2f}%)"
                        )
                    else:
                        LOGGER.info(
                            "[%s] Processed %s documents", collection_name, processed
                        )

            # Write remaining docs in the last batch
            if batch:
                writer.writerows(batch)

            LOGGER.info(
                "[%s] Finished. Total processed: %s", collection_name, processed
            )
    LOGGER.info("\nAll collections processed successfully. Closing connection.")
    client.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
