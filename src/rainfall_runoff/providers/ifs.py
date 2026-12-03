"""ECMWF IFS open-data forecast forcing (D022, approved 2026-12-03).

Access: anonymous HTTPS to the ECMWF open-data server (``data.ecmwf.int``, about 3 days
online) with the official AWS Open Data mirror (``ecmwf-forecasts`` bucket, longer retention)
as fallback; licence CC-BY-4.0. Product: IFS high-resolution forecast (``oper``), 0.25°,
cycles 00/06/12/18 UTC, steps every 3 h. Each step file is global; only the 8 surface
messages needed are fetched, by HTTP byte range from the step's JSON-lines ``.index``
(about 3.9 MB per step, at most 4 concurrent range requests), decoded with eccodes,
cropped to the case box and stored as a small ``.npz`` per step (the global bytes are
discarded). Paced requests, bounded retries, atomic writes, provenance manifest.

Conventions verified on cycle 2026-12-03 00 UTC (index files): ``tp`` (m), ``ssrd``/``strd``
(J m-2) accumulated from the cycle start, constant zero at step 0; ``2t``, ``2d``, ``10u``,
``10v``, ``sp`` instantaneous.

Hourly disaggregation of each 3-h step window (the model is hourly):

* ``tp`` and ``strd``: the window increment is split equally over its three hours;
* ``ssrd``: split in proportion to the top-of-atmosphere insolation of each hour at each
  cell (solar geometry, Spencer 1971 declination and equation of time), which conserves the
  window total and keeps night hours at zero; a window with no insolation is split equally;
* instantaneous fields: linear in time between steps; interval means are the mean of the two
  ends, as for ERA5.

Small negative window increments within the packing precision (plus a radiation margin, as
for GFS) are set to zero and counted; larger ones raise. Never differences across cycles.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt

from rainfall_runoff.forcing.meteo import GriddedHours
from rainfall_runoff.provenance import AssetRecord, append_manifest, sha256_file
from rainfall_runoff.providers.gfs import BBox, FetchReport, cycle_tag

HOSTS = (
    "https://data.ecmwf.int/forecasts",
    "https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com",
)
PARAMS = {
    "tp": "tp",
    "ssrd": "ssrd",
    "strd": "strd",
    "2t": "t2m",
    "2d": "d2m",
    "10u": "u10",
    "10v": "v10",
    "sp": "sp",
}
ACCUM = ("tp", "ssrd", "strd")
STEP_H = 3
RAD_MARGIN_J = {"tp": 0.0, "ssrd": 6000.0, "strd": 6000.0}  # per 3-h window
LICENSE = "CC-BY-4.0 (ECMWF open data)"

Array = npt.NDArray[np.float64]
RangeOpener = Callable[[str, tuple[int, int] | None, float], bytes]


class IFSError(RuntimeError):
    pass


def step_url(host: str, cycle: datetime, step: int, ext: str) -> str:
    stamp = f"{cycle:%Y%m%d%H}0000"
    return f"{host}/{cycle:%Y%m%d}/{cycle:%H}z/ifs/0p25/oper/{stamp}-{step}h-oper-fc.{ext}"


def step_file(root: Path, cycle: datetime, step: int) -> Path:
    return root / cycle_tag(cycle) / f"ifs_{cycle_tag(cycle)}_s{step:03d}.npz"


def steps_for_leads(leads: Iterable[int]) -> list[int]:
    """3-hourly steps that bracket the hourly intervals ending at ``leads``."""
    lds = sorted(set(int(x) for x in leads))
    if not lds or lds[0] < 0:
        raise IFSError("leads must be >= 0")
    lo = STEP_H * ((max(lds[0], 1) - 1) // STEP_H)
    hi = STEP_H * -(-lds[-1] // STEP_H)
    return list(range(lo, hi + 1, STEP_H))


def _http_get(url: str, byte_range: tuple[int, int] | None, timeout: float) -> bytes:
    headers = {"User-Agent": "rainfall-runoff-tools"}
    if byte_range is not None:
        headers["Range"] = f"bytes={byte_range[0]}-{byte_range[1]}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return bytes(r.read())


def _decode_crop(msg: bytes, box: BBox) -> tuple[str, Array, Array, Array, float]:
    import eccodes

    h = eccodes.codes_new_from_message(msg)
    try:
        name = str(eccodes.codes_get(h, "shortName"))
        nj, ni = eccodes.codes_get(h, "Nj"), eccodes.codes_get(h, "Ni")
        vals = np.asarray(eccodes.codes_get_values(h), dtype=np.float64).reshape(nj, ni)
        if eccodes.codes_get(h, "bitmapPresent"):
            vals = np.where(vals == eccodes.codes_get(h, "missingValue"), np.nan, vals)
        lat0 = eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees")
        lat1 = eccodes.codes_get(h, "latitudeOfLastGridPointInDegrees")
        lon0 = eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")
        lon1 = eccodes.codes_get(h, "longitudeOfLastGridPointInDegrees")
        quantum = 2.0 ** eccodes.codes_get(h, "binaryScaleFactor") / 10.0 ** eccodes.codes_get(
            h, "decimalScaleFactor"
        )
    finally:
        eccodes.codes_release(h)
    lat = np.linspace(lat0, lat1, nj)
    lon = np.linspace(lon0, lon1 if lon1 > lon0 else lon1 + 360.0, ni)
    lon = np.where(lon >= 180.0, lon - 360.0, lon)
    eps = 1e-6
    rows = np.nonzero((lat <= box.north + eps) & (lat >= box.south - eps))[0]
    cols = np.nonzero((lon >= box.west - eps) & (lon <= box.east + eps))[0]
    if rows.size == 0 or cols.size == 0:
        raise IFSError("box outside the IFS grid")
    sub = vals[np.ix_(rows, cols)]
    return name, lat[rows], lon[cols], sub, float(quantum)


def fetch_cycle(
    root: Path,
    cycle: datetime,
    steps: Iterable[int],
    box: BBox,
    *,
    pause_s: float = 0.2,
    stop_at_missing: bool = True,
    retries: int = 2,
    timeout_s: float = 60.0,
    workers: int = 4,
    opener: RangeOpener = _http_get,
    sleep: Callable[[float], None] = time.sleep,
) -> FetchReport:
    """Fetch, crop and store the steps of one cycle (existing step files are kept).

    A step whose index is on no host counts as missing; by default the later steps are not
    requested (they are published in order). ``FetchReport.fetched``/``missing`` hold steps."""
    rep = FetchReport(cycle)
    manifest = root / "manifest.jsonl"
    steps_list = sorted(set(steps))
    for step in steps_list:
        dest = step_file(root, cycle, step)
        if dest.exists():
            rep.existing.append(step)
            continue
        got: dict[str, Any] | None = None
        err = ""
        used = ""
        for host in HOSTS:
            idx_url = step_url(host, cycle, step, "index")
            try:
                sleep(pause_s)
                text = opener(idx_url, None, timeout_s).decode("utf-8")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                err = f"index {type(exc).__name__}: {exc}"
                continue
            try:
                recs = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
            except json.JSONDecodeError:
                err = "index is not JSON lines"
                continue
            sel = {
                r["param"]: r
                for r in recs
                if r.get("param") in PARAMS and r.get("levtype") == "sfc"
            }
            if set(sel) != set(PARAMS):
                err = f"index lacks {sorted(set(PARAMS) - set(sel))}"
                continue
            fields: dict[str, Any] = {}

            def get_msg(
                p: str, r: dict[str, Any], host: str = host, step: int = step
            ) -> tuple[str, bytes, str]:
                rng = (int(r["_offset"]), int(r["_offset"]) + int(r["_length"]) - 1)
                e = ""
                for attempt in range(retries + 1):
                    sleep(pause_s if attempt == 0 else pause_s * 10 * attempt)
                    try:
                        return p, opener(step_url(host, cycle, step, "grib2"), rng, timeout_s), ""
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        e = f"{p} {type(exc).__name__}: {exc}"
                return p, b"", e

            with ThreadPoolExecutor(max_workers=workers) as pool:
                msgs = list(pool.map(lambda kv: get_msg(*kv), sel.items()))
            bad = [
                (p, e)
                for p, m, e in msgs
                if m[:4] != b"GRIB" or len(m) != int(sel[p]["_length"])  # Range not honoured
            ]
            if bad:
                err = f"{host}: {bad[0][1] or bad[0][0] + ' not a single GRIB message'}"
                continue
            try:
                for p, msg, _ in msgs:
                    name, lat, lon, vals, q = _decode_crop(msg, box)
                    if name != p:
                        raise IFSError(f"index says {p}, message is {name}")
                    fields[PARAMS[p]] = vals
                    fields[f"quantum_{PARAMS[p]}"] = np.float64(q)
                    fields["lat"], fields["lon"] = lat, lon
            except Exception as exc:  # decoding problems count as missing (GFS fallback)
                err = f"{host}: decode {type(exc).__name__}: {exc}"
                continue
            got, used = fields, host
            break
        if got is None:
            rep.missing.append(step)
            rep.errors[step] = err
            if stop_at_missing:
                rep.missing += [s for s in steps_list if s > step]
                break
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part.npz")
        np.savez(part, **got)
        part.replace(dest)
        rep.fetched.append(step)
        append_manifest(
            manifest,
            AssetRecord(
                asset_id=f"ifs_{cycle_tag(cycle)}_s{step:03d}",
                provider=f"ECMWF open data ({used})",
                product="IFS oper 0.25° surface fields, cropped (8 parameters)",
                version="operational IFS",
                source=step_url(used, cycle, step, "grib2"),
                license=LICENSE,
                local_path=dest.relative_to(root).as_posix(),
                sha256=sha256_file(dest),
                size_bytes=dest.stat().st_size,
                bbox_lonlat=(box.west, box.south, box.east, box.north),
                crs="EPSG:4326 (regular 0.25° lat/lon)",
                native_resolution="0.25°, 3-hourly steps",
                time_coverage=(
                    f"{cycle:%Y-%m-%dT%H}:00:00Z",
                    f"{cycle + timedelta(hours=step):%Y-%m-%dT%H}:00:00Z",
                ),
            ),
        )
    return rep


# ---------------------------------------------------------------- solar geometry


def _toa_weights(
    lat: Array, lon: Array, hour_starts: npt.NDArray[np.datetime64], sub: int = 12
) -> Array:
    """Integral of max(cos zenith, 0) over each hour (arbitrary units), shape (H, ny, nx)."""
    out = np.zeros((hour_starts.size, lat.size, lon.size))
    phi = np.deg2rad(lat)[:, None]
    for i, t0 in enumerate(hour_starts):
        for k in range(sub):
            t = t0 + np.timedelta64(int((k + 0.5) * 3600 / sub), "s")
            day = (t - t.astype("datetime64[Y]")).astype("timedelta64[s]").astype(float) / 86400
            g = 2 * np.pi * day / 365.0
            dec = (
                0.006918
                - 0.399912 * np.cos(g)
                + 0.070257 * np.sin(g)
                - 0.006758 * np.cos(2 * g)
                + 0.000907 * np.sin(2 * g)
                - 0.002697 * np.cos(3 * g)
                + 0.00148 * np.sin(3 * g)
            )
            eot_min = 229.18 * (
                0.000075
                + 0.001868 * np.cos(g)
                - 0.032077 * np.sin(g)
                - 0.014615 * np.cos(2 * g)
                - 0.040849 * np.sin(2 * g)
            )
            utc_h = (t - t.astype("datetime64[D]")).astype("timedelta64[s]").astype(float) / 3600
            solar_h = utc_h + lon[None, :] / 15.0 + eot_min / 60.0
            ha = np.deg2rad(15.0 * (solar_h - 12.0))
            cosz = np.sin(phi) * np.sin(dec) + np.cos(phi) * np.cos(dec) * np.cos(ha)
            out[i] += np.maximum(cosz, 0.0)
    return out / sub


# ---------------------------------------------------------------- reading


def read_cycle(root: Path, cycle: datetime, leads: Iterable[int]) -> GriddedHours:
    """Hourly intervals ending at ``cycle + lead`` (leads >= 1, consecutive), disaggregated
    from the 3-hourly steps on disk. A missing step makes its hours NaN (never zero)."""
    lds = sorted(set(int(x) for x in leads))
    if not lds or lds[0] < 1 or lds != list(range(lds[0], lds[-1] + 1)):
        raise IFSError("leads must be consecutive integers >= 1")
    steps = steps_for_leads(lds)
    data: dict[int, dict[str, Array]] = {}
    lat = lon = None
    for s in steps:
        f = step_file(root, cycle, s)
        if f.exists():
            with np.load(f) as z:
                data[s] = {k: z[k] for k in z.files}
            lat, lon = data[s]["lat"], data[s]["lon"]
    if lat is None or lon is None:
        raise IFSError(f"no IFS steps for cycle {cycle_tag(cycle)} in {root}")
    for s in data:
        if data[s]["lat"].shape != lat.shape or data[s]["lon"].shape != lon.shape:
            raise IFSError("grid differs between steps")
    base = np.datetime64(cycle.astimezone(UTC).replace(tzinfo=None), "s")
    ends = base + np.array(lds, dtype="timedelta64[h]").astype("timedelta64[s]")
    shape = (len(lds), lat.size, lon.size)
    out = {
        k: np.full(shape, np.nan) for k in ("tp", "ssrd", "strd", "t2m", "d2m", "u10", "v10", "sp")
    }
    notes: dict[str, int] = {f"{k}_rounded_to_zero": 0 for k in ACCUM}
    for s0 in steps[:-1]:
        s1 = s0 + STEP_H
        hours = [ld for ld in range(s0 + 1, s1 + 1) if ld in lds]
        if not hours or s0 not in data or s1 not in data:
            continue
        idx = [lds.index(ld) for ld in hours]
        starts = base + np.array([ld - 1 for ld in range(s0 + 1, s1 + 1)], "timedelta64[h]")
        w = _toa_weights(lat, lon, starts.astype("datetime64[s]"))
        wsum = w.sum(axis=0)
        for k in ACCUM:
            d = data[s1][k] - data[s0][k]
            tol = (
                max(float(data[s1][f"quantum_{k}"]), float(data[s0][f"quantum_{k}"]))
                + RAD_MARGIN_J[k]
                + 1e-9
            )
            if np.any(d < -tol):
                raise IFSError(f"{k}: negative window increment in cycle {cycle_tag(cycle)}")
            notes[f"{k}_rounded_to_zero"] += int((d < 0).sum())
            d = np.maximum(d, 0.0)
            if k == "ssrd":
                frac = np.where(wsum > 0, w / np.where(wsum > 0, wsum, 1.0), 1.0 / STEP_H)
            else:
                frac = np.full(w.shape, 1.0 / STEP_H)
            scale = 1000.0 if k == "tp" else 1.0  # m -> mm
            for j, ld in enumerate(range(s0 + 1, s1 + 1)):
                if ld in lds:
                    out[k][lds.index(ld)] = d * frac[j] * scale
        for k in ("t2m", "d2m", "u10", "v10", "sp"):
            a, b = data[s0][k], data[s1][k]
            for i, ld in zip(idx, hours, strict=True):
                f_end = (ld - s0) / STEP_H
                f_beg = (ld - 1 - s0) / STEP_H
                out[k][i] = 0.5 * ((a + (b - a) * f_end) + (a + (b - a) * f_beg))
    notes["missing_steps"] = sum(1 for s in steps if s not in data)
    order = np.argsort(lat)[::-1]
    return GriddedHours(
        interval_end=ends,
        lat=lat[order],
        lon=lon,
        tp_mm=out["tp"][:, order],
        ssrd_j=out["ssrd"][:, order],
        strd_j=out["strd"][:, order],
        t2m_k=out["t2m"][:, order],
        d2m_k=out["d2m"][:, order],
        u10=out["u10"][:, order],
        v10=out["v10"][:, order],
        sp_pa=out["sp"][:, order],
        source=f"ifs:{cycle_tag(cycle)}",
        notes=notes,
    )
