"""Match supplier cities to platform cities by distance within a country.

Some listings arrive with a city, state and country string that does not
match any city in the catalogue. This reads those unmatched rows, and for
each one scans the known cities of the same country for any within 30 km
of the listing's coordinates. The nearest candidate is treated as the
mapping.

Known cities are held one CSV per country, named ``<m_country>.csv``, in
the directory given by ``--countries``.

Three outputs, because the three cases need different follow-up:

* ``--mapped-out``    a candidate was found within 30 km
* ``--unmapped-out``  the country's cities were read but none was near
* ``--errors-out``    the country's city file was missing or unreadable

Every path is an argument. An earlier version of this file read all five
from a single ``APP_ROOT`` environment variable, which could not be
right: one of them is a directory and the others are distinct files.

Usage:
    python map_cities_by_distance_and_country.py \
        --input unmatched_listings.csv --countries countries/
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

import haversine as hs
import pandas as pd

LOGGER = logging.getLogger("map-cities-by-distance-and-country")

# A candidate city this close to the listing's coordinates is treated as
# the same place. 30 km is wide enough to absorb a city centroid against
# a suburban address, and narrow enough not to bridge two cities.
MATCH_RADIUS_KM = 30.0

MAPPED_HEADER = (
    "m_city",
    "m_state",
    "m_country",
    "source_product_id",
    "import_source_id",
    "latitude",
    "longitude",
    "matched_city",
    "matched_state",
    "matched_country",
    "distance_km",
)
UNMAPPED_HEADER = (
    "m_city",
    "m_state",
    "m_country",
    "source_product_id",
    "import_source_id",
    "latitude",
    "longitude",
)
ERROR_HEADER = UNMAPPED_HEADER + ("reason",)


def distance_km(
    latitude_a: float, longitude_a: float, latitude_b: float, longitude_b: float
) -> float:
    """Great-circle distance between two coordinates, in kilometres."""
    return hs.haversine(
        (float(latitude_a), float(longitude_a)),
        (float(latitude_b), float(longitude_b)),
    )


def nearby_cities(
    listing_latitude: float,
    listing_longitude: float,
    candidates: pd.DataFrame,
) -> list[dict]:
    """Candidate cities within MATCH_RADIUS_KM, nearest first."""
    found = []
    for _, row in candidates.iterrows():
        separation = distance_km(
            listing_latitude,
            listing_longitude,
            float(row["latitude"]),
            float(row["longitude"]),
        )
        if separation < MATCH_RADIUS_KM:
            found.append(
                {
                    "m_city": str(row["m_city"]),
                    "m_state": str(row["m_state"]),
                    "m_country": str(row["m_country"]),
                    "count": int(row["count"]),
                    "distance_km": round(separation, 3),
                }
            )
    # The original kept whichever candidate happened to come first in the
    # country file. Sorting makes "the match" mean the nearest one.
    return sorted(found, key=lambda candidate: candidate["distance_km"])


def load_country_cities(
    directory: Path, country: str, cache: dict[str, pd.DataFrame]
) -> pd.DataFrame:
    """Read one country's known cities, remembering it for later rows.

    The input is grouped by country in practice, and the original reread
    the same country file for every single listing.
    """
    if country not in cache:
        cache[country] = pd.read_csv(directory / f"{country}.csv", encoding="utf-8")
    return cache[country]


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="CSV of listings whose city could not be matched",
    )
    parser.add_argument(
        "--countries",
        type=Path,
        required=True,
        help="directory holding one <m_country>.csv of known cities per country",
    )
    parser.add_argument(
        "--mapped-out",
        type=Path,
        default=Path("mapped_cities.csv"),
        help="where matches are written (default: %(default)s)",
    )
    parser.add_argument(
        "--unmapped-out",
        type=Path,
        default=Path("not_found.csv"),
        help="where rows with no city in range go (default: %(default)s)",
    )
    parser.add_argument(
        "--errors-out",
        type=Path,
        default=Path("m_country_not_found.csv"),
        help="where unreadable countries go (default: %(default)s)",
    )
    parser.add_argument("--verbose", action="store_true", help="log every row")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Map every unmatched listing it can. Returns a process exit code."""
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s  %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    if not args.countries.is_dir():
        LOGGER.error("--countries is not a directory: %s", args.countries)
        return 2
    try:
        listings = pd.read_csv(args.input, encoding="utf-8")
    except (OSError, ValueError) as error:
        LOGGER.error("cannot read %s: %s", args.input, error)
        return 2

    cache: dict[str, pd.DataFrame] = {}
    mapped = unmapped = errored = 0

    # Opened once for the whole run. The original reopened each file in
    # append mode for every row it wrote.
    with (
        args.mapped_out.open("a", encoding="utf-8", newline="") as mapped_file,
        args.unmapped_out.open("a", encoding="utf-8", newline="") as unmapped_file,
        args.errors_out.open("a", encoding="utf-8", newline="") as errors_file,
    ):
        mapped_writer = csv.writer(mapped_file)
        unmapped_writer = csv.writer(unmapped_file)
        errors_writer = csv.writer(errors_file)

        for _, row in listings.iterrows():
            identity = (
                str(row["m_city"]),
                str(row["m_state"]),
                str(row["m_country"]),
                row["source_product_id"],
                row["import_source_id"],
                float(row["latitude"]),
                float(row["longitude"]),
            )
            country = str(row["m_country"])
            LOGGER.debug("listing %s (%s)", row["source_product_id"], country)

            try:
                candidates = load_country_cities(args.countries, country, cache)
            except (OSError, ValueError) as error:
                LOGGER.warning("no usable city file for %s: %s", country, error)
                errors_writer.writerow([*identity, str(error)])
                errored += 1
                continue

            near = nearby_cities(
                float(row["latitude"]), float(row["longitude"]), candidates
            )
            if near:
                best = near[0]
                mapped_writer.writerow(
                    [
                        *identity,
                        best["m_city"],
                        best["m_state"],
                        best["m_country"],
                        best["distance_km"],
                    ]
                )
                mapped += 1
            else:
                unmapped_writer.writerow(list(identity))
                unmapped += 1

    LOGGER.info(
        "%d mapped, %d with no city within %.0f km, %d country file(s) unreadable",
        mapped,
        unmapped,
        MATCH_RADIUS_KM,
        errored,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
