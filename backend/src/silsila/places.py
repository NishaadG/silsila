"""Where somebody is, from Amazon Location. Gives a district to look in and a rough area to show.

Each district of India is its own town: its own people, chains and weather check. Others only
ever see the rough area, never the point on the map.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

# Cities cut into many small districts, where a neighbour is often across the line.
WHOLE = {"DL": "Delhi", ("MH", "Mumbai"): "Mumbai", ("MH", "Mumbai Suburban"): "Mumbai"}


@dataclass(frozen=True)
class Place:
    town: str  # "up-lucknow", or empty outside India
    name: str = ""
    area: str = ""


ABROAD = Place("")


def look_up(lat: float, lon: float) -> Place:
    import boto3

    found = _client(boto3).reverse_geocode(
        QueryPosition=[lon, lat], Language="en", MaxResults=1, IntendedUse="Storage"
    )["ResultItems"]
    return read(found[0]["Address"]) if found else ABROAD


@lru_cache(maxsize=1)
def _client(boto3):
    return boto3.client("geo-places")


def read(address: dict) -> Place:
    if address.get("Country", {}).get("Code2") != "IN":
        return ABROAD
    state = address.get("Region", {}).get("Code") or "in"
    city = address.get("Locality", "")
    district = address.get("SubRegion", {}).get("Name") or city or address["Region"]["Name"]
    name = WHOLE.get(state) or WHOLE.get((state, district)) or district
    slug = re.sub(r"[^a-z0-9]+", "-", f"{state}-{name}".lower()).strip("-")
    return Place(slug[:50], name, (address.get("District") or city or name)[:40])
