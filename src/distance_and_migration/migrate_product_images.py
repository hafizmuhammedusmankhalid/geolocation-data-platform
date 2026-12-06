"""Move each product's photo rows to its migrated product record.

Reads from the ``fc_product``, ``fc_rental_photos`` tables in MySQL.

This script changes data: it writes rows in MySQL. Pass ``--apply`` to
make the changes; without it the script reads, reports what it would
write, and changes nothing.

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

import mysql.connector

LOGGER = logging.getLogger("migrate-product-images")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="perform the writes; without this the script changes nothing",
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
    global APPLY
    APPLY = args.apply
    if not APPLY:
        # Stamp every record. The messages around each write were
        # written for a real run -- "MySQL updated ID 5" -- and must
        # not read as a change that happened.
        for handler in logging.getLogger().handlers:
            handler.setFormatter(
                logging.Formatter(
                    "%(asctime)s  %(levelname)-7s [dry run] %(message)s",
                    datefmt="%H:%M:%S",
                )
            )
        LOGGER.info("nothing will be written; pass --apply to make changes")

    # Connect to staging database
    staging_db = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    staging_cursor = staging_db.cursor()
    # Connect to production database
    production_db = mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    production_cursor = production_db.cursor()
    # Step 1: Query production database to get unique product IDs from fc_product
    production_cursor.execute("SELECT id FROM fc_product WHERE import_source_id = 35;")
    unique_product_ids = production_cursor.fetchall()
    count = 0
    # Step 2: Iterate through unique product IDs and perform delete and insert
    # operations
    for product_id in unique_product_ids:
        product_id = product_id[0]
        LOGGER.info(product_id)
        #     # Delete existing records from staging database for the current product ID
        if APPLY:
            staging_cursor.execute(
                "DELETE FROM fc_rental_photos WHERE product_id = %s", (product_id,)
            )

        # Insert new records into staging database for the current product ID
        production_cursor.execute(
            """
            SELECT
                product_id, imgPriority, imgtitle, product_image, product_image_dir,
                original_image_extension, caption, status, mproduct_image,
                is_resized, server_code, removed_from_local_storage,
                image_import_server_id, s3_bucket_identifier, image_type,
                image_type_percentage, image_resolution, image_size,
                is_watermarked
            FROM fc_rental_photos
            WHERE product_id = %s
            """,
            (product_id,),
        )
        records = production_cursor.fetchall()
        for row in records:
            if APPLY:
                staging_cursor.execute(
                    """
                    INSERT INTO fc_rental_photos (
                    product_id, imgPriority, imgtitle, product_image, product_image_dir,
                    original_image_extension, caption, status, mproduct_image,
                    is_resized, server_code, removed_from_local_storage,
                    image_import_server_id, s3_bucket_identifier, image_type,
                    image_type_percentage, image_resolution, image_size,
                    is_watermarked
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                """,
                    row,
                )  # Exclude the product_id

        count += 1

        if count == 50:
            count = 0
            staging_db.commit()
    staging_db.commit()
    # Close the cursors and database connections
    staging_cursor.close()
    staging_db.close()
    production_cursor.close()
    production_db.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
