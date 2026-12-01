"""Model interface and water-balance accounting.

No hydrological structure is implemented here; concrete models are added only
after their equations are approved (decision D002). Every model must report
its fluxes and storages so that the balance below can be checked each step:

    P + external_inflow - ET - Q - other_outflow - (S_end - S_start) = residual

with every term non-negative.

All terms are volumes (or depths over the same area) for the same interval.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np


@dataclass(frozen=True)
class WaterBalance:
    """Water balance of one interval (or an aggregate of consecutive intervals).

    All terms are non-negative volumes or depths. Signed exchanges (e.g. a
    reach that can lose water to groundwater) need a separately approved term;
    they are not representable here by design.
    """

    precipitation: float
    external_inflow: float
    evapotranspiration: float
    discharge: float
    other_outflow: float
    storage_start: float
    storage_end: float

    def _terms(self) -> np.ndarray:
        return np.array(
            [
                self.precipitation,
                self.external_inflow,
                self.evapotranspiration,
                self.discharge,
                self.other_outflow,
                self.storage_start,
                self.storage_end,
            ]
        )

    @property
    def residual(self) -> float:
        return (
            self.precipitation
            + self.external_inflow
            - self.evapotranspiration
            - self.discharge
            - self.other_outflow
            - (self.storage_end - self.storage_start)
        )

    @property
    def throughput(self) -> float:
        """Sum of all fluxes (inputs and outputs) in the interval."""
        return (
            self.precipitation
            + self.external_inflow
            + self.evapotranspiration
            + self.discharge
            + self.other_outflow
        )

    def check(self, abs_tol: float, rel_tol: float = 0.0) -> None:
        """Raise if a term is invalid or the residual exceeds the tolerance.

        The allowed residual is ``abs_tol + rel_tol * throughput``; it scales
        with the water that moved in the interval, not with the storage, so a
        large store cannot hide water creation. Tolerances must be proposed
        and approved before acceptance tests use them (docs/ROADMAP.md).
        """
        for name, tol in (("abs_tol", abs_tol), ("rel_tol", rel_tol)):
            if not (np.isfinite(tol) and tol >= 0):
                raise ValueError(f"{name} must be finite and >= 0, got {tol}")
        terms = self._terms()
        if not np.all(np.isfinite(terms)):
            raise ValueError(f"non-finite water-balance term: {self}")
        if np.any(terms < 0):
            raise ValueError(f"negative water-balance term: {self}")
        allowed = abs_tol + rel_tol * self.throughput
        if abs(self.residual) > allowed:
            raise ValueError(
                f"water-balance residual {self.residual:.6g} exceeds tolerance {allowed:.6g}"
            )


def aggregate_balances(steps: Sequence[WaterBalance], storage_tol: float = 0.0) -> WaterBalance:
    """Sum consecutive interval balances into one run balance.

    Raises if the storage at the end of one step differs from the start of the
    next by more than ``storage_tol`` (a hidden reset or water injection).
    Checking the aggregate catches drift that per-step tolerances would allow.
    """
    if not steps:
        raise ValueError("no steps to aggregate")
    if not (np.isfinite(storage_tol) and storage_tol >= 0):
        raise ValueError("storage_tol must be finite and >= 0")
    for i in range(1, len(steps)):
        if abs(steps[i].storage_start - steps[i - 1].storage_end) > storage_tol:
            raise ValueError(f"storage discontinuity between steps {i - 1} and {i}")
    return WaterBalance(
        precipitation=sum(s.precipitation for s in steps),
        external_inflow=sum(s.external_inflow for s in steps),
        evapotranspiration=sum(s.evapotranspiration for s in steps),
        discharge=sum(s.discharge for s in steps),
        other_outflow=sum(s.other_outflow for s in steps),
        storage_start=steps[0].storage_start,
        storage_end=steps[-1].storage_end,
    )


@runtime_checkable
class RainfallRunoffModel(Protocol):
    """Contract for a lumped model applied to one (incremental) basin."""

    name: str
    timestep_seconds: int

    def initial_state(self, parameters: dict[str, float]) -> dict[str, float]:
        """Initial storages (mm). Must be non-negative."""
        ...

    def step(
        self,
        state: dict[str, float],
        parameters: dict[str, float],
        precipitation_mm: float,
        pet_mm: float,
    ) -> tuple[dict[str, float], dict[str, float]]:
        """Advance one timestep; return (new_state, fluxes_mm).

        ``fluxes_mm`` must contain at least ``actual_et`` and ``runoff``.
        Missing forcing (NaN) must raise, never be treated as zero.
        """
        ...

    def total_storage(self, state: dict[str, float]) -> float:
        ...

    def describe(self) -> dict[str, Any]:
        """Equations, citations, parameter bounds and state update order."""
        ...
