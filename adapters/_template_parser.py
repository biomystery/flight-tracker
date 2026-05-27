"""Shared JSON-template parser used by all manual adapters.

Manual workflow
---------------
1. Search on the flight website.
2. Copy the results you want to record into the template JSON.
3. Run:  python -m src.main ingest --source trip_manual --input data/raw/trip_YYYY-MM-DD.json
4. The parser normalises the data and writes it to the database.

The template schema is deliberately simple so it can be filled in by hand.
See data/raw/template_manual.json for a filled example.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Optional

from src.schema import FlightObservation

logger = logging.getLogger(__name__)

# Fields in each result entry that are optional
_OPTIONAL_RESULT_FIELDS = {
    "currency_original", "price_original", "airline_operating",
    "stop_airports_outbound", "stop_airports_inbound",
    "duration_outbound_minutes", "duration_inbound_minutes",
    "single_airline_flag", "same_ticket_flag",
    "cabin", "baggage_info", "fare_class",
    "booking_url_or_reference", "notes",
}


def parse_template_json(
    raw_input: Path | str,
    default_source: str = "manual",
) -> list[FlightObservation]:
    """Parse a filled-in template JSON file into FlightObservation list."""
    path = Path(raw_input)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    source = data.get("source", default_source)
    captured_at = data.get("captured_at", datetime.now().isoformat())
    search_params = data.get("search_params", {})
    results = data.get("results", [])

    if not results:
        logger.warning(f"No results found in {path}")
        return []

    default_departure = search_params.get("departure_date", "")
    default_return = search_params.get("return_date", "")
    default_origin = search_params.get("origin", "LAX")
    default_dest = search_params.get("destination", "NKG")

    observations: list[FlightObservation] = []
    for i, r in enumerate(results):
        try:
            dep = r.get("departure_date") or default_departure
            ret = r.get("return_date") or default_return

            # Compute stay_length if not given
            stay = r.get("stay_length")
            if stay is None or stay == "":
                try:
                    stay = (
                        date.fromisoformat(ret) - date.fromisoformat(dep)
                    ).days
                except (ValueError, TypeError):
                    stay = -1
            stay = int(stay)

            # Infer single_airline_flag if not provided
            single_flag = r.get("single_airline_flag", "unknown")
            mkt = r.get("airline_marketing", "")
            op = r.get("airline_operating", mkt)
            if single_flag == "unknown" and mkt and op:
                # If both are specified and equal, treat as single airline
                if mkt.strip().lower() == op.strip().lower():
                    single_flag = "yes"

            obs = FlightObservation(
                observation_ts=captured_at,
                source=source,
                origin=r.get("origin", default_origin),
                destination=r.get("destination", default_dest),
                departure_date=dep,
                return_date=ret,
                stay_length=stay,
                price_total_usd=float(r["price_total_usd"]),
                currency_original=r.get("currency_original", "USD"),
                price_original=float(r.get("price_original") or r["price_total_usd"]),
                airline_marketing=mkt,
                airline_operating=op,
                stops_outbound=int(r.get("stops_outbound", -1)),
                stops_inbound=int(r.get("stops_inbound", -1)),
                stop_airports_outbound=r.get("stop_airports_outbound", ""),
                stop_airports_inbound=r.get("stop_airports_inbound", ""),
                duration_outbound_minutes=int(r.get("duration_outbound_minutes") or -1),
                duration_inbound_minutes=int(r.get("duration_inbound_minutes") or -1),
                single_airline_flag=single_flag,
                same_ticket_flag=r.get("same_ticket_flag", "unknown"),
                cabin=r.get("cabin", "economy"),
                baggage_info=r.get("baggage_info", ""),
                fare_class=r.get("fare_class", ""),
                booking_url_or_reference=r.get("booking_url_or_reference", ""),
                notes=r.get("notes", ""),
                raw_payload_path=str(path),
            )
            observations.append(obs)
        except (KeyError, ValueError, TypeError) as e:
            logger.error(f"Skipping result #{i} in {path}: {e}")

    logger.info(f"Parsed {len(observations)} observation(s) from {path}")
    return observations
