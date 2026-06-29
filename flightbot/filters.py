"""Apply user-chosen filters to a list of scraped flights."""

from __future__ import annotations

from typing import List

from .models import Flight, SearchParams, StopPreference


def _matches_airline(flight: Flight, params: SearchParams) -> bool:
    # Reject combined multi-airline itineraries if not allowed.
    if not params.allow_multiple_airlines and flight.is_multiple_airlines:
        return False
    # If specific airlines were requested, the flight must match one of them.
    if params.airlines:
        name = flight.airline.lower()
        return any(a.lower().strip() in name for a in params.airlines if a.strip())
    return True


def _matches_stops(flight: Flight, params: SearchParams) -> bool:
    if params.stops == StopPreference.NONSTOP:
        return flight.stops == 0
    if params.stops == StopPreference.LAYOVER:
        return flight.stops >= 1
    return True


def _matches_price(flight: Flight, params: SearchParams) -> bool:
    # Treat unknown prices (0.0) as passing so we don't silently drop them.
    if flight.price <= 0:
        return True
    if params.min_price is not None and flight.price < params.min_price:
        return False
    if params.max_price is not None and flight.price > params.max_price:
        return False
    return True


def apply_filters(flights: List[Flight], params: SearchParams) -> List[Flight]:
    """Return only the flights that satisfy every chosen filter, cheapest first."""
    filtered = [
        f
        for f in flights
        if _matches_airline(f, params)
        and _matches_stops(f, params)
        and _matches_price(f, params)
    ]
    # Best flights first, then by price ascending (unknown prices last).
    filtered.sort(key=lambda f: (not f.is_best, f.price if f.price > 0 else float("inf")))
    return filtered
