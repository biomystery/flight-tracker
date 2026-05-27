"""Generate a concise markdown report from analysis results."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger(__name__)


def _fmt_price(v) -> str:
    try:
        return f"${float(v):,.0f}"
    except (TypeError, ValueError):
        return str(v)


def _df_to_md(df: pd.DataFrame, max_rows: int = 20) -> str:
    if df.empty:
        return "_No data._\n"
    subset = df.head(max_rows)
    header = "| " + " | ".join(str(c) for c in subset.columns) + " |"
    sep = "| " + " | ".join("---" for _ in subset.columns) + " |"
    rows = []
    for _, row in subset.iterrows():
        rows.append("| " + " | ".join(str(v) for v in row.values) + " |")
    return "\n".join([header, sep] + rows) + "\n"


def generate_report(
    df_all: pd.DataFrame,
    results: dict,
    config: dict,
    output_dir: Path,
    generated_at: Optional[str] = None,
) -> Path:
    if generated_at is None:
        generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    df_filtered: pd.DataFrame = results.get("filtered", pd.DataFrame())
    by_departure: pd.DataFrame = results.get("by_departure", pd.DataFrame())
    by_booking: pd.DataFrame = results.get("by_booking_day", pd.DataFrame())
    by_days: pd.DataFrame = results.get("by_days_before", pd.DataFrame())
    airlines: pd.DataFrame = results.get("airlines", pd.DataFrame())

    cheapest_row: Optional[pd.Series] = None
    if not df_filtered.empty:
        cheapest_row = df_filtered.loc[df_filtered["price_total_usd"].idxmin()]

    lines = [
        f"# LAX → NKG Flight Price Report",
        f"",
        f"_Generated: {generated_at}_",
        f"",
        f"---",
        f"",
        f"## 1. Data Overview",
        f"",
        f"| Metric | Value |",
        f"| --- | --- |",
        f"| Total records collected | {len(df_all):,} |",
        f"| Valid records (pass all filters) | {len(df_filtered):,} |",
        f"| Observation date range | "
        + (f"{df_all['booking_day'].min()} – {df_all['booking_day'].max()}" if not df_all.empty else "N/A")
        + " |",
        f"| Sources | "
        + (", ".join(df_all['source'].unique()) if not df_all.empty else "N/A")
        + " |",
        f"| Airlines (valid only) | "
        + (", ".join(df_filtered['airline_marketing'].unique()) if not df_filtered.empty else "N/A")
        + " |",
        f"",
        f"---",
        f"",
        f"## 2. Constraints Applied",
        f"",
    ]

    filt = config.get("filters", {})
    route = config.get("route", {})
    search = config.get("search", {})
    lines += [
        f"- **Route**: {route.get('origin','?')} → {route.get('destination','?')} (round trip)",
        f"- **Departure window**: {search.get('departure_date_start','?')} to {search.get('departure_date_end','?')}",
        f"- **Stay length**: {filt.get('stay_min',28)}–{filt.get('stay_max',32)} days",
        f"- **Stops outbound**: exactly {filt.get('stops_outbound',1)}",
        f"- **Stops inbound**: exactly {filt.get('stops_inbound',1)}",
        f"- **Single airline**: {'required' if filt.get('require_single_airline',True) else 'not required'}",
        f"- **Unknown airline**: {'included' if filt.get('include_unknown_airline',False) else 'excluded'}",
        f"",
        f"---",
        f"",
        f"## 3. Cheapest Valid Itinerary Observed",
        f"",
    ]

    if cheapest_row is not None:
        lines += [
            f"| Field | Value |",
            f"| --- | --- |",
            f"| **Price** | **{_fmt_price(cheapest_row.get('price_total_usd','?'))}** |",
            f"| Airline | {cheapest_row.get('airline_marketing','?')} |",
            f"| Departure | {cheapest_row.get('departure_date','?')} |",
            f"| Return | {cheapest_row.get('return_date','?')} |",
            f"| Stay | {cheapest_row.get('stay_length','?')} days |",
            f"| Outbound stop | {cheapest_row.get('stop_airports_outbound','?')} |",
            f"| Inbound stop | {cheapest_row.get('stop_airports_inbound','?')} |",
            f"| Booked on | {cheapest_row.get('booking_day','?')} ({cheapest_row.get('days_before_departure','?')} days before) |",
            f"| Fare class | {cheapest_row.get('fare_class','?')} |",
            f"| Baggage | {cheapest_row.get('baggage_info','?')} |",
            f"| Reference | {cheapest_row.get('booking_url_or_reference','?')} |",
        ]
    else:
        lines.append("_No valid itineraries found yet._")

    lines += [
        f"",
        f"---",
        f"",
        f"## 4. Price by Departure Date",
        f"",
        _df_to_md(by_departure),
        f"",
        f"---",
        f"",
        f"## 5. Price by Booking Day",
        f"",
        _df_to_md(by_booking),
        f"",
        f"---",
        f"",
        f"## 6. Price vs Days Before Departure",
        f"",
        _df_to_md(by_days.head(15)),
        f"",
        f"---",
        f"",
        f"## 7. Airline Summary",
        f"",
        _df_to_md(airlines),
        f"",
        f"---",
        f"",
        f"## 8. Caveats",
        f"",
        f"- **Data completeness**: prices reflect only the booking days on which data was collected.",
        f"  Early in the tracking period the price surface is sparse.",
        f"- **Source reliability**: manual captures may miss options shown dynamically by the website.",
        f"  Re-check any very low price directly on the booking site before purchasing.",
        f"- **Single-airline filter**: itineraries where the marketing airline could not be",
        f"  determined are excluded by default. Use `--include-unknown-airline` to relax this.",
        f"- **Currency**: all prices normalized to USD at the exchange rate shown at capture time.",
        f"- **Stop airports**: recorded at time of capture; airline schedules can change.",
        f"- **This report is a snapshot** — rerun `make pipeline` daily for fresh data.",
        f"",
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info(f"Report saved → {report_path}")
    return report_path
