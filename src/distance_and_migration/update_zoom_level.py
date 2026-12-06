"""Update zoom level.

Takes its input from ``data_export_cities.csv``. Calls an HTTP API.

Configuration comes from the environment: ``INTERNAL_API_BASE_URL``. See
``.env.example``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import pandas as pd
import requests

LOGGER = logging.getLogger("update-zoom-level")


def update_zoom_level(geo_id):
    payload = json.dumps({"id": geo_id, "field": "zoom_in", "data": 13})
    headers = {"Content-Type": "application/json"}

    response = requests.request(
        "POST", os.environ["INTERNAL_API_BASE_URL"], headers=headers, data=payload
    )
    LOGGER.info("Zoom level updated %s", response.text)
    return


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data_export_cities.csv"),
        help="input CSV (default: %(default)s)",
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

    df = pd.read_csv(args.input, encoding="utf-8")
    for index, row in df.iterrows():
        geo_id = str(row["geo_id"])
        update_zoom_level(geo_id)

    return 0


if __name__ == "__main__":
    sys.exit(main())
