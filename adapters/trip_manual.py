"""Adapter for manually-captured Trip.com results.

Workflow
--------
1. Go to trip.com, search LAX → NKG round-trip.
2. For each result you want to record, fill in data/raw/template_manual.json
   (copy the template and rename it, e.g. data/raw/trip_2026-05-21.json).
3. Set "source": "trip_manual" in the JSON.
4. Run:
   python -m src.main ingest --source trip_manual --input data/raw/trip_2026-05-21.json

Tips for filling in the template from Trip.com:
- price_total_usd: the total round-trip price shown (if in CNY, convert manually)
- stops_outbound / stops_inbound: read from the "1 stop" label
- stop_airports_outbound / stop_airports_inbound: the layover airport code
- duration_outbound_minutes: convert "14h 30m" → 870
- airline_marketing: the airline name shown in the card header
- single_airline_flag: "yes" if the same airline operates both legs, "no" if mixed
- booking_url_or_reference: copy the URL from the "Book" button
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from adapters.base import BaseAdapter
from adapters._template_parser import parse_template_json
from src.schema import FlightObservation


class TripManualAdapter(BaseAdapter):
    name = "trip_manual"

    def parse(
        self,
        raw_input: Optional[Path | str] = None,
        **kwargs,
    ) -> list[FlightObservation]:
        if raw_input is None:
            raise ValueError("--input <path> is required for trip_manual adapter")
        return parse_template_json(raw_input, default_source="trip_manual")
