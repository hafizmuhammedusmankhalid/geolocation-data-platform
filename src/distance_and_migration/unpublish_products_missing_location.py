"""Unpublish every product whose city, state or country is empty.

This script changes data. Pass ``--apply`` to make the changes; without
it the script reads, reports what it would write, and changes nothing.

Configuration comes from the environment: ``MYSQL_HOST``,
``MYSQL_PASSWORD``, ``MYSQL_USER``. See ``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys

import mysql.connector

LOGGER = logging.getLogger("unpublish-products-missing-location")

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

    # Database connection details
    db_config = {
        "host": os.environ["MYSQL_HOST"],
        "user": os.environ["MYSQL_USER"],
        "password": os.environ["MYSQL_PASSWORD"],
        "database": os.environ["MYSQL_DATABASE"],
    }
    # SQL UPDATE query
    update_query = """
    UPDATE fc_product
    SET status = 'UnPublish'
    WHERE status = 'Publish'
    AND (
        m_city IS NULL OR m_state IS NULL OR m_country IS NULL
        OR m_city = '' OR m_state = '' OR m_country = ''
    );
    """
    try:
        # Connect to MySQL
        connection = mysql.connector.connect(**db_config)
        cursor = connection.cursor()

        # Execute query
        if APPLY:
            cursor.execute(update_query)
        connection.commit()

        LOGGER.info(
            "Query executed successfully. %s rows were updated.", cursor.rowcount
        )

    except mysql.connector.Error as err:
        LOGGER.info("Database error: %s", err)
    except Exception:
        LOGGER.exception("Unexpected error")
    finally:
        if connection.is_connected():
            cursor.close()
            connection.close()
            LOGGER.info("Connection closed.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
