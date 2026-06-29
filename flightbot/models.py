"""Data models for search parameters and flight results."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Optional


class TripType(str, Enum):
    ONE_WAY = "one-way"
    ROUND_TRIP = "round-trip"


class StopPreference(str, Enum):
    ANY = "any"            # no constraint on stops
    NONSTOP = "nonstop"    # direct flights only
    LAYOVER = "layover"    # only flights that have at least one layover


class SeatClass(str, Enum):
    ECONOMY = "economy"
    PREMIUM_ECONOMY = "premium-economy"
    BUSINESS = "business"
    FIRST = "first"


@dataclass
class SearchParams:
    """All the parameters a user can choose to refine a flight search."""

    origin: str = ""                 # IATA code, e.g. "JFK"
    destination: str = ""            # IATA code, e.g. "LAX"
    departure_date: str = ""         # YYYY-MM-DD
    return_date: Optional[str] = None  # YYYY-MM-DD (round-trip only)
    trip_type: TripType = TripType.ONE_WAY

    adults: int = 1
    children: int = 0
    seat_class: SeatClass = SeatClass.ECONOMY

    # Filtering preferences applied to the scraped results.
    stops: StopPreference = StopPreference.ANY
    min_price: Optional[float] = None
    max_price: Optional[float] = None

    # Airline filtering. `airlines` is a list of substrings to match against
    # the airline name (case-insensitive). Empty list = any airline.
    airlines: list[str] = field(default_factory=list)
    # If False, the bot only keeps results operated by a single airline
    # (rejects "Multiple airlines" combined itineraries).
    allow_multiple_airlines: bool = True

    # ---- serialization helpers ------------------------------------------
    def to_dict(self) -> dict:
        data = asdict(self)
        data["trip_type"] = self.trip_type.value
        data["stops"] = self.stops.value
        data["seat_class"] = self.seat_class.value
        return data

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "SearchParams":
        data = dict(data)
        if "trip_type" in data:
            data["trip_type"] = TripType(data["trip_type"])
        if "stops" in data:
            data["stops"] = StopPreference(data["stops"])
        if "seat_class" in data:
            data["seat_class"] = SeatClass(data["seat_class"])
        return cls(**data)

    @classmethod
    def from_json(cls, raw: str) -> "SearchParams":
        return cls.from_dict(json.loads(raw))

    def human_summary(self) -> str:
        """A short, readable description of the search."""
        lines = [
            f"✈️ {self.origin or '?'} → {self.destination or '?'}",
            f"\U0001f4c5 Depart: {self.departure_date or '?'}",
        ]
        if self.trip_type == TripType.ROUND_TRIP and self.return_date:
            lines.append(f"\U0001f504 Return: {self.return_date}")
        lines.append(f"\U0001f465 Passengers: {self.adults} adult(s)" +
                     (f", {self.children} child(ren)" if self.children else ""))
        lines.append(f"\U0001f4ba Class: {self.seat_class.value}")
        stops_label = {
            StopPreference.ANY: "any",
            StopPreference.NONSTOP: "nonstop only",
            StopPreference.LAYOVER: "with layovers",
        }[self.stops]
        lines.append(f"\U0001f6eb Stops: {stops_label}")
        if self.airlines:
            lines.append(f"\U0001f3e2 Airlines: {', '.join(self.airlines)}")
        if not self.allow_multiple_airlines:
            lines.append("⛔ No multi-airline itineraries")
        price_bits = []
        if self.min_price is not None:
            price_bits.append(f"min ${self.min_price:.0f}")
        if self.max_price is not None:
            price_bits.append(f"max ${self.max_price:.0f}")
        if price_bits:
            lines.append(f"\U0001f4b0 Price: {', '.join(price_bits)}")
        return "\n".join(lines)


@dataclass
class Flight:
    """A single normalized flight result."""

    airline: str
    departure: str
    arrival: str
    duration: str
    stops: int
    price: float
    currency: str = "USD"
    is_best: bool = False

    @property
    def is_multiple_airlines(self) -> bool:
        return "multiple" in self.airline.lower()

    def human_line(self) -> str:
        star = "⭐ " if self.is_best else ""
        stops_label = "nonstop" if self.stops == 0 else (
            "1 stop" if self.stops == 1 else f"{self.stops} stops")
        price = f"${self.price:.0f}" if self.price else "price n/a"
        return (
            f"{star}{self.airline} — {price}\n"
            f"   \U0001f6eb {self.departure}  →  \U0001f6ec {self.arrival}\n"
            f"   ⏱ {self.duration} · {stops_label}"
        )
