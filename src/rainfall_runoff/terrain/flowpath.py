"""Longest D8 flow path and Kirpich time of concentration (proposal under D002/D014).

Kirpich (1940) time of concentration, in minutes::

    tc = 0.0195 L^0.77 S^-0.385

with L the longest flow-path length (m) and S = H / L its mean slope (H the
elevation drop along the path, m). The formula was fitted on small rural
catchments; outside that domain it is an order-of-magnitude estimate only
(citation to be verified under D008).

D8 pointer codes follow WhiteboxTools: 1 NE, 2 E, 4 SE, 8 S, 16 SW, 32 W, 64 NW, 128 N.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

WBT_D8 = {
    1: (-1, 1),
    2: (0, 1),
    4: (1, 1),
    8: (1, 0),
    16: (1, -1),
    32: (0, -1),
    64: (-1, -1),
    128: (-1, 0),
}


@dataclass(frozen=True)
class FlowPath:
    length_m: float
    drop_m: float
    head_rowcol: tuple[int, int]

    @property
    def slope(self) -> float:
        return self.drop_m / self.length_m if self.length_m > 0 else 0.0


def longest_flow_path(
    pointer: npt.ArrayLike, elevation: npt.ArrayLike, outlet: tuple[int, int], cell_m: float
) -> FlowPath:
    """Longest upstream D8 path to ``outlet`` (row, col) on a square grid of ``cell_m``."""
    ptr = np.asarray(pointer)
    z = np.asarray(elevation, dtype=np.float64)
    nr, nc = ptr.shape
    dist = np.full(ptr.shape, -1.0)
    r0, c0 = outlet
    dist[r0, c0] = 0.0
    queue = deque([(r0, c0)])
    while queue:
        r, c = queue.popleft()
        for code, (dr, dc) in WBT_D8.items():
            rr, cc = r - dr, c - dc
            if 0 <= rr < nr and 0 <= cc < nc and dist[rr, cc] < 0 and ptr[rr, cc] == code:
                step = cell_m * (np.sqrt(2.0) if dr and dc else 1.0)
                dist[rr, cc] = dist[r, c] + step
                queue.append((rr, cc))
    hr, hc = np.unravel_index(int(np.argmax(dist)), dist.shape)
    drop = float(z[hr, hc] - z[r0, c0])
    return FlowPath(float(dist[hr, hc]), max(drop, 0.0), (int(hr), int(hc)))


def kirpich_tc_hours(length_m: float, slope: float) -> float:
    """Kirpich (1940) time of concentration in hours."""
    if length_m <= 0 or slope <= 0:
        raise ValueError("length and slope must be > 0")
    return float(0.0195 * length_m**0.77 * slope**-0.385 / 60.0)
