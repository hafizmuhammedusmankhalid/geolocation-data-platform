<h1 align="center">Geolocation Data Platform</h1>

<p align="center">
  <strong>Building one canonical list of places out of several contradictory ones.</strong>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white">
  <img alt="MongoDB" src="https://img.shields.io/badge/MongoDB-47A248?logo=mongodb&logoColor=white">
  <img alt="MySQL" src="https://img.shields.io/badge/MySQL-4479A1?logo=mysql&logoColor=white">
  <img alt="Jobs" src="https://img.shields.io/badge/jobs-39-58A6FF">
  <img alt="Licence: all rights reserved" src="https://img.shields.io/badge/Licence-All%20rights%20reserved-A371F7">
</p>

<p align="center">
  <img src="docs/demo.gif" alt="Messy place records clustered by distance into canonical cities" width="100%">
</p>

## The problem

Every supplier has its own idea of where a property is. One says
`New York`, another `New York City`, a third `NYC`, a fourth puts it in
`Manhattan` and a fifth in `Brooklyn`. Some spell it in a different
alphabet. Some give coordinates that disagree with their own city name.

Until these collapse into one canonical place, nothing downstream works: a
destination page cannot count its properties, search cannot group them, and
the same city appears four times in a dropdown.

This is the reconciliation layer. **39 jobs** covering distance-based
matching, address normalisation, geocoding, state-name cleanup and the
publication step that promotes a reconciled city to live reference data.

## How it works

```mermaid
flowchart LR
    A[Raw place records<br/>many suppliers] --> B[Normalise<br/>transliterate · strip]
    B --> C[Cluster by<br/>haversine distance]
    C --> D[Pick canonical<br/>name and centre]
    D --> E[Review gate]
    E --> F[(Published<br/>reference data)]

    style C fill:#1f3046,stroke:#58a6ff,color:#e6edf3
    style E fill:#3d2f1d,stroke:#d29922,color:#e6edf3
    style F fill:#193a26,stroke:#3fb950,color:#e6edf3
```

**Distance, not string similarity.** Matching place names by edit distance
goes wrong fast: `Springfield` is a hundred different towns, and
`Newcastle upon Tyne` and `Newcastle-under-Lyme` are close in characters
and far apart on the ground. Clustering on coordinates and using the name
only to break ties is the thing that actually works.
`src/city_distance_mapping/map_cities_by_distance_and_country.py` adds country as a constraint,
because two places can be metres apart across a border and still be
different cities.

**Publication is a separate, deliberate step.** `city_publishing/` promotes
a mapping to live reference data. Everything before it writes to staging
collections. Getting a city mapping wrong is visible on thousands of pages,
so the promotion is its own job that someone runs on purpose.

**Checks before changes.** `src/distance_and_migration/check_addresses.py`,
`src/distance_and_migration/split_products_by_publish_status.py` and
`src/distance_and_migration/attach_address_to_duplicates.py` exist to answer
"how many records would this affect, and what do they look like" before any
of the update jobs run.

## What is here

| Area | What it does |
|---|---|
| `city_distance_mapping/` | Clusters place records by distance, with and without a country constraint |
| `city_publishing/` | Promotes reconciled cities to live reference data |
| `distance_and_migration/` | Address checks, modified-address updates, database migration |
| `location_updates/` | State-name normalisation, home-type updates |

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env     # MONGO_URI, MYSQL_URI
export PYTHONPATH=src
```

Run a check job before any update job:

```bash
python src/distance_and_migration/check_addresses.py
python src/city_distance_mapping/map_cities_by_distance.py
python src/city_publishing/update_cities.py   # writes live data
```

## Project layout

```
src/
  city_distance_mapping/    distance-based reconciliation
  city_publishing/          promotion to live reference data
  distance_and_migration/   checks, address updates, migration
  landmark_distance_fixes/  corrections to landmark distances
  location_updates/         geocoding, location mapping, state names
    state_name_updates/
  state_updates/            state name corrections
```

## What this does not do

- **No confidence score on a match.** A cluster is accepted or it is not.
  There is no measure of how sure the match is, so a reviewer cannot
  prioritise the doubtful ones, which is exactly what a human review step
  needs.
- **The radius is a constant.** One distance threshold for everywhere.
  That is too coarse for dense European cities and too tight for sprawling
  ones, and it is the single assumption most likely to produce wrong
  merges.
- **The "review gate" is a separate job, not a workflow.** Publication is
  deliberate, but there is no queue, no diff view and no approval record.
- **No tests.** Correctness was established by running against staging and
  comparing row and document counts, which is how it was done at the time
  and is not a substitute for a test suite.
- **Every job that writes takes `--apply`.** Without it the script reads,
  reports what it would change and writes nothing, and each log line is
  marked `[dry run]` so a message written for a real run cannot be read
  as a change that happened.

## Stack

Python, PyMongo, PyMySQL, pandas, geopy, Unidecode.

## Licence

All rights reserved, see [LICENSE](LICENSE). The code is published to
be read and evaluated; it is not licensed for reuse.
