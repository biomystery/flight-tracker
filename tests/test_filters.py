"""Tests for filtering logic."""
import pytest
from src.schema import FlightObservation
from src.filters import passes_filter, apply_filter


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _obs(**overrides) -> FlightObservation:
    defaults = dict(
        observation_ts="2026-05-21T10:00:00",
        source="test",
        origin="LAX",
        destination="NKG",
        departure_date="2026-06-24",
        return_date="2026-07-24",
        stay_length=30,
        price_total_usd=850.0,
        airline_marketing="Air China",
        stops_outbound=1,
        stops_inbound=1,
        single_airline_flag="yes",
    )
    defaults.update(overrides)
    return FlightObservation(**defaults)


# ---------------------------------------------------------------------------
# passes_filter
# ---------------------------------------------------------------------------

class TestPassesFilter:
    def test_valid_observation_passes(self):
        passed, reason = passes_filter(_obs())
        assert passed
        assert reason == ""

    # --- stop count ---
    def test_zero_stops_outbound_fails(self):
        passed, reason = passes_filter(_obs(stops_outbound=0))
        assert not passed
        assert "stops_outbound" in reason

    def test_two_stops_outbound_fails(self):
        passed, reason = passes_filter(_obs(stops_outbound=2))
        assert not passed

    def test_zero_stops_inbound_fails(self):
        passed, reason = passes_filter(_obs(stops_inbound=0))
        assert not passed
        assert "stops_inbound" in reason

    def test_unknown_stops_outbound_fails(self):
        passed, reason = passes_filter(_obs(stops_outbound=-1))
        assert not passed

    # --- stay length ---
    def test_stay_28_passes(self):
        obs = _obs(stay_length=28, return_date="2026-07-22")
        passed, _ = passes_filter(obs)
        assert passed

    def test_stay_32_passes(self):
        obs = _obs(stay_length=32, return_date="2026-07-26")
        passed, _ = passes_filter(obs)
        assert passed

    def test_stay_27_fails(self):
        obs = _obs(stay_length=27, return_date="2026-07-21")
        passed, reason = passes_filter(obs)
        assert not passed
        assert "stay_length" in reason

    def test_stay_33_fails(self):
        obs = _obs(stay_length=33, return_date="2026-07-27")
        passed, reason = passes_filter(obs)
        assert not passed
        assert "stay_length" in reason

    def test_stay_25_fails(self):
        passed, _ = passes_filter(_obs(stay_length=25))
        assert not passed

    # --- airline flag ---
    def test_single_airline_yes_passes(self):
        passed, _ = passes_filter(_obs(single_airline_flag="yes"))
        assert passed

    def test_single_airline_no_fails(self):
        passed, reason = passes_filter(_obs(single_airline_flag="no"))
        assert not passed
        assert "mixed" in reason.lower() or "airline" in reason.lower()

    def test_single_airline_unknown_excluded_by_default(self):
        passed, reason = passes_filter(_obs(single_airline_flag="unknown"))
        assert not passed
        assert "unknown" in reason.lower() or "ambiguous" in reason.lower()

    def test_single_airline_unknown_included_with_flag(self):
        passed, _ = passes_filter(
            _obs(single_airline_flag="unknown"),
            include_unknown_airline=True,
        )
        assert passed

    # --- round trip ---
    def test_missing_return_date_fails(self):
        passed, reason = passes_filter(_obs(return_date=""))
        assert not passed
        assert "return" in reason.lower()

    # --- multiple failures ---
    def test_multiple_failures_reported(self):
        obs = _obs(stops_outbound=0, stay_length=25)
        passed, reason = passes_filter(obs)
        assert not passed
        assert "stops_outbound" in reason
        assert "stay_length" in reason

    # --- custom thresholds ---
    def test_custom_stop_count(self):
        obs = _obs(stops_outbound=2, stops_inbound=2)
        passed, _ = passes_filter(obs, stops_outbound=2, stops_inbound=2)
        assert passed

    def test_require_single_airline_false_allows_mixed(self):
        obs = _obs(single_airline_flag="no")
        passed, _ = passes_filter(obs, require_single_airline=False)
        assert passed


# ---------------------------------------------------------------------------
# apply_filter
# ---------------------------------------------------------------------------

class TestApplyFilter:
    def test_split_passed_rejected(self):
        good = _obs()
        bad_stops = _obs(stops_outbound=0)
        bad_stay = _obs(stay_length=25)

        passed, rejected = apply_filter([good, bad_stops, bad_stay])
        assert len(passed) == 1
        assert passed[0].record_id == good.record_id
        assert len(rejected) == 2

    def test_empty_input(self):
        passed, rejected = apply_filter([])
        assert passed == []
        assert rejected == []

    def test_all_pass(self):
        obs_list = [_obs(price_total_usd=float(p)) for p in [800, 850, 900]]
        passed, rejected = apply_filter(obs_list)
        assert len(passed) == 3
        assert rejected == []

    def test_rejection_includes_reason(self):
        bad = _obs(stops_outbound=0)
        _, rejected = apply_filter([bad])
        obs, reason = rejected[0]
        assert obs.record_id == bad.record_id
        assert len(reason) > 0
