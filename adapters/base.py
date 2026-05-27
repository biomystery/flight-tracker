"""Abstract base class for all source adapters."""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from src.schema import FlightObservation

logger = logging.getLogger(__name__)


class BaseAdapter(ABC):
    name: str = "base"

    @abstractmethod
    def parse(
        self,
        raw_input: Optional[Path | str] = None,
        **kwargs,
    ) -> list[FlightObservation]:
        """Parse raw input and return a list of normalized observations."""
        raise NotImplementedError

    def ingest(
        self,
        raw_input: Optional[Path | str] = None,
        **kwargs,
    ) -> list[FlightObservation]:
        """Parse, validate (warn on issues), and return all observations.

        Observations with validation issues are kept but logged as warnings.
        Strict filtering happens downstream in src.filters.
        """
        observations = self.parse(raw_input, **kwargs)
        for obs in observations:
            issues = obs.validate()
            if issues:
                logger.warning(
                    f"[{self.name}] record {obs.record_id}: {'; '.join(issues)}"
                )
        logger.info(f"[{self.name}] ingested {len(observations)} observation(s)")
        return observations


def get_adapter(name: str) -> BaseAdapter:
    """Return an adapter instance by name."""
    from adapters.mock_source import MockSource
    from adapters.trip_manual import TripManualAdapter
    from adapters.google_flights_manual import GoogleFlightsManualAdapter
    from adapters.skyscanner_manual import SkyscannerManualAdapter

    registry: dict[str, type[BaseAdapter]] = {
        "mock": MockSource,
        "trip_manual": TripManualAdapter,
        "google_flights_manual": GoogleFlightsManualAdapter,
        "skyscanner_manual": SkyscannerManualAdapter,
    }
    if name not in registry:
        raise ValueError(
            f"Unknown adapter '{name}'. Available: {', '.join(registry.keys())}"
        )
    return registry[name]()
