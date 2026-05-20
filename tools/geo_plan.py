#!/usr/bin/env python3
"""Lightweight geography-aware planning helpers for itinerary generation.

This module is intentionally offline-friendly. It uses a curated location index
for common Mendocino / Ukiah stops plus estimated road-speed heuristics so an
agent can group nearby places, estimate drive times, and avoid obvious
backtracking even when live map APIs are unavailable.
"""

from __future__ import annotations

import argparse
import difflib
import json
import math
from dataclasses import asdict, dataclass
from typing import Iterable
from urllib.parse import quote_plus


@dataclass(frozen=True)
class Place:
    key: str
    display_name: str
    latitude: float
    longitude: float
    region: str
    address: str
    aliases: tuple[str, ...]

    @property
    def maps_query(self) -> str:
        query = self.address if self.address else self.display_name
        return f"https://www.google.com/maps/search/?api=1&query={quote_plus(query)}"


PLACES: dict[str, Place] = {
    "south-bay-anchor": Place(
        key="south-bay-anchor",
        display_name="Downtown San Jose",
        latitude=37.3387,
        longitude=-121.8853,
        region="bay-area-south",
        address="Downtown San Jose, CA 95113",
        aliases=("south bay", "south bay anchor", "downtown san jose", "san jose"),
    ),
    "downtown-berkeley": Place(
        key="downtown-berkeley",
        display_name="Downtown Berkeley BART Station",
        latitude=37.8700,
        longitude=-122.2686,
        region="east-bay",
        address="2160 Shattuck Avenue, Berkeley, CA 94704",
        aliases=("berkeley", "berkeley brunch", "berkeley brunch stop", "downtown berkeley"),
    ),
    "emeryville-shellmound": Place(
        key="emeryville-shellmound",
        display_name="6251 Shellmound St, Emeryville",
        latitude=37.8404,
        longitude=-122.2934,
        region="east-bay",
        address="6251 Shellmound St, Emeryville, CA 94608",
        aliases=(
            "emeryville",
            "emeryville brunch",
            "shellmound",
            "shellmound emeryville",
            "6251 shellmound st",
            "6251 shellmound st emeryville",
        ),
    ),
    "marina-park-emeryville": Place(
        key="marina-park-emeryville",
        display_name="Emeryville Marina Park",
        latitude=37.8388629,
        longitude=-122.3152083,
        region="east-bay-waterfront",
        address="3300 Powell Street, Emeryville, CA 94608",
        aliases=("marina park emeryville", "emeryville marina park", "marina park"),
    ),
    "doyle-street-cafe": Place(
        key="doyle-street-cafe",
        display_name="Doyle Street Cafe",
        latitude=37.8380,
        longitude=-122.2872,
        region="east-bay",
        address="5515 Doyle Street, Emeryville, CA 94608",
        aliases=("doyle street cafe", "doyle cafe", "doyle brunch"),
    ),
    "peregrine-cafe": Place(
        key="peregrine-cafe",
        display_name="Peregrine Cafe",
        latitude=37.8400,
        longitude=-122.2930,
        region="east-bay",
        address="5800 Shellmound St, Emeryville, CA 94608",
        aliases=("peregrine cafe", "peregrine", "5800 shellmound"),
    ),
    "honor-emeryville": Place(
        key="honor-emeryville",
        display_name="Honor Kitchen & Cocktails",
        latitude=37.8386,
        longitude=-122.3001,
        region="east-bay",
        address="1411 Powell Street, Emeryville, CA 94608",
        aliases=("honor", "honor emeryville", "honor kitchen", "1411 powell street"),
    ),
    "flores-emeryville": Place(
        key="flores-emeryville",
        display_name="Flores Emeryville",
        latitude=37.8385,
        longitude=-122.2970,
        region="east-bay",
        address="5614 Bay St, Ste 244, Emeryville, CA 94608",
        aliases=("flores emeryville", "flores", "5614 bay st"),
    ),
    "fogo-emeryville": Place(
        key="fogo-emeryville",
        display_name="Fogo de Chao Emeryville",
        latitude=37.8384,
        longitude=-122.2968,
        region="east-bay",
        address="5633 Bay Street, Emeryville, CA 94608",
        aliases=("fogo", "fogo emeryville", "fogo de chao emeryville", "5633 bay street"),
    ),
    "hearth-place-santa-clara": Place(
        key="hearth-place-santa-clara",
        display_name="2900 Hearth Pl, Santa Clara",
        latitude=37.3526,
        longitude=-121.9790,
        region="bay-area-south",
        address="2900 Hearth Pl, Santa Clara, CA 95051",
        aliases=("2900 hearth pl", "hearth pl", "hearth place", "home santa clara"),
    ),
    "sjc-airport": Place(
        key="sjc-airport",
        display_name="San Jose Mineta International Airport",
        latitude=37.3639,
        longitude=-121.9289,
        region="bay-area-south",
        address="1701 Airport Blvd, San Jose, CA 95110",
        aliases=("sjc", "sjc airport", "san jose airport", "san jose mineta international airport"),
    ),
    "holiday-inn-ukiah": Place(
        key="holiday-inn-ukiah",
        display_name="Holiday Inn Express & Suites Ukiah",
        latitude=39.1356,
        longitude=-123.1983,
        region="ukiah",
        address="1270 Airport Park Blvd, Ukiah, CA 95482",
        aliases=(
            "holiday inn express & suites ukiah",
            "holiday inn ukiah",
            "ukiah hotel",
            "hotel",
        ),
    ),
    "lake-mendocino": Place(
        key="lake-mendocino",
        display_name="Lake Mendocino",
        latitude=39.1858,
        longitude=-123.1756,
        region="ukiah",
        address="1160 Lake Mendocino Drive, Ukiah, CA 95482",
        aliases=("lake mendocino",),
    ),
    "patrona": Place(
        key="patrona",
        display_name="Patrona Restaurant and Lounge",
        latitude=39.1502,
        longitude=-123.2075,
        region="ukiah",
        address="130 W Standley St, Ukiah, CA 95482",
        aliases=("patrona", "patrona ukiah"),
    ),
    "oco-time": Place(
        key="oco-time",
        display_name="Oco Time",
        latitude=39.1518,
        longitude=-123.2085,
        region="ukiah",
        address="501 S State St, Ukiah, CA 95482",
        aliases=("oco time",),
    ),
    "schats-bakery-friedmans": Place(
        key="schats-bakery-friedmans",
        display_name="Schat's Bakery at Friedman's",
        latitude=39.1383,
        longitude=-123.1996,
        region="ukiah",
        address="1255 Airport Park Blvd, Ukiah, CA 95482",
        aliases=("schat's bakery", "schats bakery", "friedman's bakery", "friedmans bakery"),
    ),
    "grace-hudson-museum": Place(
        key="grace-hudson-museum",
        display_name="Grace Hudson Museum",
        latitude=39.1497,
        longitude=-123.2084,
        region="ukiah",
        address="431 South Main Street, Ukiah, CA 95482",
        aliases=("grace hudson museum",),
    ),
    "city-of-ten-thousand-buddhas": Place(
        key="city-of-ten-thousand-buddhas",
        display_name="City of Ten Thousand Buddhas",
        latitude=39.1496,
        longitude=-123.1238,
        region="ukiah-east",
        address="4951 Bodhi Way, Ukiah, CA 95482",
        aliases=("city of ten thousand buddhas", "cttb", "万佛圣城", "萬佛聖城"),
    ),
    "parducci": Place(
        key="parducci",
        display_name="Parducci Wine Cellars",
        latitude=39.1874,
        longitude=-123.2031,
        region="ukiah-north",
        address="501 Parducci Rd, Ukiah, CA 95482",
        aliases=("parducci", "parducci wine cellars"),
    ),
    "montgomery-woods": Place(
        key="montgomery-woods",
        display_name="Montgomery Woods State Natural Reserve",
        latitude=39.3299,
        longitude=-123.3288,
        region="redwoods",
        address="15825 Orr Springs Rd, Comptche, CA 95427",
        aliases=("montgomery woods", "montgomery woods state natural reserve"),
    ),
    "healdsburg-plaza": Place(
        key="healdsburg-plaza",
        display_name="Healdsburg Plaza",
        latitude=38.6108,
        longitude=-122.8706,
        region="sonoma-county",
        address="Matheson Street and Healdsburg Avenue, Healdsburg, CA 95448",
        aliases=("healdsburg plaza", "healdsburg", "healdsburg downtown", "matheson street and healdsburg avenue"),
    ),
    "mendocino-headlands": Place(
        key="mendocino-headlands",
        display_name="Mendocino Headlands State Park",
        latitude=39.3074,
        longitude=-123.7995,
        region="mendocino-coast",
        address="735 Main Street, Mendocino, CA 95460",
        aliases=("mendocino headlands", "mendocino headlands state park"),
    ),
    "mendocino-village": Place(
        key="mendocino-village",
        display_name="Mendocino Village",
        latitude=39.3077,
        longitude=-123.7990,
        region="mendocino-coast",
        address="Mendocino, CA 95460",
        aliases=("mendocino village", "mendocino downtown", "mendocino town"),
    ),
    "trillium-cafe": Place(
        key="trillium-cafe",
        display_name="Trillium Cafe",
        latitude=39.3074,
        longitude=-123.7981,
        region="mendocino-coast",
        address="10390 Kasten St, Mendocino, CA 95460",
        aliases=("trillium cafe",),
    ),
    "mendocino-cafe": Place(
        key="mendocino-cafe",
        display_name="Mendocino Cafe",
        latitude=39.3070,
        longitude=-123.7986,
        region="mendocino-coast",
        address="10451 Lansing St, Mendocino, CA 95460",
        aliases=("mendocino cafe",),
    ),
    "luna-trattoria": Place(
        key="luna-trattoria",
        display_name="Luna Trattoria",
        latitude=39.3088,
        longitude=-123.7991,
        region="mendocino-coast",
        address="955 Ukiah St, Mendocino, CA 95460",
        aliases=("luna trattoria", "luna trattoria mendocino"),
    ),
    "point-cabrillo": Place(
        key="point-cabrillo",
        display_name="Point Cabrillo Light Station",
        latitude=39.3645,
        longitude=-123.8254,
        region="mendocino-coast-north",
        address="13800 Point Cabrillo Drive, Mendocino, CA 95460",
        aliases=(
            "point cabrillo",
            "point cabrillo light station",
            "point cabrillo parking",
            "13800 point cabrillo drive",
            "45300 lighthouse road",
        ),
    ),
    "russian-gulch": Place(
        key="russian-gulch",
        display_name="Russian Gulch State Park",
        latitude=39.3301,
        longitude=-123.8055,
        region="mendocino-coast",
        address="12301 North Highway 1, Mendocino, CA 95460",
        aliases=("russian gulch", "russian gulch state park"),
    ),
    "botanical-gardens": Place(
        key="botanical-gardens",
        display_name="Mendocino Coast Botanical Gardens",
        latitude=39.3932,
        longitude=-123.8136,
        region="fort-bragg-south",
        address="18220 North Highway 1, Fort Bragg, CA 95437",
        aliases=(
            "mendocino coast botanical gardens",
            "botanical gardens",
            "mendocino botanical gardens",
        ),
    ),
    "glass-beach": Place(
        key="glass-beach",
        display_name="Glass Beach, Fort Bragg",
        latitude=39.4520,
        longitude=-123.8132,
        region="fort-bragg",
        address="Elm St & Old Haul Rd, Fort Bragg, CA 95437",
        aliases=("glass beach", "glass beach fort bragg", "glass beach trailhead"),
    ),
    "fort-bragg": Place(
        key="fort-bragg",
        display_name="Fort Bragg",
        latitude=39.4457,
        longitude=-123.8053,
        region="fort-bragg",
        address="Fort Bragg, CA 95437",
        aliases=("fort bragg", "fort bragg downtown"),
    ),
    "mackerricher": Place(
        key="mackerricher",
        display_name="MacKerricher State Park",
        latitude=39.4904,
        longitude=-123.8042,
        region="fort-bragg-north",
        address="24100 MacKerricher Park Road, Fort Bragg, CA 95437",
        aliases=("mackerricher", "mackerricher state park", "mac kerricher"),
    ),
    "noyo-harbor": Place(
        key="noyo-harbor",
        display_name="Noyo Harbor",
        latitude=39.4182,
        longitude=-123.8051,
        region="fort-bragg-south",
        address="North Harbor Drive, Fort Bragg, CA 95437",
        aliases=("noyo harbor",),
    ),
    "princess-seafood": Place(
        key="princess-seafood",
        display_name="Princess Seafood Market & Deli",
        latitude=39.4192,
        longitude=-123.8048,
        region="fort-bragg-south",
        address="32140 North Harbor Drive, Fort Bragg, CA 95437",
        aliases=("princess seafood market", "princess seafood market & deli", "princess deli"),
    ),
    "princess-seafood-restaurant": Place(
        key="princess-seafood-restaurant",
        display_name="Princess Seafood Restaurant",
        latitude=39.4278,
        longitude=-123.8056,
        region="fort-bragg-south",
        address="32096 North Harbor Drive, Fort Bragg, CA 95437",
        aliases=("princess seafood", "princess seafood restaurant", "princess restaurant", "princess seafood noyo"),
    ),
}


