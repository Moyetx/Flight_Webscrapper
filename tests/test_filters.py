"""Tests for the filtering and model logic (no network required)."""

import os
import tempfile
import unittest

from flightbot.filters import apply_filters
from flightbot.models import (
    Flight,
    SearchParams,
    SeatClass,
    StopPreference,
    TripType,
)
from flightbot.storage import Storage


def make_flight(airline="Delta", price=300.0, stops=0, is_best=False):
    return Flight(
        airline=airline,
        departure="8:00 AM on Wed, Jul 15",
        arrival="11:00 AM on Wed, Jul 15",
        duration="6 hr",
        stops=stops,
        price=price,
        is_best=is_best,
    )


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.flights = [
            make_flight("Delta", 300, 0, is_best=True),
            make_flight("United", 250, 1),
            make_flight("Multiple airlines", 180, 2),
            make_flight("American", 500, 0),
        ]

    def test_max_price_filter(self):
        params = SearchParams(max_price=300)
        result = apply_filters(self.flights, params)
        self.assertTrue(all(f.price <= 300 for f in result))
        self.assertEqual(len(result), 3)

    def test_min_price_filter(self):
        params = SearchParams(min_price=260)
        result = apply_filters(self.flights, params)
        self.assertEqual({f.price for f in result}, {300, 500})

    def test_nonstop_only(self):
        params = SearchParams(stops=StopPreference.NONSTOP)
        result = apply_filters(self.flights, params)
        self.assertTrue(all(f.stops == 0 for f in result))
        self.assertEqual(len(result), 2)

    def test_layover_only(self):
        params = SearchParams(stops=StopPreference.LAYOVER)
        result = apply_filters(self.flights, params)
        self.assertTrue(all(f.stops >= 1 for f in result))

    def test_airline_filter(self):
        params = SearchParams(airlines=["delta", "united"])
        result = apply_filters(self.flights, params)
        self.assertEqual({f.airline for f in result}, {"Delta", "United"})

    def test_disallow_multiple_airlines(self):
        params = SearchParams(allow_multiple_airlines=False)
        result = apply_filters(self.flights, params)
        self.assertTrue(all(not f.is_multiple_airlines for f in result))

    def test_sort_best_then_cheapest(self):
        params = SearchParams()
        result = apply_filters(self.flights, params)
        self.assertTrue(result[0].is_best)  # best flight first
        # remaining sorted ascending by price
        rest = [f.price for f in result[1:]]
        self.assertEqual(rest, sorted(rest))


class SerializationTests(unittest.TestCase):
    def test_round_trip_json(self):
        params = SearchParams(
            origin="JFK",
            destination="LAX",
            departure_date="2026-07-15",
            return_date="2026-07-22",
            trip_type=TripType.ROUND_TRIP,
            seat_class=SeatClass.BUSINESS,
            stops=StopPreference.NONSTOP,
            airlines=["Delta"],
            max_price=900,
            allow_multiple_airlines=False,
        )
        restored = SearchParams.from_json(params.to_json())
        self.assertEqual(restored.origin, "JFK")
        self.assertEqual(restored.trip_type, TripType.ROUND_TRIP)
        self.assertEqual(restored.seat_class, SeatClass.BUSINESS)
        self.assertEqual(restored.stops, StopPreference.NONSTOP)
        self.assertEqual(restored.airlines, ["Delta"])
        self.assertFalse(restored.allow_multiple_airlines)


class StorageTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.storage = Storage(self.path)

    def tearDown(self):
        os.remove(self.path)

    def test_add_list_delete(self):
        params = SearchParams(origin="JFK", destination="LAX", departure_date="2026-07-15")
        wid = self.storage.add_watch(chat_id=42, params=params, email="a@b.com")
        watches = self.storage.list_watches(42)
        self.assertEqual(len(watches), 1)
        self.assertEqual(watches[0].params.origin, "JFK")
        self.assertEqual(watches[0].email, "a@b.com")

        self.storage.update_best_price(wid, 199.0)
        self.assertEqual(self.storage.get_watch(wid).last_best_price, 199.0)

        self.assertTrue(self.storage.delete_watch(wid, 42))
        self.assertEqual(self.storage.list_watches(42), [])


if __name__ == "__main__":
    unittest.main()
