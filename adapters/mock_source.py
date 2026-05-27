"""Mock source adapter — generates realistic synthetic price data.

Useful for:
- Development and testing without touching any live website
- Simulating historical booking data to populate the price surface
- Demonstrating the full pipeline end-to-end

Price model:
- Each airline has a base price.
- Departure date adds a small premium (peak weeks cost more).
- Days-before-departure applies a factor (book early → cheaper, last-minute → expensive).
- Deterministic noise keyed on (booking_day, departure, stay, airline) gives stable,
  reproducible prices when the same day is ingested twice.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from adapters.base import BaseAdapter
from src.schema import FlightObservation

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Airline definitions
# ---------------------------------------------------------------------------
AIRLINES = {
    "Air China": {
        "iata": "CA",
        "stop_out": "PEK",
        "stop_in": "PEK",
        "dur_out": 840,
        "dur_in": 780,
        "base": 880,
        "baggage": "1 checked bag included",
        "fare_class": "Y",
    },
    "China Eastern": {
        "iata": "MU",
        "stop_out": "PVG",
        "stop_in": "PVG",
        "dur_out": 870,
        "dur_in": 810,
        "base": 850,
        "baggage": "1 checked bag included",
        "fare_class": "M",
    },
    "China Southern": {
        "iata": "CZ",
        "stop_out": "CAN",
        "stop_in": "CAN",
        "dur_out": 900,
        "dur_in": 840,
        "base": 870,
        "baggage": "1 checked bag included",
        "fare_class": "Q",
    },
    "United": {
        "iata": "UA",
        "stop_out": "NRT",
        "stop_in": "NRT",
        "dur_out": 960,
        "dur_in": 900,
        "base": 950,
        "baggage": "no free checked bag (basic economy)",
        "fare_class": "N",
    },
}

DEPARTURE_DATES = [date(2026, 6, d) for d in range(24, 31)]
# Premium (USD) added to base price per departure date index
DEPARTURE_PREMIUMS = [0, 15, 25, 40, 55, 65, 80]
STAY_LENGTHS = [28, 29, 30, 31, 32]


def _days_before_factor(days: int) -> float:
    """Price multiplier as a function of how far in advance you book."""
    if days > 90:
        return 0.93
    if days > 60:
        return 1.00
    if days > 45:
        return 1.05
    if days > 30:
        return 1.12
    if days > 14:
        return 1.22
    return 1.40


def _noise(seed_key: str, amplitude: float = 0.06) -> float:
    """Deterministic ±amplitude noise from a string seed."""
    h = int(hashlib.md5(seed_key.encode()).hexdigest(), 16)
    return ((h % 1000) / 1000.0 - 0.5) * 2 * amplitude


def _compute_price(base: float, premium: float, factor: float, seed_key: str) -> float:
    noise = _noise(seed_key)
    return round((base + premium) * factor * (1 + noise), 2)


# ---------------------------------------------------------------------------
# Bad records (intentionally fail filters — used in tests)
# ---------------------------------------------------------------------------

def _bad_records(obs_ts: str) -> list[FlightObservation]:
    dep = date(2026, 6, 24)
    ret30 = (dep + timedelta(days=30)).isoformat()

    return [
        # Direct flight (0 stops)
        FlightObservation(
            observation_ts=obs_ts, source="mock", origin="LAX", destination="NKG",
            departure_date=dep.isoformat(), return_date=ret30,
            stay_length=30, price_total_usd=1200.0,
            airline_marketing="Air China", airline_operating="Air China",
            stops_outbound=0, stops_inbound=0,
            single_airline_flag="yes", same_ticket_flag="yes",
            notes="[test] direct flight should be filtered",
        ),
        # 2-stop itinerary
        FlightObservation(
            observation_ts=obs_ts, source="mock", origin="LAX", destination="NKG",
            departure_date=dep.isoformat(), return_date=ret30,
            stay_length=30, price_total_usd=700.0,
            airline_marketing="China Eastern", airline_operating="China Eastern",
            stops_outbound=2, stops_inbound=2,
            single_airline_flag="yes", same_ticket_flag="yes",
            notes="[test] 2-stop should be filtered",
        ),
        # Mixed airline
        FlightObservation(
            observation_ts=obs_ts, source="mock", origin="LAX", destination="NKG",
            departure_date=dep.isoformat(), return_date=ret30,
            stay_length=30, price_total_usd=800.0,
            airline_marketing="United+Air China", airline_operating="United/Air China",
            stops_outbound=1, stops_inbound=1,
            single_airline_flag="no", same_ticket_flag="no",
            notes="[test] mixed airline should be filtered",
        ),
        # Wrong stay length
        FlightObservation(
            observation_ts=obs_ts, source="mock", origin="LAX", destination="NKG",
            departure_date=dep.isoformat(),
            return_date=(dep + timedelta(days=25)).isoformat(),
            stay_length=25, price_total_usd=750.0,
            airline_marketing="Air China", airline_operating="Air China",
            stops_outbound=1, stops_inbound=1,
            single_airline_flag="yes", same_ticket_flag="yes",
            notes="[test] 25-day stay should be filtered",
        ),
    ]


# ---------------------------------------------------------------------------
# Adapter
# ---------------------------------------------------------------------------

class MockSource(BaseAdapter):
    name = "mock"

    def parse(
        self,
        raw_input: Optional[Path | str] = None,
        booking_date: Optional[date] = None,
        days_back: int = 0,
        include_bad_records: bool = True,
    ) -> list[FlightObservation]:
        """Generate synthetic observations.

        Args:
            raw_input: ignored (mock has no file input)
            booking_date: treat as "today" for price generation; defaults to real today
            days_back: also generate historical observations back this many days
            include_bad_records: add a small set of intentionally invalid records
        """
        today = booking_date or date.today()
        booking_days = [today - timedelta(days=i) for i in range(days_back, -1, -1)]

        observations: list[FlightObservation] = []

        if include_bad_records:
            obs_ts = datetime(today.year, today.month, today.day, 10, 0, 0).isoformat()
            observations.extend(_bad_records(obs_ts))

        for bday in booking_days:
            obs_ts = datetime(bday.year, bday.month, bday.day, 10, 0, 0).isoformat()

            for dep_idx, dep_date in enumerate(DEPARTURE_DATES):
                days_before = (dep_date - bday).days
                if days_before < 0:
                    continue

                factor = _days_before_factor(days_before)
                premium = DEPARTURE_PREMIUMS[dep_idx]

                for stay in STAY_LENGTHS:
                    ret_date = dep_date + timedelta(days=stay)

                    for airline_name, al in AIRLINES.items():
                        seed = f"{bday}|{dep_date}|{stay}|{airline_name}"
                        price = _compute_price(al["base"], premium, factor, seed)

                        obs = FlightObservation(
                            observation_ts=obs_ts,
                            source="mock",
                            origin="LAX",
                            destination="NKG",
                            departure_date=dep_date.isoformat(),
                            return_date=ret_date.isoformat(),
                            stay_length=stay,
                            price_total_usd=price,
                            currency_original="USD",
                            price_original=price,
                            airline_marketing=airline_name,
                            airline_operating=airline_name,
                            stops_outbound=1,
                            stops_inbound=1,
                            stop_airports_outbound=al["stop_out"],
                            stop_airports_inbound=al["stop_in"],
                            duration_outbound_minutes=al["dur_out"],
                            duration_inbound_minutes=al["dur_in"],
                            single_airline_flag="yes",
                            same_ticket_flag="yes",
                            cabin="economy",
                            baggage_info=al["baggage"],
                            fare_class=al["fare_class"],
                            booking_url_or_reference=(
                                f"https://mock.example.com/{al['iata']}/"
                                f"{dep_date}_{ret_date}"
                            ),
                            notes="mock data",
                        )
                        observations.append(obs)

        logger.info(
            f"[mock] Generated {len(observations)} observations "
            f"({len(booking_days)} booking day(s))"
        )

        # Optionally persist raw payload
        raw_dir = Path("data/raw")
        raw_dir.mkdir(parents=True, exist_ok=True)
        payload_path = raw_dir / f"mock_{today.isoformat()}.json"
        payload = [o.to_dict() for o in observations]
        payload_path.write_text(
            json.dumps(payload, indent=2, default=str), encoding="utf-8"
        )
        for obs in observations:
            obs.raw_payload_path = str(payload_path)

        return observations
