"""Forcing-provider interface.

Concrete providers (ERA5, ERA5-Land, IFS, GFS, WRF, ...) are added after the
forcing decision (D003). Each must declare how its precipitation is
accumulated so that :func:`rainfall_runoff.forcing.accumulation.deaccumulate`
receives correct window bounds.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable


class AccumulationKind(StrEnum):
    PER_RECORD = "per_record"  # each record is its own window (e.g. ERA5 hourly tp)
    FROM_DAILY_RESET = "from_daily_reset"  # running total since a daily reset
    FROM_FORECAST_START = "from_forecast_start"  # running total since cycle start
    BUCKET = "bucket"  # running total reset every N hours within a cycle
    RATE = "rate"  # mean rate over the record interval


@dataclass(frozen=True)
class ProductDescription:
    provider: str
    product: str
    version: str
    license: str
    native_grid: str
    precipitation_variable: str
    precipitation_units: str
    accumulation: AccumulationKind
    is_forecast: bool
    documentation_url: str


@runtime_checkable
class ForcingProvider(Protocol):
    def describe(self) -> ProductDescription:
        ...