def _normalize(text: str) -> str:
    return " ".join(text.lower().replace("&", " and ").replace("-", " ").split())


def _all_names() -> dict[str, str]:
    names: dict[str, str] = {}
    for key, place in PLACES.items():
        names[_normalize(place.display_name)] = key
        for alias in place.aliases:
            names[_normalize(alias)] = key
    return names


NAME_INDEX = _all_names()


def geocode(place_name: str) -> dict[str, object]:
    """Return approximate place data for a known stop."""
    normalized = _normalize(place_name)
    if normalized in NAME_INDEX:
        place = PLACES[NAME_INDEX[normalized]]
        return _place_payload(place, exact_match=True, query=place_name)

    matches = difflib.get_close_matches(normalized, NAME_INDEX.keys(), n=1, cutoff=0.72)
    if matches:
        place = PLACES[NAME_INDEX[matches[0]]]
        return _place_payload(place, exact_match=False, query=place_name)

    raise KeyError(f"Unknown place: {place_name}")


def _place_payload(place: Place, *, exact_match: bool, query: str) -> dict[str, object]:
    payload = asdict(place)
    payload["maps_query"] = place.maps_query
    payload["exact_match"] = exact_match
    payload["query"] = query
    return payload


def _haversine_miles(a: Place, b: Place) -> float:
    radius_miles = 3958.8
    lat1 = math.radians(a.latitude)
    lon1 = math.radians(a.longitude)
    lat2 = math.radians(b.latitude)
    lon2 = math.radians(b.longitude)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 2 * radius_miles * math.asin(math.sqrt(h))


