"""Tests for the analysis pipeline."""
import pytest
import pandas as pd
from datetime import date

from src.analyzer import (
    filter_df,
    lowest_price_by_departure_date,
    lowest_price_by_booking_day,
    lowest_price_by_days_before,
    price_matrix,
    airline_summary,
    add_ranking_score,
    flag_anomalies,
    cheapest_itinerary,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_CONFIG = {
    "filters": {
        "stops_outbound": 1,
        "stops_inbound": 1,
        "stay_min": 28,
        "stay_max": 32,
        "require_single_airline": True,
        "include_unknown_airline": False,
    }
}


def _make_df(rows: list[dict]) -> pd.DataFrame:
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
        booking_day="2026-05-21",
        days_before_departure=34,
        record_id="abc123",
        stop_airports_outbound="PEK",
        stop_airports_inbound="PEK",
        duration_outbound_minutes=840,
        duration_inbound_minutes=780,
        currency_original="USD",
        price_original=850.0,
        airline_operating="Air China",
        same_ticket_flag="yes",
        cabin="economy",
        baggage_info="",
        fare_class="Y",
        booking_url_or_reference="",
        notes="",
        raw_payload_path="",
    )
    result = []
    for i, row in enumerate(rows):
        d = {**defaults}
        d["record_id"] = f"rec{i:04d}"
        d.update(row)
        result.append(d)
    return pd.DataFrame(result)


# ---------------------------------------------------------------------------
# filter_df
# ---------------------------------------------------------------------------

class TestFilterDf:
    def test_valid_rows_pass(self):
        df = _make_df([{"price_total_usd": 800.0}, {"price_total_usd": 900.0}])
        out = filter_df(df, _CONFIG)
        assert len(out) == 2

    def test_wrong_stops_excluded(self):
        df = _make_df([
            {"price_total_usd": 800.0, "stops_outbound": 0},
            {"price_total_usd": 900.0, "stops_outbound": 1},
        ])
        out = filter_df(df, _CONFIG)
        assert len(out) == 1
        assert out.iloc[0]["price_total_usd"] == 900.0

    def test_wrong_stay_excluded(self):
        df = _make_df([
            {"price_total_usd": 800.0, "stay_length": 25},
            {"price_total_usd": 900.0, "stay_length": 30},
        ])
        out = filter_df(df, _CONFIG)
        assert len(out) == 1

    def test_mixed_airline_excluded(self):
        df = _make_df([
            {"price_total_usd": 700.0, "single_airline_flag": "no"},
            {"price_total_usd": 850.0, "single_airline_flag": "yes"},
        ])
        out = filter_df(df, _CONFIG)
        assert len(out) == 1
        assert out.iloc[0]["price_total_usd"] == 850.0

    def test_unknown_airline_excluded_by_default(self):
        df = _make_df([{"single_airline_flag": "unknown"}])
        out = filter_df(df, _CONFIG)
        assert len(out) == 0

    def test_unknown_airline_included_with_flag(self):
        df = _make_df([{"single_airline_flag": "unknown"}])
        out = filter_df(df, _CONFIG, include_unknown_airline=True)
        assert len(out) == 1

    def test_empty_df_returns_empty(self):
        df = pd.DataFrame()
        out = filter_df(df, _CONFIG)
        assert out.empty


# ---------------------------------------------------------------------------
# Summaries
# ---------------------------------------------------------------------------

