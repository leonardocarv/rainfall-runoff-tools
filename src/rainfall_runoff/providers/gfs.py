"""NOAA GFS 0.25° forecast forcing through the NOMADS grib filter (D003, D018).

Access (approved 2026-12-02, D018): anonymous HTTPS to
``https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl``, one request per lead,
subset to the case box and to the variables below; paced requests, bounded retries,
atomic writes and a provenance manifest. Licence: US Government work, public domain.

Conventions verified on cycle 2026-12-01 00 UTC (sample in the session scratchpad,
not committed):

* APCP (``tp``, kg m-2) is delivered twice from f007 on: a 6-h bucket (``6-7``) and a
  total from the cycle start (``0-7``); f001–f006 carry ``0-n`` only (twice). The reader
  keeps the message with the **earliest window start** (the cycle total), so every lead
  shares one window and :func:`deaccumulate` differences consecutive leads;
* DSWRF/DLWRF (``sdswrf``/``sdlwrf``, W m-2) are **averages** over 6-h buckets
  (``0-1 … 0-6``, ``6-7 … 6-12``); they are converted to energy (average × window
  length) and then de-accumulated with their own window starts;
* 2 m temperature/dew point, 10 m wind and surface pressure are instantaneous; f000 has
  them but no APCP/radiation;
* packing: APCP totals are quantised to 1/16 mm (hourly increments too); radiation
  averages to 0.02–1 W m-2, so small negative increments at dusk are rounding (see below);
* grid: latitudes ascending from the south edge, longitudes 0–360 (converted to ±180).

Never differences across cycles. A lead that is missing makes its intervals NaN; callers
decide (the operational chain stops instead of filling).
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from rainfall_runoff.forcing.accumulation import AccumulationFlag, deaccumulate
from rainfall_runoff.forcing.meteo import GriddedHours
from rainfall_runoff.provenance import AssetRecord, append_manifest, sha256_file
from rainfall_runoff.providers.base import AccumulationKind, ProductDescription

FILTER_URL = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
NOMADS_VARS = ("APCP", "DSWRF", "DLWRF", "TMP", "DPT", "UGRD", "VGRD", "PRES")
NOMADS_LEVELS = ("surface", "2_m_above_ground", "10_m_above_ground")
# (shortName, typeOfLevel, level) -> field name
_WANT = {
    ("tp", "surface", 0): "tp",
    ("sdswrf", "surface", 0): "ssrd",
    ("sdlwrf", "surface", 0): "strd",
    ("2t", "heightAboveGround", 2): "t2m",
    ("2d", "heightAboveGround", 2): "d2m",
    ("10u", "heightAboveGround", 10): "u10",
    ("10v", "heightAboveGround", 10): "v10",
    ("sp", "surface", 0): "sp",
}
# Negative increments are tolerated only up to the GRIB packing resolution of the two totals
# differenced (review B1, 2026-12-02: real sdswrf averages are packed at 0.02-1 W m-2, so at
# dusk avg x window differences reach -650 J m-2 per hour). The tolerance of a cycle is the
# largest packing quantum of its totals (>= half the sum of any two consecutive quanta), plus
# for radiation a margin of 2000 J m-2 (<= 0.6 W m-2 over the hour): real 18Z bridge cycles
# showed dusk increments of -504 J m-2 with a quantum of 432 J m-2 (bucket averages are not
# exactly consistent). Values within the tolerance become 0, flagged ROUNDED and counted.
RAD_MARGIN_J = {"tp": 0.0, "ssrd": 2000.0, "strd": 2000.0}
LICENSE = "Public domain (US Government work; NOAA/NCEP GFS)"
Opener = Callable[[str, float], bytes]


class GFSError(RuntimeError):
    pass


def describe() -> ProductDescription:
    return ProductDescription(
        provider="NOAA/NCEP via NOMADS",
        product="GFS 0.25° pgrb2 (grib filter subset)",
        version="operational GFS as delivered",
        license=LICENSE,
        native_grid="0.25° regular lat/lon",
        precipitation_variable="APCP",
        precipitation_units="kg m-2",
        accumulation=AccumulationKind.FROM_FORECAST_START,
        is_forecast=True,
        documentation_url="https://www.nco.ncep.noaa.gov/pmb/products/gfs/",
    )


@dataclass(frozen=True)
class BBox:
    north: float
    west: float
    south: float
    east: float


def cycle_tag(cycle: datetime) -> str:
    return cycle.strftime("%Y%m%d%H")


def lead_file(root: Path, cycle: datetime, lead: int) -> Path:
    return root / cycle_tag(cycle) / f"gfs.t{cycle:%H}z.pgrb2.0p25.f{lead:03d}.subset.grb2"


def filter_url(cycle: datetime, lead: int, box: BBox) -> str:
    q: list[tuple[str, str]] = [
        ("dir", f"/gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos"),
        ("file", f"gfs.t{cycle:%H}z.pgrb2.0p25.f{lead:03d}"),
    ]
    q += [(f"var_{v}", "on") for v in NOMADS_VARS]
    q += [(f"lev_{lv}", "on") for lv in NOMADS_LEVELS]
    q += [
        ("subregion", ""),
        ("toplat", f"{box.north}"),
        ("leftlon", f"{box.west % 360}"),
        ("rightlon", f"{box.east % 360}"),
        ("bottomlat", f"{box.south}"),
    ]
    return FILTER_URL + "?" + urllib.parse.urlencode(q)


def _http_get(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "rainfall-runoff-tools"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return bytes(r.read())


@dataclass
class FetchReport:
    cycle: datetime
    fetched: list[int] = field(default_factory=list)
    existing: list[int] = field(default_factory=list)
    missing: list[int] = field(default_factory=list)  # not published or failed after retries
    errors: dict[int, str] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return not self.missing


def fetch_cycle(
    root: Path,
    cycle: datetime,
    leads: Iterable[int],
    box: BBox,
    *,
    pause_s: float = 1.0,
    stop_at_missing: bool = True,
    retries: int = 2,
    timeout_s: float = 60.0,
    opener: Opener = _http_get,
    sleep: Callable[[float], None] = time.sleep,
) -> FetchReport:
    """Fetch subset leads of one cycle into ``root/<YYYYMMDDHH>/`` (existing files kept).

    A response that is not GRIB (NOMADS answers with an HTML page when the file is not
    published yet) counts as missing; nothing is written for it. Leads are published in
    order, so by default the remaining leads are not requested after the first missing one
    (they are all reported missing) — this keeps unpublished cycles cheap for NOMADS."""
    rep = FetchReport(cycle)
    manifest = root / "manifest.jsonl"
    leads_list = list(leads)
    for lead in leads_list:
        dest = lead_file(root, cycle, lead)
        if dest.exists():
            rep.existing.append(lead)
            continue
        url = filter_url(cycle, lead, box)
        data: bytes | None = None
        err = ""
        for attempt in range(retries + 1):
            sleep(pause_s if attempt == 0 else pause_s * 5 * attempt)
            try:
                body = opener(url, timeout_s)
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                err = f"{type(exc).__name__}: {exc}"
                continue
            if body[:4] == b"GRIB":
                data = body
                break
            err = "response is not GRIB (lead not published?)"
            break  # not published: retrying now does not help
        if data is None:
            rep.missing.append(lead)
            rep.errors[lead] = err
            if stop_at_missing:
                rest = [ld for ld in leads_list if ld > lead]
                rep.missing += rest
                break
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        part = dest.with_name(dest.name + ".part")
        part.write_bytes(data)
        part.replace(dest)
        rep.fetched.append(lead)
        append_manifest(
            manifest,
            AssetRecord(
                asset_id=f"gfs_{cycle_tag(cycle)}_f{lead:03d}",
                provider="NOAA/NCEP via NOMADS",
                product="GFS 0.25° pgrb2 grib-filter subset",
                version="operational GFS",
                source=url,
                license=LICENSE,
                local_path=dest.relative_to(root).as_posix(),
                sha256=sha256_file(dest),
                size_bytes=dest.stat().st_size,
                bbox_lonlat=(box.west, box.south, box.east, box.north),
                crs="EPSG:4326 (regular 0.25° lat/lon)",
                native_resolution="0.25°, hourly leads",
                time_coverage=(
                    f"{cycle:%Y-%m-%dT%H}:00:00Z",
                    f"{cycle + timedelta(hours=lead):%Y-%m-%dT%H}:00:00Z",
                ),
            ),
        )
    return rep


def _read_messages(path: Path) -> list[dict[str, Any]]:
    import eccodes

    out = []
    with open(path, "rb") as fh:
        while (h := eccodes.codes_grib_new_from_file(fh)) is not None:
            try:
                key = (
                    eccodes.codes_get(h, "shortName"),
                    eccodes.codes_get(h, "typeOfLevel"),
                    int(eccodes.codes_get(h, "level")),
                )
                if key not in _WANT:
                    continue
                rng = str(eccodes.codes_get(h, "stepRange"))
                a, _, b = rng.partition("-")
                nj, ni = eccodes.codes_get(h, "Nj"), eccodes.codes_get(h, "Ni")
                vals = np.asarray(eccodes.codes_get_values(h), dtype=np.float64).reshape(nj, ni)
                miss = eccodes.codes_get(h, "missingValue")
                if eccodes.codes_get(h, "bitmapPresent"):
                    vals = np.where(vals == miss, np.nan, vals)
                lat0 = eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees")
                lat1 = eccodes.codes_get(h, "latitudeOfLastGridPointInDegrees")
                lon0 = eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")
                lon1 = eccodes.codes_get(h, "longitudeOfLastGridPointInDegrees")
                out.append(
                    {
                        "field": _WANT[key],
                        "start": int(a) if b else int(a),
                        "end": int(b) if b else int(a),
                        "step_type": eccodes.codes_get(h, "stepType"),
                        "quantum": 2.0 ** eccodes.codes_get(h, "binaryScaleFactor")
                        / 10.0 ** eccodes.codes_get(h, "decimalScaleFactor"),
                        "values": vals,
                        "lat": np.linspace(lat0, lat1, nj),
                        "lon": np.linspace(lon0, lon1, ni),
                    }
                )
            finally:
                eccodes.codes_release(h)
    return out


def read_cycle(root: Path, cycle: datetime, leads: Iterable[int]) -> GriddedHours:
    """Hourly intervals ending at ``cycle + lead`` for each lead (>= 1, consecutive).

    Uses leads ``min(leads) - 1`` ... ``max(leads)`` on disk; a missing lead file makes
    the affected intervals NaN (never zero). Raises if the first needed file is absent."""
    lds = sorted(set(int(x) for x in leads))
    if not lds or lds[0] < 1 or lds != list(range(lds[0], lds[-1] + 1)):
        raise GFSError("leads must be consecutive integers >= 1")
    need = list(range(lds[0] - 1, lds[-1] + 1))
    acc: dict[str, dict[int, tuple[int, np.ndarray, float]]] = {"tp": {}, "ssrd": {}, "strd": {}}
    inst: dict[str, dict[int, np.ndarray]] = {k: {} for k in ("t2m", "d2m", "u10", "v10", "sp")}
    lat: np.ndarray | None = None
    lon: np.ndarray | None = None
    for lead in need:
        f = lead_file(root, cycle, lead)
        if not f.exists():
            continue
        for m in _read_messages(f):
            if (
                lat is not None
                and lon is not None
                and (m["lat"].shape != lat.shape or m["lon"].shape != lon.shape)
            ):
                raise GFSError(f"{f.name}: grid differs between messages")
            lat, lon = m["lat"], m["lon"]
            name = m["field"]
            if name in acc:
                if m["end"] != lead:
                    raise GFSError(f"{f.name}: {name} window ends at {m['end']}, not {lead}")
                total = m["values"]
                quantum = float(m.get("quantum", 0.0))
                if m["step_type"] == "avg":
                    seconds = (m["end"] - m["start"]) * 3600.0
                    total = total * seconds  # W m-2 -> J m-2
                    quantum *= seconds
                elif m["step_type"] != "accum":
                    raise GFSError(f"{f.name}: unexpected stepType {m['step_type']} for {name}")
                prev = acc[name].get(lead)
                if prev is None or m["start"] < prev[0]:  # keep the earliest window start
                    acc[name][lead] = (m["start"], total, quantum)
            else:
                inst[name][lead] = m["values"]
    if lat is None or lon is None:
        raise GFSError(f"no GFS files for cycle {cycle_tag(cycle)} in {root}")
    base = np.datetime64(cycle.replace(tzinfo=None), "s")
    ends = base + np.array(lds, dtype="timedelta64[h]").astype("timedelta64[s]")
    shape = (len(lds), lat.size, lon.size)
    out: dict[str, np.ndarray] = {}
    notes: dict[str, int] = {}
    for name, recs in acc.items():
        # de-accumulate over all leads with a record, from the first lead of the cycle window
        have = sorted(recs)
        arr = np.full(shape, np.nan)
        if have:
            starts = np.array([base + np.timedelta64(recs[ld][0], "h") for ld in have])
            wends = np.array([base + np.timedelta64(ld, "h") for ld in have])
            res = deaccumulate(
                starts,
                wends,
                np.stack([recs[ld][1] for ld in have]),
                negative_tolerance=max(recs[ld][2] for ld in have) + RAD_MARGIN_J[name] + 1e-9,
            )
            hard = (res.flag != 0) & (res.flag != int(AccumulationFlag.ROUNDED))
            if np.any(hard & ((res.flag & int(AccumulationFlag.MISSING)) == 0)):
                raise GFSError(f"{name}: negative or overlapping increments in cycle")
            notes[f"{name}_rounded_to_zero"] = int(
                (res.flag == int(AccumulationFlag.ROUNDED)).sum()
            )
            hours = (res.interval_end - res.interval_start).astype("timedelta64[h]").astype(int)
            for k, ld in enumerate(have):
                if ld in lds and hours[k] == 1:  # only 1-h intervals are usable
                    arr[lds.index(ld)] = res.depth[k]
        out[name] = arr
    for name, irecs in inst.items():
        a = np.full(shape, np.nan)
        for i, ld in enumerate(lds):
            if ld in irecs and ld - 1 in irecs:
                a[i] = 0.5 * (irecs[ld] + irecs[ld - 1])
        out[name] = a
    notes["missing_lead_files"] = sum(1 for ld in need if not lead_file(root, cycle, ld).exists())
    order = np.argsort(lat)[::-1]  # descending latitude, as ERA5
    lon_e = np.where(lon >= 180.0, lon - 360.0, lon)
    return GriddedHours(
        interval_end=ends,
        lat=lat[order],
        lon=lon_e,
        tp_mm=out["tp"][:, order],  # kg m-2 == mm
        ssrd_j=out["ssrd"][:, order],
        strd_j=out["strd"][:, order],
        t2m_k=out["t2m"][:, order],
        d2m_k=out["d2m"][:, order],
        u10=out["u10"][:, order],
        v10=out["v10"][:, order],
        sp_pa=out["sp"][:, order],
        source=f"gfs:{cycle_tag(cycle)}",
        notes=notes,
    )


def latest_cycles(now: datetime, back_hours: int = 48, delay_hours: float = 3.5) -> list[datetime]:
    """Candidate cycles newest first: 00/06/12/18 UTC not later than now - delay."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware UTC")
    t = (
        (now - timedelta(hours=delay_hours))
        .astimezone(UTC)
        .replace(minute=0, second=0, microsecond=0)
    )
    t = t.replace(hour=t.hour - t.hour % 6)
    out = []
    while (now - t) <= timedelta(hours=back_hours):
        out.append(t)
        t -= timedelta(hours=6)
    return out


def write_cycle_report(root: Path, rep: FetchReport) -> None:
    p = root / cycle_tag(rep.cycle) / "fetch_report.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(
        json.dumps(
            {
                "cycle": cycle_tag(rep.cycle),
                "fetched": rep.fetched,
                "existing": rep.existing,
                "missing": rep.missing,
                "errors": {str(k): v for k, v in rep.errors.items()},
            },
            indent=1,
        ),
        "utf-8",
    )


def as_naive_utc(t: datetime) -> np.datetime64:
    return np.datetime64(t.astimezone(UTC).replace(tzinfo=None), "s")