def _road_profile(a: Place, b: Place) -> tuple[float, float, str]:
    regions = {a.region, b.region}
    if "redwoods" in regions:
        return 1.6, 28.0, "twisty mountain roads"
    if "bay-area-south" in regions and "east-bay" in regions:
        return 1.18, 34.0, "Bay Area freeway drive"
    if any(region in {"bay-area-south", "east-bay"} for region in regions) and any(
        region.startswith("mendocino-coast") or region.startswith("fort-bragg") for region in regions
    ):
        return 1.28, 46.0, "Bay Area to North Coast drive"
    if any(region in {"bay-area-south", "east-bay"} for region in regions) and any(
        region.startswith("ukiah") for region in regions
    ):
        return 1.24, 49.0, "Bay Area to inland Mendocino drive"
    if any(region.startswith("ukiah") for region in regions) and any(
        region.startswith("mendocino-coast") or region.startswith("fort-bragg") for region in regions
    ):
        return 1.48, 38.5, "mountain-to-coast drive via SR-20/Hwy 1"
    if any(region.startswith("fort-bragg") for region in regions) and any(region.startswith("mendocino-coast") for region in regions):
        return 1.18, 31.0, "coastal highway drive"
    if all(region.startswith("fort-bragg") or region.startswith("mendocino-coast") for region in regions):
        return 1.15, 30.0, "local coastal drive"
    if all(region.startswith("ukiah") for region in regions):
        return 1.14, 33.0, "local inland drive"
    return 1.22, 35.0, "estimated regional drive"


