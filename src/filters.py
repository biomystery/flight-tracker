"""Strict filter logic for LAX→NKG constraints."""
from __future__ import annotations

from src.schema import FlightObservation


def passes_filter(
    obs: FlightObservation,
    stops_outbound: int = 1,
    stops_inbound: int = 1,
    stay_min: int = 28,
    stay_max: int = 32,
    require_single_airline: bool = True,
    include_unknown_airline: bool = False,
) -> tuple[bool, str]:
    """Return (passes, rejection_reason).

    rejection_reason is '' when passes is True.
    """
    reasons: list[str] = []

    # Round-trip check
    if not obs.return_date:
        reasons.append("no return_date (not round-trip)")

    # Stop count
    if obs.stops_outbound != stops_outbound:
        reasons.append(
            f"stops_outbound={obs.stops_outbound} (need {stops_outbound})"
        )
    if obs.stops_inbound != stops_inbound:
        reasons.append(
            f"stops_inbound={obs.stops_inbound} (need {stops_inbound})"
        )

    # Stay length
    if not (stay_min <= obs.stay_length <= stay_max):
        reasons.append(
            f"stay_length={obs.stay_length} (need {stay_min}–{stay_max})"
        )

    # Single airline
    if require_single_airline:
        if obs.single_airline_flag == "no":
            reasons.append("mixed airlines (single_airline_flag=no)")
        elif obs.single_airline_flag == "unknown":
            if not include_unknown_airline:
                reasons.append("airline ambiguous (unknown, excluded by default)")

    if reasons:
        return False, "; ".join(reasons)
    return True, ""


def apply_filter(
    observations: list[FlightObservation],
    **filter_kwargs,
) -> tuple[list[FlightObservation], list[tuple[FlightObservation, str]]]:
    """Split observations into (passed, rejected) lists.

    rejected entries are (obs, reason) tuples.
    """
    passed: list[FlightObservation] = []
    rejected: list[tuple[FlightObservation, str]] = []
    for obs in observations:
        ok, reason = passes_filter(obs, **filter_kwargs)
        if ok:
            passed.append(obs)
        else:
            rejected.append((obs, reason))
    return passed, rejected


def filter_kwargs_from_config(config: dict) -> dict:
    f = config.get("filters", {})
    return {
        "stops_outbound": f.get("stops_outbound", 1),
        "stops_inbound": f.get("stops_inbound", 1),
        "stay_min": f.get("stay_min", 28),
        "stay_max": f.get("stay_max", 32),
        "require_single_airline": f.get("require_single_airline", True),
        "include_unknown_airline": f.get("include_unknown_airline", False),
    }
