"""Adapter for manually-captured Google Flights results.

Workflow
--------
1. Go to Google Flights, search LAX → NKG round-trip, economy, 1 adult.
2. Sort by price. For each option you want to record, fill in a copy of
   data/raw/template_manual.json (rename to e.g. data/raw/gf_2026-05-21.json).
3. Set "source": "google_flights_manual" in the JSON.
4. Run:
   python -m src.main ingest --source google_flights_manual --input data/raw/gf_2026-05-21.json

Tips for filling in from Google Flights:
- The price shown is the total round-trip cost.
- Click a result to expand and see the layover airport.
- Duration is shown as "14 hr 30 min" → 870 minutes.
- "Marketed by" vs "Operated by" labels tell you the airline distinction.
- If Google shows a mix of carriers across legs, set single_airline_flag to "no".
- same_ticket_flag: Google usually shows "Separate tickets" warning when it's "no".
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from adapters.base import BaseAdapter
from adapters._template_parser import parse_template_json
from src.schema import FlightObservation


class GoogleFlightsManualAdapter(BaseAdapter):
    name = "google_flights_manual"

    def parse(
        self,
        raw_input: Optional[Path | str] = None,
        **kwargs,
    ) -> list[FlightObservation]:
        if raw_input is None:
            raise ValueError("--input <path> is required for google_flights_manual adapter")
        return parse_template_json(raw_input, default_source="google_flights_manual")