def get_drive_time(origin: str, destination: str) -> dict[str, object]:
    """Estimate drive time between two known places."""
    start = PLACES[geocode(origin)["key"]]
    end = PLACES[geocode(destination)["key"]]
    straight_miles = _haversine_miles(start, end)
    detour_factor, avg_speed, road_note = _road_profile(start, end)
    road_miles = straight_miles * detour_factor
    minutes = max(5, int(round((road_miles / avg_speed) * 60)))
    return {
        "origin": start.display_name,
        "destination": end.display_name,
        "minutes": minutes,
        "miles_estimate": round(road_miles, 1),
        "note": f"Estimate based on {road_note}; verify live traffic and road conditions.",
    }


def optimize_route(start: str, stops: Iterable[str], end: str | None = None) -> dict[str, object]:
    """Order stops with a nearest-neighbor heuristic to reduce backtracking."""
    start_place = PLACES[geocode(start)["key"]]
    end_place = PLACES[geocode(end)["key"]] if end else start_place
    remaining = [PLACES[geocode(stop)["key"]] for stop in stops]
    route: list[Place] = [start_place]
    current = start_place

    while remaining:
        next_place = min(
            remaining,
            key=lambda candidate: get_drive_time(current.display_name, candidate.display_name)["minutes"],
        )
        route.append(next_place)
        remaining.remove(next_place)
        current = next_place

    route.append(end_place)

    legs = []
    total_minutes = 0
    total_miles = 0.0
    for origin_place, destination_place in zip(route, route[1:]):
        leg = get_drive_time(origin_place.display_name, destination_place.display_name)
        legs.append(leg)
        total_minutes += int(leg["minutes"])
        total_miles += float(leg["miles_estimate"])

    return {
        "start": start_place.display_name,
        "end": end_place.display_name,
        "ordered_stops": [place.display_name for place in route[1:-1]],
        "legs": legs,
        "total_minutes": total_minutes,
        "total_miles_estimate": round(total_miles, 1),
        "route_link": build_route_link([place.display_name for place in route]),
        "note": "All times are estimates. Recheck Caltrans QuickMap and Google Maps before departure.",
    }


