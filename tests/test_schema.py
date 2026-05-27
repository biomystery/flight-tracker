"""Tests for FlightObservation schema."""
import pytest
from src.schema import FlightObservation, SCHEMA_FIELDS, from_dict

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
# Derived fields
# ---------------------------------------------------------------------------

class TestDerivedFields:
    def test_booking_day_extracted_from_ts(self):
        obs = _obs(observation_ts="2026-05-21T10:00:00")
        assert obs.booking_day == "2026-05-21"

    def test_booking_day_with_timezone_offset(self):
        obs = _obs(observation_ts="2026-05-21T23:00:00-07:00")
        assert obs.booking_day == "2026-05-21"

    def test_days_before_departure_correct(self):
        # 2026-06-24 minus 2026-05-21 = 34 days
        obs = _obs(
            observation_ts="2026-05-21T10:00:00",
            departure_date="2026-06-24",
        )
        assert obs.days_before_departure == 34

    def test_days_before_departure_zero_on_departure_day(self):
        obs = _obs(
            observation_ts="2026-06-24T10:00:00",
            departure_date="2026-06-24",
        )
        assert obs.days_before_departure == 0

    def test_record_id_is_16_chars(self):
        obs = _obs()
        assert len(obs.record_id) == 16

    def test_record_id_is_stable(self):
        obs1 = _obs()
        obs2 = _obs()
        assert obs1.record_id == obs2.record_id

    def test_different_prices_give_different_ids(self):
        obs1 = _obs(price_total_usd=800.0)
        obs2 = _obs(price_total_usd=900.0)
        assert obs1.record_id != obs2.record_id

    def test_price_original_defaults_to_price_total_usd(self):
        obs = _obs(price_total_usd=850.0)
        assert obs.price_original == 850.0

    def test_price_original_not_overwritten_when_set(self):
        obs = _obs(price_total_usd=850.0, price_original=900.0)
        assert obs.price_original == 900.0


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

class TestSerialization:
    def test_to_dict_contains_all_schema_fields(self):
        obs = _obs()
        d = obs.to_dict()
        for field in SCHEMA_FIELDS:
            assert field in d, f"Missing field: {field}"

    def test_to_dict_field_count(self):
        obs = _obs()
        d = obs.to_dict()
        assert len(d) == len(SCHEMA_FIELDS)

    def test_from_dict_roundtrip_price(self):
        obs = _obs(price_total_usd=923.45)
        obs2 = from_dict(obs.to_dict())
        assert abs(obs2.price_total_usd - 923.45) < 0.001

    def test_from_dict_roundtrip_record_id(self):
        obs = _obs()
        obs2 = from_dict(obs.to_dict())
        assert obs2.record_id == obs.record_id

    def test_from_dict_roundtrip_int_fields(self):
        obs = _obs(stay_length=28, stops_outbound=1, stops_inbound=1)
        obs2 = from_dict(obs.to_dict())
        assert obs2.stay_length == 28
        assert obs2.stops_outbound == 1
        assert obs2.stops_inbound == 1

    def test_from_dict_handles_empty_strings(self):
        d = _obs().to_dict()
        d["stop_airports_outbound"] = ""
        d["airline_operating"] = ""
        obs2 = from_dict(d)
        assert obs2.stop_airports_outbound == ""

    def test_from_dict_handles_none_int_field(self):
        d = _obs().to_dict()
        d["duration_outbound_minutes"] = None
        obs2 = from_dict(d)
        assert obs2.duration_outbound_minutes == -1


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class TestValidation:
    def test_valid_obs_has_no_issues(self):
        obs = _obs()
        assert obs.validate() == []

    def test_zero_price_flagged(self):
        obs = _obs(price_total_usd=0.0)
        issues = obs.validate()
        assert any("price_total_usd" in i for i in issues)

    def test_negative_price_flagged(self):
        obs = _obs(price_total_usd=-100.0)
        issues = obs.validate()
        assert any("price_total_usd" in i for i in issues)

    def test_missing_airline_flagged(self):
        obs = _obs(airline_marketing="")
        issues = obs.validate()
        assert any("airline_marketing" in i for i in issues)

    def test_missing_return_date_flagged(self):
        obs = _obs(return_date="")
        issues = obs.validate()
        assert any("return_date" in i for i in issues)
