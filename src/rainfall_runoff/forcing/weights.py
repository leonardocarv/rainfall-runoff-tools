"""Fractional-area weights of a regular lat/lon forcing grid per catchment (D003).

The weight of forcing cell (i, j) for catchment k is the share of the
catchment's terrain cells whose centres fall inside that forcing cell (cells
are boxes of the grid spacing centred on the grid points). Weights of each
catchment sum to 1. A catchment cell outside the forcing grid is an error,
never silently dropped.
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt
from pyproj import Transformer

Array = npt.NDArray[np.float64]


def area_weights(
    labels: npt.ArrayLike,
    transform: tuple[float, float, float, float, float, float],
    crs: str,
    lat: npt.ArrayLike,
    lon: npt.ArrayLike,
    label_ids: list[int],
) -> Array:
    """Weights of shape (len(label_ids), len(lat), len(lon)).

    ``transform`` is the affine (a, b, c, d, e, f) of the label raster
    (x = a col + b row + c, y = d col + e row + f, pixel corner convention);
    ``lat``/``lon`` are the 1-D grid-point coordinates (regular spacing).
    """
    lab = np.asarray(labels)
    la = np.asarray(lat, dtype=np.float64)
    lo = np.asarray(lon, dtype=np.float64)
    if la.ndim != 1 or lo.ndim != 1 or la.size < 2 or lo.size < 2:
        raise ValueError("lat and lon must be 1-D with at least 2 points")
    dlat = la[1] - la[0]
    dlon = lo[1] - lo[0]
    if not (np.allclose(np.diff(la), dlat) and np.allclose(np.diff(lo), dlon)):
        raise ValueError("forcing grid must be regular")
    a, b, c, d, e, f = transform
    to_geo = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    out = np.zeros((len(label_ids), la.size, lo.size))
    for k, lid in enumerate(label_ids):
        rows, cols = np.nonzero(lab == lid)
        if rows.size == 0:
            raise ValueError(f"label {lid} has no cells")
        x = a * (cols + 0.5) + b * (rows + 0.5) + c
        y = d * (cols + 0.5) + e * (rows + 0.5) + f
        glon, glat = to_geo.transform(x, y)
        i = np.rint((np.asarray(glat) - la[0]) / dlat).astype(int)
        j = np.rint((np.asarray(glon) - lo[0]) / dlon).astype(int)
        if i.min() < 0 or i.max() >= la.size or j.min() < 0 or j.max() >= lo.size:
            raise ValueError(f"label {lid} extends outside the forcing grid")
        np.add.at(out[k], (i, j), 1.0)
        out[k] /= rows.size
    return out
