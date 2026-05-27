"""Tests for source adapters."""
import json
import pytest
from datetime import date
from pathlib import Path

from adapters.mock_source import MockSource
from adapters._template_parser import parse_template_json
from src.filters import passes_filter


# ---------------------------------------------------------------------------
# MockSource
# ---------------------------------------------------------------------------

class TestMockSource:
    def test_returns_observations(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        assert len(obs) > 0

    def test_covers_all_departure_dates(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        dep_dates = {o.departure_date for o in obs}
        expected = {f"2026-06-{d:02d}" for d in range(24, 31)}
        assert dep_dates == expected

    def test_covers_all_stay_lengths(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        stays = {o.stay_length for o in obs}
        assert stays == {28, 29, 30, 31, 32}

    def test_covers_all_airlines(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        airlines = {o.airline_marketing for o in obs}
        assert "Air China" in airlines
        assert "China Eastern" in airlines
        assert "China Southern" in airlines
        assert "United" in airlines

    def test_all_valid_records_pass_filter(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        failed = [o for o in obs if not passes_filter(o)[0]]
        assert failed == [], f"{len(failed)} valid mock records failed the filter"

    def test_bad_records_all_rejected(self):
        from adapters.mock_source import _bad_records
        bad = _bad_records("2026-05-21T10:00:00")
        passed = [o for o in bad if passes_filter(o)[0]]
        assert passed == [], f"{len(passed)} bad mock records unexpectedly passed filter"

    def test_prices_are_positive(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        assert all(o.price_total_usd > 0 for o in obs)

    def test_stay_length_matches_dates(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        for o in obs:
            dep = date.fromisoformat(o.departure_date)
            ret = date.fromisoformat(o.return_date)
            assert (ret - dep).days == o.stay_length

    def test_days_back_generates_multiple_booking_days(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), days_back=5, include_bad_records=False)
        booking_days = {o.booking_day for o in obs}
        assert len(booking_days) == 6  # days_back=5 → 6 days (today + 5 prior)

    def test_deterministic_prices(self):
        src = MockSource()
        obs1 = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        obs2 = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        prices1 = sorted(o.price_total_usd for o in obs1)
        prices2 = sorted(o.price_total_usd for o in obs2)
        assert prices1 == prices2

    def test_record_ids_are_unique_within_run(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        ids = [o.record_id for o in obs]
        assert len(ids) == len(set(ids)), "Duplicate record_ids found"

    def test_single_airline_flag_is_yes(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        assert all(o.single_airline_flag == "yes" for o in obs)

    def test_stops_are_1(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        assert all(o.stops_outbound == 1 for o in obs)
        assert all(o.stops_inbound == 1 for o in obs)

    def test_origin_destination(self):
        src = MockSource()
        obs = src.parse(booking_date=date(2026, 5, 21), include_bad_records=False)
        assert all(o.origin == "LAX" for o in obs)
        assert all(o.destination == "NKG" for o in obs)

    def test_price_increases_closer_to_departure(self):
        """Early bookings should generally be cheaper than last-minute."""
        src = MockSource()
        obs = src.parse(
            booking_date=date(2026, 5, 21),
            days_back=20,
            include_bad_records=False,
        )
        # Filter to single airline, single departure date, single stay
        subset = [
            o for o in obs
            if o.airline_marketing == "Air China"
            and o.departure_date == "2026-06-24"
            and o.stay_length == 30
        ]
        subset.sort(key=lambda o: o.days_before_departure, reverse=True)
        # Check: price at earliest booking <= price at latest booking (with noise tolerance)
        if len(subset) >= 2:
            early_price = subset[0].price_total_usd
            late_price = subset[-1].price_total_usd
            # Allow some noise; the general trend should hold
            assert early_price <= late_price * 1.10, (
                f"Early price {early_price} should be <= late price {late_price}"
            )


# ---------------------------------------------------------------------------
# Template parser
# ---------------------------------------------------------------------------

class TestTemplateParser:
    def _make_template(self, tmp_path: Path, results: list[dict]) -> Path:
        data = {
            "source": "trip_manual",
            "captured_at": "2026-05-21T10:30:00",
            "search_params": {
                "origin": "LAX",
                "destination": "NKG",
                "departure_date": "2026-06-24",
                "return_date": "2026-07-24",
            },
            "results": results,
        }
        p = tmp_path / "test_input.json"
        p.write_text(json.dumps(data))
        return p

    def test_parses_single_result(self, tmp_path):
        path = self._make_template(tmp_path, [{
            "price_total_usd": 880.0,
            "airline_marketing": "Air China",
            "airline_operating": "Air China",
            "stops_outbound": 1,
            "stops_inbound": 1,
            "stop_airports_outbound": "PEK",
            "stop_airports_inbound": "PEK",
            "duration_outbound_minutes": 840,
            "duration_inbound_minutes": 780,
            "cabin": "economy",
        }])
        obs = parse_template_json(path)
        assert len(obs) == 1
        assert obs[0].price_total_usd == 880.0
        assert obs[0].airline_marketing == "Air China"
        assert obs[0].stops_outbound == 1
        assert obs[0].origin == "LAX"
        assert obs[0].destination == "NKG"

    def test_stay_length_computed_from_dates(self, tmp_path):
        path = self._make_template(tmp_path, [{
            "price_total_usd": 880.0,
            "airline_marketing": "Air China",
            "stops_outbound": 1,
            "stops_inbound": 1,
        }])
        obs = parse_template_json(path)
        assert obs[0].stay_length == 30  # 2026-07-24 - 2026-06-24

    def test_single_airline_flag_inferred_when_same(self, tmp_path):
        path = self._make_template(tmp_path, [{
            "price_total_usd": 880.0,
            "airline_marketing": "Air China",
            "airline_operating": "Air China",
            "stops_outbound": 1,
            "stops_inbound": 1,
        }])
        obs = parse_template_json(path)
        assert obs[0].single_airline_flag == "yes"

    def test_raw_payload_path_stored(self, tmp_path):
        path = self._make_template(tmp_path, [{
            "price_total_usd": 880.0,
            "airline_marketing": "Air China",
            "stops_outbound": 1,
            "stops_inbound": 1,
        }])
        obs = parse_template_json(path)
        assert obs[0].raw_payload_path == str(path)

    def test_parses_multiple_results(self, tmp_path):
        results = [
            {"price_total_usd": 880.0, "airline_marketing": "Air China",
             "stops_outbound": 1, "stops_inbound": 1},
            {"price_total_usd": 850.0, "airline_marketing": "China Eastern",
             "stops_outbound": 1, "stops_inbound": 1},
        ]
        path = self._make_template(tmp_path, results)
        obs = parse_template_json(path)
        assert len(obs) == 2

    def test_missing_price_skips_entry(self, tmp_path):
        results = [
            {"airline_marketing": "Air China", "stops_outbound": 1, "stops_inbound": 1},  # no price
            {"price_total_usd": 850.0, "airline_marketing": "China Eastern",
             "stops_outbound": 1, "stops_inbound": 1},
        ]
        path = self._make_template(tmp_path, results)
        obs = parse_template_json(path)
        assert len(obs) == 1

    def test_file_not_found_raises(self):
        with pytest.raises(FileNotFoundError):
            parse_template_json("/nonexistent/path.json")

    def test_parsed_observation_passes_filter(self, tmp_path):
        path = self._make_template(tmp_path, [{
            "price_total_usd": 880.0,
            "airline_marketing": "Air China",
            "airline_operating": "Air China",
            "stops_outbound": 1,
            "stops_inbound": 1,
            "single_airline_flag": "yes",
        }])
        obs = parse_template_json(path)
        passed, reason = passes_filter(obs[0])
        assert passed, f"Should pass filter but got: {reason}"
