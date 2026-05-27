"""SQLite + CSV persistence layer."""
from __future__ import annotations

import csv
import logging
import sqlite3
from pathlib import Path
from typing import Optional

import pandas as pd

from src.schema import FlightObservation, SCHEMA_FIELDS, from_dict

logger = logging.getLogger(__name__)

_CREATE_TABLE = f"""
CREATE TABLE IF NOT EXISTS observations (
    {', '.join(
        'record_id TEXT PRIMARY KEY' if f == 'record_id'
        else f'{f} INTEGER' if f in ('stay_length','stops_outbound','stops_inbound',
                                     'duration_outbound_minutes','duration_inbound_minutes',
                                     'days_before_departure')
        else f'{f} REAL' if f in ('price_total_usd','price_original')
        else f'{f} TEXT'
        for f in SCHEMA_FIELDS
    )}
)
"""

_INSERT = f"""
INSERT OR IGNORE INTO observations ({','.join(SCHEMA_FIELDS)})
VALUES ({','.join('?' for _ in SCHEMA_FIELDS)})
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(_CREATE_TABLE)
    conn.commit()


def insert_observations(
    conn: sqlite3.Connection,
    observations: list[FlightObservation],
) -> tuple[int, int]:
    """Insert observations; skip duplicates by record_id.

    Returns (inserted_count, skipped_count).
    """
    before = _row_count(conn)
    rows = [[obs.to_dict()[f] for f in SCHEMA_FIELDS] for obs in observations]
    conn.executemany(_INSERT, rows)
    conn.commit()
    after = _row_count(conn)
    inserted = after - before
    skipped = len(observations) - inserted
    logger.info(f"Inserted {inserted}, skipped {skipped} duplicates (total rows: {after})")
    return inserted, skipped


def _row_count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]


def load_all_df(conn: sqlite3.Connection) -> pd.DataFrame:
    df = pd.read_sql_query(
        f"SELECT {','.join(SCHEMA_FIELDS)} FROM observations", conn
    )
    _cast_df(df)
    return df


def _cast_df(df: pd.DataFrame) -> None:
    int_cols = [
        "stay_length", "stops_outbound", "stops_inbound",
        "duration_outbound_minutes", "duration_inbound_minutes",
        "days_before_departure",
    ]
    float_cols = ["price_total_usd", "price_original"]
    for col in int_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(-1).astype(int)
    for col in float_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")


def export_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    logger.info(f"Exported {len(df)} rows → {path}")


def load_csv(path: Path) -> list[FlightObservation]:
    observations = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            observations.append(from_dict(dict(row)))
    return observations
