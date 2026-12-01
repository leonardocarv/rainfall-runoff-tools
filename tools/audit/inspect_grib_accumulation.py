"""Audit helper: read accumulation metadata from a precipitation GRIB and de-accumulate it.

Usage (inside the project env): python tools/audit/inspect_grib_accumulation.py <file.grib>

For each message it reads the base time (dataDate/dataTime), startStep/endStep,
stepType and units. It then builds the accumulation windows from those keys,
not from assumptions, and runs rainfall_runoff.forcing.accumulation.deaccumulate.
"""

from __future__ import annotations

import collections
import sys

import eccodes
import numpy as np

from rainfall_runoff.forcing.accumulation import deaccumulate, depth_to_mm

path = sys.argv[1]
recs = []
with open(path, "rb") as fh:
    while (gid := eccodes.codes_grib_new_from_file(fh)) is not None:
        try:
            g = {k: eccodes.codes_get(gid, k) for k in (
                "shortName", "units", "dataDate", "dataTime", "stepType", "startStep",
                "endStep", "stepUnits", "validityDate", "validityTime", "Ni", "Nj",
                "latitudeOfFirstGridPointInDegrees", "longitudeOfFirstGridPointInDegrees",
                "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees")}
            g["values"] = eccodes.codes_get_values(gid)
            g["missing"] = eccodes.codes_get(gid, "numberOfMissing")
        finally:
            eccodes.codes_release(gid)
        recs.append(g)

print("messages", len(recs))
for key in ("shortName", "units", "stepType", "stepUnits", "Ni", "Nj",
            "latitudeOfFirstGridPointInDegrees", "longitudeOfFirstGridPointInDegrees",
            "iDirectionIncrementInDegrees", "jDirectionIncrementInDegrees"):
    print(f"{key}: {dict(collections.Counter(r[key] for r in recs))}")
print("dataTime:", dict(collections.Counter(r["dataTime"] for r in recs)))
print("startStep->endStep:", sorted(collections.Counter(
    (r["startStep"], r["endStep"]) for r in recs).items())[:30])
print("missing values total:", sum(r["missing"] for r in recs))


def t(date: int, hhmm: int) -> np.datetime64:
    s = f"{date}"
    return np.datetime64(f"{s[:4]}-{s[4:6]}-{s[6:]}T{hhmm // 100:02d}:{hhmm % 100:02d}:00", "s")


assert all(r["stepUnits"] == 1 for r in recs), "steps not in hours"
base = np.array([t(r["dataDate"], r["dataTime"]) for r in recs])
start = base + np.array([r["startStep"] for r in recs]).astype("timedelta64[h]")
end = base + np.array([r["endStep"] for r in recs]).astype("timedelta64[h]")
valid = np.array([t(r["validityDate"], r["validityTime"]) for r in recs])
print("window_end == validity time for all:", bool(np.all(end == valid)))
order = np.argsort(end, kind="stable")
start, end = start[order], end[order]
vals = np.stack([recs[i]["values"] for i in order])
vals = np.where(vals == 9999, np.nan, vals)  # eccodes default missingValue
units = recs[0]["units"]
r = deaccumulate(start, end, depth_to_mm(vals, units))
lengths = (r.interval_end - r.interval_start).astype("timedelta64[h]").astype(int)
print("interval lengths (h):", dict(collections.Counter(lengths.tolist())))
print("contiguous:", bool(np.all(r.interval_start[1:] == r.interval_end[:-1])))
print("first/last interval:", r.interval_start[0], "->", r.interval_end[-1])
print("flags:", dict(collections.Counter(r.flag.ravel().tolist())))
raw = depth_to_mm(vals, units)
print("raw min (mm):", float(np.nanmin(raw)), " values < 0:", int((raw < 0).sum()),
      " exact zeros:", int((raw == 0).sum()), "of", raw.size)
d = r.depth
cell_tot = np.nansum(d, axis=0)
print(f"monthly total per cell (mm): min {cell_tot.min():.1f} mean {cell_tot.mean():.1f} "
      f"max {cell_tot.max():.1f}")
print(f"max hourly (mm): {np.nanmax(d):.2f} at {r.interval_end[np.nanargmax(d) // d.shape[1]]}")
dom = np.nanmean(d, axis=1)
print("domain-mean hourly, top 5 (mm):",
      [(str(r.interval_end[i]), round(float(dom[i]), 2)) for i in np.argsort(dom)[-5:][::-1]])
