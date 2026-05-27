"""Shared utilities: config loading, logging, date helpers."""
from __future__ import annotations

import logging
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import yaml

_CONFIG_CACHE: Optional[dict] = None
_DEFAULT_CONFIG_PATH = Path("config.yaml")


def load_config(path: Path = _DEFAULT_CONFIG_PATH) -> dict:
    global _CONFIG_CACHE
    if _CONFIG_CACHE is None:
        with open(path) as f:
            _CONFIG_CACHE = yaml.safe_load(f)
    return _CONFIG_CACHE


def reset_config_cache() -> None:
    global _CONFIG_CACHE
    _CONFIG_CACHE = None


def setup_logging(level: int = logging.INFO) -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stderr,
    )


def date_range(start: str | date, end: str | date) -> list[date]:
    if isinstance(start, str):
        start = date.fromisoformat(start)
    if isinstance(end, str):
        end = date.fromisoformat(end)
    out = []
    cur = start
    while cur <= end:
        out.append(cur)
        cur += timedelta(days=1)
    return out


def return_date(departure: str | date, stay_days: int) -> date:
    if isinstance(departure, str):
        departure = date.fromisoformat(departure)
    return departure + timedelta(days=stay_days)


def ensure_dirs(*paths: Path) -> None:
    for p in paths:
        p.mkdir(parents=True, exist_ok=True)