def build_route_link(stops: list[str]) -> str:
    if len(stops) < 2:
        raise ValueError("At least two stops are required to build a route link.")
    resolved = [PLACES[geocode(stop)["key"]] for stop in stops]
    origin_place = resolved[0]
    destination_place = resolved[-1]
    waypoint_places = resolved[1:-1]

    # Google Maps loop URLs with the same origin and destination can fail to open.
    # For sightseeing loops, prefer an outward chain that ends at the last real stop.
    if len(resolved) > 2 and resolved[0].key == resolved[-1].key:
        destination_place = resolved[-2]
        waypoint_places = resolved[1:-2]

    origin = quote_plus(origin_place.address or origin_place.display_name)
    destination = quote_plus(destination_place.address or destination_place.display_name)
    base = f"https://www.google.com/maps/dir/?api=1&origin={origin}&destination={destination}"
    if waypoint_places:
        waypoints = quote_plus("|".join(place.address or place.display_name for place in waypoint_places))
        base += f"&waypoints={waypoints}"
    return base


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline-friendly itinerary routing helper.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    geo_cmd = subparsers.add_parser("geocode", help="Lookup a place.")
    geo_cmd.add_argument("place_name")

    drive_cmd = subparsers.add_parser("drive", help="Estimate drive time between two places.")
    drive_cmd.add_argument("origin")
    drive_cmd.add_argument("destination")

    route_cmd = subparsers.add_parser("optimize", help="Optimize stop order.")
    route_cmd.add_argument("--start", required=True)
    route_cmd.add_argument("--end")
    route_cmd.add_argument("stops", nargs="+")

    list_cmd = subparsers.add_parser("list", help="List known places.")
    list_cmd.add_argument("--region")

    return parser


def main() -> None:
    parser = _parser()
    args = parser.parse_args()

    if args.command == "geocode":
        print(json.dumps(geocode(args.place_name), indent=2))
        return
    if args.command == "drive":
        print(json.dumps(get_drive_time(args.origin, args.destination), indent=2))
        return
    if args.command == "optimize":
        print(json.dumps(optimize_route(args.start, args.stops, args.end), indent=2))
        return
    if args.command == "list":
        places = [
            _place_payload(place, exact_match=True, query=place.display_name)
            for place in PLACES.values()
            if not args.region or place.region == args.region
        ]
        print(json.dumps(places, indent=2))
        return
    parser.error("Unknown command")


if __name__ == "__main__":
    main()
