"""Plotly-based visualization: line charts and heatmap."""
from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

logger = logging.getLogger(__name__)

_PNG_AVAILABLE: bool | None = None


def _can_export_png() -> bool:
    global _PNG_AVAILABLE
    if _PNG_AVAILABLE is None:
        try:
            import kaleido  # noqa: F401
            _PNG_AVAILABLE = True
        except ImportError:
            logger.warning("kaleido not installed — PNG export disabled. Run: pip install kaleido")
            _PNG_AVAILABLE = False
    return _PNG_AVAILABLE


def _save(fig: go.Figure, out_dir: Path, stem: str, formats: list[str]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if "html" in formats:
        path = out_dir / f"{stem}.html"
        fig.write_html(str(path))
        logger.info(f"Saved {path}")
    if "png" in formats and _can_export_png():
        path = out_dir / f"{stem}.png"
        fig.write_image(str(path), width=1200, height=700, scale=2)
        logger.info(f"Saved {path}")


# ---------------------------------------------------------------------------
# Individual charts
# ---------------------------------------------------------------------------

def plot_price_vs_departure_date(
    df_by_departure: pd.DataFrame,
    out_dir: Path,
    formats: list[str] = ("html", "png"),
) -> None:
    if df_by_departure.empty:
        logger.warning("No data for price-vs-departure chart")
        return

    fig = px.line(
        df_by_departure,
        x="departure_date",
        y="min_price_usd",
        markers=True,
        text="best_airline",
        title="Lowest Observed Price by Departure Date (LAX → NKG, ~30-day stay, 1-stop, single airline)",
        labels={"departure_date": "Departure Date", "min_price_usd": "Min Price (USD)"},
    )
    fig.update_traces(textposition="top center")
    fig.update_layout(yaxis_tickprefix="$", hovermode="x unified")
    _save(fig, out_dir, "price_vs_departure_date", list(formats))


def plot_price_vs_booking_day(
    df_by_booking: pd.DataFrame,
    out_dir: Path,
    formats: list[str] = ("html", "png"),
) -> None:
    if df_by_booking.empty:
        logger.warning("No data for price-vs-booking-day chart")
        return

    fig = px.line(
        df_by_booking,
        x="booking_day",
        y="min_price_usd",
        markers=True,
        title="Lowest Observed Price by Booking Day (all valid departure dates)",
        labels={"booking_day": "Booking Day", "min_price_usd": "Min Price (USD)"},
    )
    fig.update_layout(yaxis_tickprefix="$", hovermode="x unified")
    _save(fig, out_dir, "price_vs_booking_day", list(formats))


def plot_price_vs_days_before(
    df_by_days: pd.DataFrame,
    out_dir: Path,
    formats: list[str] = ("html", "png"),
) -> None:
    if df_by_days.empty:
        logger.warning("No data for price-vs-days-before chart")
        return

    fig = px.line(
        df_by_days,
        x="days_before_departure",
        y="min_price_usd",
        markers=True,
        title="Lowest Price vs Days Before Departure",
        labels={"days_before_departure": "Days Before Departure", "min_price_usd": "Min Price (USD)"},
    )
    fig.update_layout(
        yaxis_tickprefix="$",
        xaxis_autorange="reversed",
        hovermode="x unified",
    )
    _save(fig, out_dir, "price_vs_days_before_departure", list(formats))


def plot_heatmap(
    matrix: pd.DataFrame,
    out_dir: Path,
    formats: list[str] = ("html", "png"),
) -> None:
    if matrix.empty:
        logger.warning("No data for heatmap")
        return

    fig = go.Figure(
        data=go.Heatmap(
            z=matrix.values,
            x=[str(c) for c in matrix.columns],
            y=[str(r) for r in matrix.index],
            colorscale="RdYlGn_r",
            colorbar=dict(title="Price (USD)", tickprefix="$"),
            hoverongaps=False,
            hovertemplate="Booking: %{x}<br>Departure: %{y}<br>Price: $%{z:.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Price Heatmap: Booking Day × Departure Date (lowest price observed)",
        xaxis_title="Booking Day",
        yaxis_title="Departure Date",
        xaxis=dict(tickangle=45),
    )
    _save(fig, out_dir, "heatmap_booking_vs_departure", list(formats))


def plot_airline_comparison(
    df_filtered: pd.DataFrame,
    out_dir: Path,
    formats: list[str] = ("html", "png"),
) -> None:
    if df_filtered.empty or "airline_marketing" not in df_filtered.columns:
        return

    airlines = df_filtered["airline_marketing"].dropna().unique()
    if len(airlines) < 2:
        return

    fig = px.box(
        df_filtered,
        x="airline_marketing",
        y="price_total_usd",
        color="airline_marketing",
        title="Price Distribution by Airline (valid itineraries only)",
        labels={"airline_marketing": "Airline", "price_total_usd": "Price (USD)"},
    )
    fig.update_layout(yaxis_tickprefix="$", showlegend=False)
    _save(fig, out_dir, "airline_price_comparison", list(formats))


def plot_faceted_by_airline(
    df_filtered: pd.DataFrame,
    out_dir: Path,
    formats: list[str] = ("html", "png"),
) -> None:
    """One line per airline showing min price trend over booking days."""
    if df_filtered.empty:
        return

    by_airline_booking = (
        df_filtered.groupby(["airline_marketing", "booking_day"])["price_total_usd"]
        .min()
        .reset_index()
        .rename(columns={"price_total_usd": "min_price_usd"})
    )
    if by_airline_booking.empty:
        return

    fig = px.line(
        by_airline_booking,
        x="booking_day",
        y="min_price_usd",
        color="airline_marketing",
        markers=True,
        title="Min Price per Airline vs Booking Day",
        labels={"booking_day": "Booking Day", "min_price_usd": "Min Price (USD)",
                "airline_marketing": "Airline"},
    )
    fig.update_layout(yaxis_tickprefix="$", hovermode="x unified")
    _save(fig, out_dir, "price_by_airline_vs_booking_day", list(formats))


# ---------------------------------------------------------------------------
# Convenience: generate all plots
# ---------------------------------------------------------------------------

def generate_all_plots(results: dict, out_dir: Path, formats: list[str]) -> None:
    plot_price_vs_departure_date(results.get("by_departure", pd.DataFrame()), out_dir, formats)
    plot_price_vs_booking_day(results.get("by_booking_day", pd.DataFrame()), out_dir, formats)
    plot_price_vs_days_before(results.get("by_days_before", pd.DataFrame()), out_dir, formats)
    plot_heatmap(results.get("matrix", pd.DataFrame()), out_dir, formats)
    plot_airline_comparison(results.get("filtered", pd.DataFrame()), out_dir, formats)
    plot_faceted_by_airline(results.get("filtered", pd.DataFrame()), out_dir, formats)
