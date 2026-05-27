"""Normalized flight observation schema."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from datetime import date, datetime

SCHEMA_FIELDS = [
    "record_id",
    "observation_ts",
    "booking_day",
    "days_before_departure",
    "source",
    "origin",
    "destination",
    "departure_date",
    "return_date",
    "stay_length",
    "price_total_usd",
    "currency_original",
    "price_original",
    "airline_marketing",
    "airline_operating",
    "stops_outbound",
    "stops_inbound",
    "stop_airports_outbound",
    "stop_airports_inbound",
    "duration_outbound_minutes",
    "duration_inbound_minutes",
    "single_airline_flag",
    "same_ticket_flag",
    "cabin",
    "baggage_info",
    "fare_class",
    "booking_url_or_reference",
    "notes",
    "raw_payload_path",
]

_INT_FIELDS = {
    "stay_length", "stops_outbound", "stops_inbound",
    "duration_outbound_minutes", "duration_inbound_minutes",
    "days_before_departure",
}
_FLOAT_FIELDS = {"price_total_usd", "price_original"}


@dataclass
class FlightObservation:
    # --- Required ---
    observation_ts: str         # ISO-8601, local tz preferred
    source: str                 # adapter name
    origin: str                 # IATA origin
    destination: str            # IATA destination
    departure_date: str         # YYYY-MM-DD
    return_date: str            # YYYY-MM-DD
    stay_length: int            # days
    price_total_usd: float      # round-trip total in USD

    # --- Optional source fields ---
    currency_original: str = "USD"
    price_original: float = 0.0
    airline_marketing: str = ""
    airline_operating: str = ""     # comma-sep when multiple segments differ
    stops_outbound: int = -1        # -1 = unknown
    stops_inbound: int = -1
    stop_airports_outbound: str = ""    # comma-sep IATA codes
    stop_airports_inbound: str = ""
    duration_outbound_minutes: int = -1
    duration_inbound_minutes: int = -1
    single_airline_flag: str = "unknown"    # yes / no / unknown
    same_ticket_flag: str = "unknown"
    cabin: str = "economy"
    baggage_info: str = ""
    fare_class: str = ""
    booking_url_or_reference: str = ""
    notes: str = ""
    raw_payload_path: str = ""

    # --- Derived (populated in __post_init__ when empty/default) ---
    booking_day: str = ""           # date portion of observation_ts
    days_before_departure: int = -1
    record_id: str = ""             # sha256-based dedup key

    def __post_init__(self) -> None:
        if not self.price_original:
            self.price_original = self.price_total_usd
        if not self.booking_day:
            self._derive_booking_day()
        if self.days_before_departure == -1:
            self._derive_days_before()
        if not self.record_id:
            self.record_id = self._compute_hash()

    def _derive_booking_day(self) -> None:
        try:
            self.booking_day = datetime.fromisoformat(self.observation_ts).date().isoformat()
        except (ValueError, TypeError, AttributeError):
            self.booking_day = ""

    def _derive_days_before(self) -> None:
        try:
            dep = date.fromisoformat(self.departure_date)
            book = date.fromisoformat(self.booking_day)
            self.days_before_departure = (dep - book).days
        except (ValueError, TypeError):
            self.days_before_departure = -1

    def _compute_hash(self) -> str:
        key = "|".join([
            self.source,
            self.origin,
            self.destination,
            self.departure_date,
            self.return_date,
            f"{self.price_total_usd:.2f}",
            self.airline_marketing,
            self.booking_day,
            str(self.stops_outbound),
            str(self.stops_inbound),
        ])
        return hashlib.sha256(key.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        return {k: d[k] for k in SCHEMA_FIELDS}

    def validate(self) -> list[str]:
        issues: list[str] = []
        if self.price_total_usd <= 0:
            issues.append(f"price_total_usd={self.price_total_usd} is not positive")
        if not self.departure_date:
            issues.append("departure_date is empty")
        if not self.return_date:
            issues.append("return_date is empty")
        if not self.airline_marketing:
            issues.append("airline_marketing is empty")
        return issues


def from_dict(d: dict) -> FlightObservation:
    """Reconstruct a FlightObservation from a dict (e.g. loaded from CSV/SQLite)."""
    kwargs: dict = {}
    for field in SCHEMA_FIELDS:
        val = d.get(field)
        if val is None or val == "":
            if field in _INT_FIELDS:
                val = -1
            elif field in _FLOAT_FIELDS:
                val = 0.0
            else:
                val = ""
        else:
            if field in _INT_FIELDS:
                try:
                    val = int(float(val))
                except (ValueError, TypeError):
                    val = -1
            elif field in _FLOAT_FIELDS:
                try:
                    val = float(val)
                except (ValueError, TypeError):
                    val = 0.0
        kwargs[field] = val

    # Remove derived fields from kwargs so __post_init__ can decide whether to recompute.
    # We pass them explicitly so they override the defaults when already populated.
    obs = FlightObservation(
        observation_ts=kwargs.get("observation_ts", ""),
        source=kwargs.get("source", ""),
        origin=kwargs.get("origin", ""),
        destination=kwargs.get("destination", ""),
        departure_date=kwargs.get("departure_date", ""),
        return_date=kwargs.get("return_date", ""),
        stay_length=kwargs.get("stay_length", 0),
        price_total_usd=kwargs.get("price_total_usd", 0.0),
        currency_original=kwargs.get("currency_original", "USD"),
        price_original=kwargs.get("price_original", 0.0),
        airline_marketing=kwargs.get("airline_marketing", ""),
        airline_operating=kwargs.get("airline_operating", ""),
        stops_outbound=kwargs.get("stops_outbound", -1),
        stops_inbound=kwargs.get("stops_inbound", -1),
        stop_airports_outbound=kwargs.get("stop_airports_outbound", ""),
        stop_airports_inbound=kwargs.get("stop_airports_inbound", ""),
        duration_outbound_minutes=kwargs.get("duration_outbound_minutes", -1),
        duration_inbound_minutes=kwargs.get("duration_inbound_minutes", -1),
        single_airline_flag=kwargs.get("single_airline_flag", "unknown"),
        same_ticket_flag=kwargs.get("same_ticket_flag", "unknown"),
        cabin=kwargs.get("cabin", "economy"),
        baggage_info=kwargs.get("baggage_info", ""),
        fare_class=kwargs.get("fare_class", ""),
        booking_url_or_reference=kwargs.get("booking_url_or_reference", ""),
        notes=kwargs.get("notes", ""),
        raw_payload_path=kwargs.get("raw_payload_path", ""),
        booking_day=kwargs.get("booking_day", ""),
        days_before_departure=kwargs.get("days_before_departure", -1),
        record_id=kwargs.get("record_id", ""),
    )
    return obs
