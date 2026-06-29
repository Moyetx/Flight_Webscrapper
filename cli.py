#!/usr/bin/env python3
"""Command-line flight search — try the scraper without Telegram.

Example:
    python cli.py --from JFK --to LAX --date 2026-07-15 \
        --max-price 400 --stops nonstop --airlines "Delta,United"
"""

from __future__ import annotations

import argparse
import sys

from flightbot.config import load_config
from flightbot.filters import apply_filters
from flightbot.models import SearchParams, SeatClass, StopPreference, TripType
from flightbot.scraper import ScraperError, search_flights


def build_params(args: argparse.Namespace) -> SearchParams:
    params = SearchParams(
        origin=args.origin,
        destination=args.destination,
        departure_date=args.date,
        return_date=args.return_date,
        trip_type=TripType.ROUND_TRIP if args.return_date else TripType.ONE_WAY,
        adults=args.adults,
        seat_class=SeatClass(args.seat),
        stops=StopPreference(args.stops),
        max_price=args.max_price,
        min_price=args.min_price,
        allow_multiple_airlines=not args.single_airline,
    )
    if args.airlines:
        params.airlines = [a.strip() for a in args.airlines.split(",") if a.strip()]
    return params


def main() -> int:
    parser = argparse.ArgumentParser(description="Search flights from the command line.")
    parser.add_argument("--from", dest="origin", required=True, help="Origin IATA, e.g. JFK")
    parser.add_argument("--to", dest="destination", required=True, help="Destination IATA, e.g. LAX")
    parser.add_argument("--date", required=True, help="Departure date YYYY-MM-DD")
    parser.add_argument("--return-date", dest="return_date", help="Return date YYYY-MM-DD")
    parser.add_argument("--adults", type=int, default=1)
    parser.add_argument("--seat", default="economy",
                        choices=[s.value for s in SeatClass])
    parser.add_argument("--stops", default="any",
                        choices=[s.value for s in StopPreference])
    parser.add_argument("--max-price", dest="max_price", type=float)
    parser.add_argument("--min-price", dest="min_price", type=float)
    parser.add_argument("--airlines", help="Comma-separated airline names")
    parser.add_argument("--single-airline", action="store_true",
                        help="Reject multi-airline itineraries")
    args = parser.parse_args()

    config = load_config()
    params = build_params(args)
    print(params.human_summary())
    print("\nSearching…\n")
    try:
        flights = search_flights(params, fetch_mode=config.scraper_fetch_mode)
    except ScraperError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    matches = apply_filters(flights, params)
    if not matches:
        print("No flights matched your filters.")
        return 0
    print(f"Found {len(matches)} matching flight(s):\n")
    for flight in matches:
        print(flight.human_line())
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
