"""Flight scraping layer.

Wraps the `fast-flights` library, which scrapes Google Flights, and normalizes
its output into our `Flight` model. Includes defensive parsing and a clear
error type so callers can show friendly messages.
"""

from __future__ import annotations

import logging
import re
from typing import List

from .models import Flight, SearchParams, TripType

logger = logging.getLogger(__name__)


class ScraperError(RuntimeError):
    """Raised when flights could not be fetched."""


def _parse_price(raw) -> float:
    """Turn a price like '$1,234' or 1234 into a float. Returns 0 if unknown."""
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    digits = re.sub(r"[^\d.]", "", str(raw))
    if not digits:
        return 0.0
    try:
        return float(digits)
    except ValueError:
        return 0.0


def _parse_stops(raw) -> int:
    """Normalize the stops field to an int."""
    if raw is None:
        return 0
    if isinstance(raw, int):
        return max(raw, 0)
    text = str(raw).lower()
    if "non" in text or "direct" in text:
        return 0
    match = re.search(r"\d+", text)
    return int(match.group()) if match else 0


def search_flights(params: SearchParams, fetch_mode: str = "fallback") -> List[Flight]:
    """Scrape flights for the given parameters.

    Raises ScraperError on failure. Filtering by price/airline/stops is applied
    separately by `flightbot.filters.apply_filters`.
    """
    try:
        from fast_flights import FlightData, Passengers, get_flights
    except ImportError as exc:  # pragma: no cover - import guard
        raise ScraperError(
            "The 'fast-flights' package is not installed. "
            "Run: pip install -r requirements.txt"
        ) from exc

    if not params.origin or not params.destination or not params.departure_date:
        raise ScraperError("Origin, destination and departure date are required.")

    flight_data = [
        FlightData(
            date=params.departure_date,
            from_airport=params.origin.upper(),
            to_airport=params.destination.upper(),
        )
    ]
    trip = "one-way"
    if params.trip_type == TripType.ROUND_TRIP and params.return_date:
        trip = "round-trip"
        flight_data.append(
            FlightData(
                date=params.return_date,
                from_airport=params.destination.upper(),
                to_airport=params.origin.upper(),
            )
        )

    try:
        result = get_flights(
            flight_data=flight_data,
            trip=trip,
            seat=params.seat_class.value,
            passengers=Passengers(
                adults=params.adults,
                children=params.children,
                infants_in_seat=0,
                infants_on_lap=0,
            ),
            fetch_mode=fetch_mode,
        )
    except Exception as exc:  # noqa: BLE001 - surface any scraper failure
        logger.exception("Flight scrape failed")
        raise ScraperError(f"Could not fetch flights: {exc}") from exc

    flights: List[Flight] = []
    for item in getattr(result, "flights", []) or []:
        flights.append(
            Flight(
                airline=str(getattr(item, "name", "") or "Unknown"),
                departure=str(getattr(item, "departure", "") or ""),
                arrival=str(getattr(item, "arrival", "") or ""),
                duration=str(getattr(item, "duration", "") or ""),
                stops=_parse_stops(getattr(item, "stops", 0)),
                price=_parse_price(getattr(item, "price", None)),
                is_best=bool(getattr(item, "is_best", False)),
            )
        )

    if not flights:
        raise ScraperError(
            "No flights were returned. The route/date may be invalid, or the "
            "source is temporarily blocking requests. Try again later."
        )
    return flights