class TestSummaries:
    def _sample_df(self):
        return _make_df([
            {"departure_date": "2026-06-24", "booking_day": "2026-05-21",
             "price_total_usd": 850.0, "airline_marketing": "Air China",
             "days_before_departure": 34},
            {"departure_date": "2026-06-25", "booking_day": "2026-05-21",
             "price_total_usd": 870.0, "airline_marketing": "Air China",
             "days_before_departure": 35},
            {"departure_date": "2026-06-24", "booking_day": "2026-05-22",
             "price_total_usd": 820.0, "airline_marketing": "China Eastern",
             "days_before_departure": 33},
        ])

    def test_lowest_price_by_departure_date(self):
        df = self._sample_df()
        out = lowest_price_by_departure_date(df)
        assert len(out) == 2
        row_24 = out[out["departure_date"] == "2026-06-24"].iloc[0]
        assert row_24["min_price_usd"] == 820.0  # 820 < 850

    def test_lowest_price_by_booking_day(self):
        df = self._sample_df()
        out = lowest_price_by_booking_day(df)
        assert len(out) == 2
        row_21 = out[out["booking_day"] == "2026-05-21"].iloc[0]
        assert row_21["min_price_usd"] == 850.0  # min of 850, 870

    def test_price_matrix_shape(self):
        df = self._sample_df()
        mat = price_matrix(df)
        assert mat.shape[0] == 2  # 2 departure dates
        assert mat.shape[1] == 2  # 2 booking days

    def test_price_matrix_values(self):
        df = self._sample_df()
        mat = price_matrix(df)
        # Check the (Jun 24, May 21) cell = 850
        assert mat.loc["2026-06-24", "2026-05-21"] == 850.0
        # Check the (Jun 24, May 22) cell = 820
        assert mat.loc["2026-06-24", "2026-05-22"] == 820.0

    def test_airline_summary(self):
        df = self._sample_df()
        out = airline_summary(df)
        assert "Air China" in out["airline_marketing"].values
        assert "China Eastern" in out["airline_marketing"].values
        ca_row = out[out["airline_marketing"] == "Air China"].iloc[0]
        assert ca_row["count"] == 2
        assert ca_row["min_price_usd"] == 850.0

    def test_empty_df_returns_empty_summaries(self):
        df = pd.DataFrame()
        assert lowest_price_by_departure_date(df).empty
        assert lowest_price_by_booking_day(df).empty
        assert price_matrix(df).empty
        assert airline_summary(df).empty

    def test_lowest_price_by_days_before(self):
        df = self._sample_df()
        out = lowest_price_by_days_before(df)
        assert len(out) >= 1
        assert "days_before_departure" in out.columns


# ---------------------------------------------------------------------------
# Ranking score
# ---------------------------------------------------------------------------

class TestRankingScore:
    def test_ranking_score_added(self):
        df = _make_df([{"price_total_usd": 850.0, "duration_outbound_minutes": 840,
                         "duration_inbound_minutes": 780}])
        out = add_ranking_score(df, penalty_per_hour=5.0)
        assert "ranking_score" in out.columns
        expected = 850.0 + (840 + 780) / 60.0 * 5.0
        assert abs(out.iloc[0]["ranking_score"] - expected) < 0.01

    def test_unknown_duration_uses_price_only(self):
        df = _make_df([{"price_total_usd": 850.0, "duration_outbound_minutes": -1,
                         "duration_inbound_minutes": -1}])
        out = add_ranking_score(df)
        assert out.iloc[0]["ranking_score"] == 850.0


# ---------------------------------------------------------------------------
# Anomaly detection
# ---------------------------------------------------------------------------

class TestAnomalyDetection:
    def test_anomaly_flag_added(self):
        df = _make_df([{"price_total_usd": 850.0}])
        out = flag_anomalies(df)
        assert "anomaly_flag" in out.columns

    def test_large_drop_flagged_as_low(self):
        rows = [{"price_total_usd": float(p)} for p in [850, 860, 870, 850, 500]]
        df = _make_df(rows)
        out = flag_anomalies(df, threshold_pct=15.0)
        flags = out["anomaly_flag"].tolist()
        assert "low" in flags

    def test_large_spike_flagged_as_high(self):
        rows = [{"price_total_usd": float(p)} for p in [850, 860, 870, 850, 1200]]
        df = _make_df(rows)
        out = flag_anomalies(df, threshold_pct=15.0)
        flags = out["anomaly_flag"].tolist()
        assert "high" in flags

    def test_normal_variation_not_flagged(self):
        rows = [{"price_total_usd": float(p)} for p in [850, 855, 860, 845, 852]]
        df = _make_df(rows)
        out = flag_anomalies(df, threshold_pct=15.0)
        assert all(f == "" for f in out["anomaly_flag"])


# ---------------------------------------------------------------------------
# Cheapest itinerary
# ---------------------------------------------------------------------------

class TestCheapestItinerary:
    def test_returns_cheapest(self):
        df = _make_df([
            {"price_total_usd": 850.0},
            {"price_total_usd": 750.0},
            {"price_total_usd": 900.0},
        ])
        row = cheapest_itinerary(df)
        assert row is not None
        assert row["price_total_usd"] == 750.0

    def test_empty_df_returns_none(self):
        assert cheapest_itinerary(pd.DataFrame()) is None
