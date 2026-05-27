"""Analysis pipeline: summaries, price matrix, anomaly detection, ranking."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from src.filters import passes_filter, filter_kwargs_from_config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Filtering helpers
# ---------------------------------------------------------------------------

def filter_df(df: pd.DataFrame, config: dict, include_unknown_airline: bool = False) -> pd.DataFrame:
    """Apply flight constraints to a raw DataFrame and return only passing rows."""
    if df.empty:
        return df.copy()

    fkw = filter_kwargs_from_config(config)
    fkw["include_unknown_airline"] = include_unknown_airline

    stops_out_req = fkw["stops_outbound"]
    stops_in_req = fkw["stops_inbound"]
    stay_min = fkw["stay_min"]
    stay_max = fkw["stay_max"]
    req_single = fkw["require_single_airline"]
    incl_unknown = fkw["include_unknown_airline"]

    mask = (
        df["return_date"].notna() & (df["return_date"] != "") &
        (df["stops_outbound"] == stops_out_req) &
        (df["stops_inbound"] == stops_in_req) &
        (df["stay_length"] >= stay_min) &
        (df["stay_length"] <= stay_max)
    )
    if req_single:
        airline_ok = df["single_airline_flag"] == "yes"
        if incl_unknown:
            airline_ok = airline_ok | (df["single_airline_flag"] == "unknown")
        mask = mask & airline_ok

    return df[mask].copy()


# ---------------------------------------------------------------------------
# Core summaries
# ---------------------------------------------------------------------------

def lowest_price_by_departure_date(df: pd.DataFrame) -> pd.DataFrame:
    """Min price per departure_date, with best airline and booking_day."""
    if df.empty:
        return pd.DataFrame(columns=["departure_date", "min_price_usd", "best_airline",
                                     "booked_on", "days_before"])
    idx = df.groupby("departure_date")["price_total_usd"].idxmin()
    best = df.loc[idx, ["departure_date", "price_total_usd", "airline_marketing",
                         "booking_day", "days_before_departure"]].copy()
    best.columns = ["departure_date", "min_price_usd", "best_airline",
                    "booked_on", "days_before"]
    return best.sort_values("departure_date").reset_index(drop=True)


def lowest_price_by_booking_day(df: pd.DataFrame) -> pd.DataFrame:
    """Min price per booking_day across all departure dates."""
    if df.empty:
        return pd.DataFrame(columns=["booking_day", "min_price_usd", "best_airline",
                                     "departure_date"])
    idx = df.groupby("booking_day")["price_total_usd"].idxmin()
    best = df.loc[idx, ["booking_day", "price_total_usd", "airline_marketing",
                         "departure_date"]].copy()
    best.columns = ["booking_day", "min_price_usd", "best_airline", "departure_date"]
    return best.sort_values("booking_day").reset_index(drop=True)


def lowest_price_by_days_before(df: pd.DataFrame) -> pd.DataFrame:
    """Min price per days_before_departure bucket."""
    if df.empty:
        return pd.DataFrame(columns=["days_before_departure", "min_price_usd",
                                     "best_airline", "departure_date"])
    valid = df[df["days_before_departure"] >= 0].copy()
    if valid.empty:
        return pd.DataFrame(columns=["days_before_departure", "min_price_usd",
                                     "best_airline", "departure_date"])
    idx = valid.groupby("days_before_departure")["price_total_usd"].idxmin()
    best = valid.loc[idx, ["days_before_departure", "price_total_usd",
                            "airline_marketing", "departure_date"]].copy()
    best.columns = ["days_before_departure", "min_price_usd", "best_airline", "departure_date"]
    return best.sort_values("days_before_departure").reset_index(drop=True)


def price_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Pivot: rows=departure_date, cols=booking_day, values=min price."""
    if df.empty:
        return pd.DataFrame()
    return df.pivot_table(
        values="price_total_usd",
        index="departure_date",
        columns="booking_day",
        aggfunc="min",
    )


