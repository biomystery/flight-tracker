"""Adapter for manually-captured Skyscanner results.

Workflow
--------
1. Go to skyscanner.com, search LAX → NKG round-trip.
2. Filter to "1 stop" on both legs.
3. Fill in a copy of data/raw/template_manual.json
   (e.g. data/raw/ss_2026-05-21.json), set "source": "skyscanner_manual".
4. Run:
   python -m src.main ingest --source skyscanner_manual --input data/raw/ss_2026-05-21.json

Tips for Skyscanner:
- Skyscanner sometimes shows "self-transfer" itineraries — these may not have
  baggage through-check. Note in the "notes" field and set same_ticket_flag="no".
- The displayed price is usually per-person, total for economy round-trip.
- Duration shown as "15h 20m" → 920 minutes.
- "Operated by" info appears when you click the result detail.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from adapters.base import BaseAdapter
from adapters._template_parser import parse_template_json
from src.schema import FlightObservation


class SkyscannerManualAdapter(BaseAdapter):
    name = "skyscanner_manual"

    def parse(
        self,
        raw_input: Optional[Path | str] = None,
        **kwargs,
    ) -> list[FlightObservation]:
        if raw_input is None:
            raise ValueError("--input <path> is required for skyscanner_manual adapter")
        return parse_template_json(raw_input, default_source="skyscanner_manual")
