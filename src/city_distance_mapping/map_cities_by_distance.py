"""Match supplier cities to platform cities by distance.

Takes its input from ``cities_final.csv``,
``fc_product_202310021114.csv``.

Originally written as a one-off operational job and kept as it ran, with
the module-level work moved into ``main()`` so that importing this file
no longer opens a connection. Exit code 0 on success.
"""

import argparse
import csv
import logging
import sys
from pathlib import Path

import haversine as hs
import pandas as pd

LOGGER = logging.getLogger("map-cities-by-distance")


def get_distance_from_search_location(
    hotels_latitude, hotels_longitude, city_latitude, city_longitude
):
    """
    Calculate Distance Between Two Coordinates
    args:
        Lat Long of city and response of that city which need to be compared with
    return:
        Distance in minutes
    """
    loc1 = (float(hotels_latitude), float(hotels_longitude))
    loc2 = (float(city_latitude), float(city_longitude))
    distance_in_km = hs.haversine(loc1, loc2)
    return distance_in_km


def main(argv: list[str] | None = None) -> int:
    """Run the script. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("fc_product_202310021114.csv"),
        help="input CSV (default: %(default)s)",
    )
    parser.add_argument(
        "--cities-final",
        type=Path,
        default=Path("cities_final.csv"),
        help="input CSV: cities final (default: %(default)s)",
    )
    parser.add_argument(
        "--mapped-cities",
        type=Path,
        default=Path("mapped_cities.csv"),
        help="output CSV: mapped cities (default: %(default)s)",
    )
    parser.add_argument(
        "--not-found",
        type=Path,
        default=Path("not_found.csv"),
        help="output CSV: not found (default: %(default)s)",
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
        mapped_cities_list = []
        m_city = str(row["m_city"])
        m_state = str(row["m_state"])
        m_country = str(row["m_country"])
        latitude = float(row["latitude"])
        longitude = float(row["longitude"])
        LOGGER.info("%s %s %s %s", row["source_product_id"], m_city, m_state, m_country)
        df_2 = pd.read_csv(args.cities_final, encoding="utf-8")
        for index_2, row_2 in df_2.iterrows():

            m_city_2 = str(row_2["m_city"])
            m_state_2 = str(row_2["m_state"])
            m_country_2 = str(row_2["m_country"])
            latitude_2 = float(row_2["latitude"])
            longitude_2 = float(row_2["longitude"])
            count_2 = int(row_2["count"])

            distance = get_distance_from_search_location(
                latitude, longitude, latitude_2, longitude_2
            )
            if distance < 30:
                data = {
                    "m_city": m_city_2,
                    "m_state": m_state_2,
                    "m_country": m_country_2,
                    "latitude": latitude_2,
                    "longitude": longitude_2,
                    "count": count_2,
                    "distance": distance,
                }
                LOGGER.info(data)
                mapped_cities_list.append(data)
        mapped_cities_list = sorted(mapped_cities_list, key=lambda x: x["distance"])
        if len(mapped_cities_list) > 0:
            with open(args.mapped_cities, "a", encoding="utf8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(
                    [
                        m_city,
                        m_state,
                        m_country,
                        row["source_product_id"],
                        row["import_source_id"],
                        latitude,
                        longitude,
                        mapped_cities_list[0]["m_city"],
                        mapped_cities_list[0]["m_state"],
                        mapped_cities_list[0]["m_country"],
                    ]
                )
        else:
            with open(args.not_found, "a", encoding="utf8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(
                    [
                        m_city,
                        m_state,
                        m_country,
                        row["source_product_id"],
                        row["import_source_id"],
                        latitude,
                        longitude,
                        mapped_cities_list,
                    ]
                )

    return 0


if __name__ == "__main__":
    sys.exit(main())