def airline_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Stats per marketing airline."""
    if df.empty:
        return pd.DataFrame(columns=["airline_marketing", "count", "min_price_usd",
                                     "mean_price_usd", "median_price_usd"])
    grp = df.groupby("airline_marketing")["price_total_usd"].agg(
        count="count",
        min_price_usd="min",
        mean_price_usd="mean",
        median_price_usd="median",
    ).reset_index()
    return grp.sort_values("min_price_usd").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Ranking score
# ---------------------------------------------------------------------------

def add_ranking_score(df: pd.DataFrame, penalty_per_hour: float = 5.0) -> pd.DataFrame:
    """Add a composite score: lower price + shorter duration is better."""
    df = df.copy()
    known_duration = (
        (df["duration_outbound_minutes"] > 0) &
        (df["duration_inbound_minutes"] > 0)
    )
    total_hours = (
        df["duration_outbound_minutes"] + df["duration_inbound_minutes"]
    ) / 60.0
    df["ranking_score"] = df["price_total_usd"].copy()
    df.loc[known_duration, "ranking_score"] = (
        df.loc[known_duration, "price_total_usd"]
        + total_hours[known_duration] * penalty_per_hour
    )
    return df


# ---------------------------------------------------------------------------
# Anomaly detection
# ---------------------------------------------------------------------------

def flag_anomalies(df: pd.DataFrame, threshold_pct: float = 15.0) -> pd.DataFrame:
    """Add anomaly_flag column: 'low', 'high', or '' for each row.

    Compares each observation's price against the mean for the same
    (departure_date, airline_marketing) pair across all booking days.
    """
    df = df.copy()
    df["anomaly_flag"] = ""
    if df.empty:
        return df

    grp = df.groupby(["departure_date", "airline_marketing"])["price_total_usd"]
    df["_grp_mean"] = grp.transform("mean")
    threshold = threshold_pct / 100.0

    low_mask = df["price_total_usd"] < df["_grp_mean"] * (1 - threshold)
    high_mask = df["price_total_usd"] > df["_grp_mean"] * (1 + threshold)
    df.loc[low_mask, "anomaly_flag"] = "low"
    df.loc[high_mask, "anomaly_flag"] = "high"
    df.drop(columns=["_grp_mean"], inplace=True)
    return df


# ---------------------------------------------------------------------------
# Cheapest itinerary
# ---------------------------------------------------------------------------

def cheapest_itinerary(df: pd.DataFrame) -> Optional[pd.Series]:
    if df.empty:
        return None
    return df.loc[df["price_total_usd"].idxmin()]


# ---------------------------------------------------------------------------
# Full pipeline
# ---------------------------------------------------------------------------

def run_analysis(
    df_all: pd.DataFrame,
    config: dict,
    output_dir: Path,
    include_unknown_airline: bool = False,
) -> dict:
    """Run full analysis; save CSVs; return dict of result DataFrames."""
    output_dir.mkdir(parents=True, exist_ok=True)

    df_filtered = filter_df(df_all, config, include_unknown_airline)
    logger.info(f"All records: {len(df_all)}  |  Filtered (valid): {len(df_filtered)}")

    penalty = config.get("ranking", {}).get("duration_penalty_per_hour_usd", 5.0)
    anomaly_thr = config.get("anomaly", {}).get("price_drop_threshold_pct", 15.0)

    df_filtered = add_ranking_score(df_filtered, penalty)
    df_filtered = flag_anomalies(df_filtered, anomaly_thr)

    results: dict[str, pd.DataFrame] = {}

    results["filtered"] = df_filtered
    results["by_departure"] = lowest_price_by_departure_date(df_filtered)
    results["by_booking_day"] = lowest_price_by_booking_day(df_filtered)
    results["by_days_before"] = lowest_price_by_days_before(df_filtered)
    results["matrix"] = price_matrix(df_filtered)
    results["airlines"] = airline_summary(df_filtered)

    # Save to output/
    _save = {
        "filtered_observations.csv": df_filtered,
        "lowest_price_by_departure_date.csv": results["by_departure"],
        "lowest_price_by_booking_day.csv": results["by_booking_day"],
        "lowest_price_by_days_before.csv": results["by_days_before"],
        "lowest_price_matrix.csv": results["matrix"],
        "airline_summary.csv": results["airlines"],
    }
    for fname, frame in _save.items():
        frame.to_csv(output_dir / fname, index=(fname == "lowest_price_matrix.csv"))
        logger.info(f"Saved {output_dir / fname}")

    return results
