"""Copy collections from the self-hosted MongoDB cluster to Atlas.

This script changes data: it writes documents in MongoDB. Pass
``--apply`` to make the changes; without it the script reads, reports
what it would write, and changes nothing.

Configuration comes from the environment: ``MONGO_HOST``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import logging
import os
import sys
import traceback
import urllib

from pymongo import MongoClient, UpdateOne

LOGGER = logging.getLogger("migrate-mongo-to-atlas")

# Set once from --apply in main(). Module level because the writes it
# governs sit in helpers and methods that never see main()'s args.
APPLY = False


def mongo_connector(params):
    try:
        ssl_flag = "&ssl=true" if params["SSL"] == True else ""
        creds = (
            f"{params['USER']}:{urllib.parse.quote(params['PASSWORD'])}@"
            if params["USER"] != ""
            else ""
        )
        try:
            uri = (
                f"mongodb+srv://{creds}{params['HOST']}"
                f"/{params['DATABASE']}?retryWrites=true&w=majority{ssl_flag}"
            )
            LOGGER.info(uri)
            client = MongoClient(uri)
        except Exception:
            uri = (
                f"mongodb://{creds}{params['HOST']}:{params['PORT']}"
                f"/{params['DATABASE']}"
                "?authSource=admin&retryWrites=true&w=majority"
            )
            LOGGER.info(uri)
            client = MongoClient(uri)
        cur = client[params["DATABASE"]]
        col = cur[params["COLLECTION"]]
        return {
            "Client": client,
            "Cursor": cur,
            "Collection": col,
            "Message": "Connected",
            "Trace": None,
        }
    except Exception as e:
        LOGGER.info(traceback.format_exc())
        return {
            "Client": None,
            "Cursor": None,
            "Collection": None,
            "Index": None,
            "Message": "Failed",
            "Trace": str(e),
        }


def skiplimit(page_size, page_num, mongo_db):
    """returns a set of documents belonging to page number `page_num`
    where size of each page is `page_size`.
    """
    # Calculate number of documents to skip
    skips = page_size * (page_num - 1)
    # Skip and limit
    cursor = mongo_db.find().skip(skips).limit(page_size)
    docs = []
    for x in cursor:
        #     # LOGGER.info(id)
        #     # LOGGER.info("Bason Object ID Found Move this Doc To Another Collection")
        docs.append(UpdateOne({"_id": x["_id"]}, {"$set": x}, True))
        #     # LOGGER.info(id)
        #     # LOGGER.info("Integer ID found and pass this doc")
        #     pass
    # Return documents
    return docs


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

    cluster_config = {
        "HOST": os.environ["MONGO_HOST"],
        "DATABASE": "travelplatform",
        "COLLECTION": "hotels",
        "USER": os.environ["MONGO_USER"],
        "PASSWORD": os.environ["MONGO_PASSWORD"],
        "DBENGINE": "mongo",
        "PORT": 27017,
        "SSL": True,
    }
    atlas_config = {
        "HOST": os.environ["MONGO_HOST"],
        "DATABASE": "travelplatform",
        "COLLECTION": "hotels",
        "USER": os.environ["MONGO_USER"],
        "PASSWORD": os.environ["MONGO_PASSWORD"],
        "DBENGINE": "mongo",
        "PORT": 27017,
        "SSL": True,
    }
    mongo_db_cluster = mongo_connector(cluster_config)
    mongo_db_atlas = mongo_connector(atlas_config)
    LOGGER.info(mongo_db_atlas["Client"].list_database_names())
    source_cols = mongo_db_cluster["Cursor"].list_collection_names()
    LOGGER.info(source_cols)
    avoided_dbs = [
        "activities",
        "top_5k_cities",
        "airports",
        "platform_geo_pages",
        "country_top_cities",
        "dev_platform",
        "dev_platform_hotels",
        "supplier_a_neighborhoods_raw",
        "google_activities_by_city",
        "landmarks",
        "landmarks_autosuggestion",
        "nearby",
        "nearby_cities_all",
        "neighbours",
        "non_qualified_listings",
        "production_cities",
        "stations",
        "stay_types_dev",
        "stay_types_dev",
        "stay_types_dev",
        "vacation_rentals",
        "wishlist",
        "country_preloaded_results",
        "country_preloaded_non_available_results",
        "activities_remap",
        "top_hotels",
        "country_preloaded_non_available_results",
        "country_preloaded_non_available_results_based_on_grs_optimized",
        "hotels_with_rooms",
        "activities_list_by_city",
        "viewport_cache",
    ]
    for scol in source_cols:
        LOGGER.info(scol)
        if (
            "." not in scol
            and " " not in scol
            and scol not in avoided_dbs
            and str(scol) == "nearby_destinations_homepage"
        ):
            total_doc_count = mongo_db_cluster["Cursor"][scol].count_documents({})
            LOGGER.info(total_doc_count)
            page_size = 10000
            total_pages = int(round(total_doc_count / page_size, 0))
            LOGGER.info(total_pages)
            page_num = 0
            while page_num <= total_pages:
                page_num = page_num + 1
                LOGGER.info(page_num)
                try:
                    col_chunk_page_data = skiplimit(
                        page_size=page_size,
                        page_num=page_num,
                        mongo_db=mongo_db_cluster["Cursor"][scol],
                    )
                    # Add document in supplier_a_dump collection
                    LOGGER.info(len(col_chunk_page_data))
                    if len(col_chunk_page_data) > 0:
                        try:
                            atlas_col = scol
                            if atlas_col == "hotels_release_28_sep":
                                atlas_col = "hotels"
                            elif atlas_col == "vacation_rentals_release_28_sep":
                                atlas_col = "vacation_rentals"
                            if APPLY:
                                mongo_db_atlas["Cursor"][atlas_col].bulk_write(
                                    col_chunk_page_data
                                )
                        except Exception:
                            LOGGER.info(traceback.format_exc())
                        LOGGER.info("Docs Migrated over to atlas")
                except Exception:
                    LOGGER.info(traceback.format_exc())
                LOGGER.info("Batch %s added", page_num)
            avoided_dbs.append(scol)

    return 0


if __name__ == "__main__":
    sys.exit(main())
