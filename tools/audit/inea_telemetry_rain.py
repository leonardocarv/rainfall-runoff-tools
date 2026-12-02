"""Extract hourly rainfall from INEA 15-min telemetric workbooks (D016).

Usage (inside the project env):
    python tools/audit/inea_telemetry_rain.py INEA_ROOT OUT_DIR YEAR [YEAR ...]

INEA_ROOT  data/raw/inea (workbooks in "Telemétricas/", one sheet per year)
OUT_DIR    one CSV per station: hour_end_utc, rain_mm, rain_raw_mm, records; summary.json

Reading rules
 * header row = the first row whose first cell starts with "data" (case and accents
   ignored). Three layouts exist: 2014-2015 "DATA, CHUVA, CHUVA COLETADA, NIVEL" (no time
   zone), 2016-2020 "DATA E HORA (UTC), CHUVA(mm), ..., CHUVA CORRIGIDA", 2021+ "Data e
   Hora (GMT|GTM), Chuva (mm), ..., Correção chuva (mm)";
 * time zone: UTC when the header says UTC/GMT/GTM ("GTM" is a typo in 2021-2022 sheets);
   with no zone, the INEA guide rule is applied: local time (taken as UTC-3, daylight saving
   ignored) up to 2014, UTC from 2015;
 * rain = the corrected column when it holds a value, otherwise the raw column ("CHUVA
   COLETADA" is not used); hours using any raw-only record are counted. Non-numeric or
   negative values are missing. A corrected value of 0 whose raw value is missing or invalid
   is a zero-filled gap (found in 2018-2020 and 2024 sheets) and is treated as missing;
 * a 15-min value stamped t is taken as the total over (t-15 min, t] (convention not stated
   by INEA; it only shifts rain within the hour) and summed into the hour ending at
   ceil(t to the hour);
 * an hour is written only with all 4 records present; otherwise rain_mm is empty (missing,
   never zero). Records are counted, duplicates of a timestamp keep the first.
 * origin and rain-comment columns are tallied in summary.json (e.g. "Bruto", clogged gauge).
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import openpyxl


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join(s.lower().split())


def num(v: Any) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        return float(v)
    return None


def read_sheet(ws: Any) -> tuple[dict[dt.datetime, tuple[float | None, float | None]], dict]:
    rows = ws.iter_rows(values_only=True)
    hdr: tuple[Any, ...] | None = None
    for r in rows:
        if r and isinstance(r[0], str) and norm(r[0]).startswith("data"):
            hdr = r
            break
    if hdr is None:
        return {}, {"error": "no header"}
    names = [norm(str(h)) if h is not None else "" for h in hdr]
    if any(z in names[0] for z in ("utc", "gmt", "gtm")):
        shift, tz = dt.timedelta(0), "UTC (header)"
    elif int(ws.title.strip()) <= 2014:
        shift, tz = dt.timedelta(hours=3), "local, taken as UTC-3 (guide rule, no zone in header)"
    else:
        shift, tz = dt.timedelta(0), "UTC (guide rule, no zone in header)"

    def col(*need: str, avoid: tuple[str, ...] = ()) -> int | None:
        return next(
            (
                i
                for i, n in enumerate(names)
                if all(w in n for w in need) and not any(w in n for w in avoid)
            ),
            None,
        )

    c_raw = col("chuva", avoid=("corr", "colet", "origem", "coment", "classif"))
    c_cor = col("chuva", "corr")
    c_org, c_com = col("origem", "chuva"), col("coment", "chuva")
    if c_raw is None:
        return {}, {"error": f"no rain column: {names}"}
    rec: dict[dt.datetime, tuple[float | None, float | None]] = {}
    origin: Counter[str] = Counter()
    comments: Counter[str] = Counter()
    dup = n_raw_only = n_zero_fill = 0
    for r in rows:
        t = r[0] if r else None
        if not isinstance(t, dt.datetime):
            continue
        t = t + shift
        if t in rec:
            dup += 1
            continue
        raw = num(r[c_raw]) if len(r) > c_raw else None
        cor = num(r[c_cor]) if c_cor is not None and len(r) > c_cor else None
        if cor == 0 and raw is None:  # zero-filled gap, not observed zero rain
            n_zero_fill += 1
            cor = None
        elif cor is None:
            n_raw_only += raw is not None
            cor = raw
        rec[t] = (cor, raw)
        if c_org is not None and len(r) > c_org and r[c_org]:
            origin[str(r[c_org]).strip()] += 1
        if c_com is not None and len(r) > c_com and r[c_com]:
            comments[str(r[c_com]).strip()[:80]] += 1
    info = {
        "records": len(rec),
        "duplicates": dup,
        "time_zone": tz,
        "corrected_column": c_cor is not None,
        "records_raw_only": n_raw_only,
        "corrected_zero_with_invalid_raw_set_missing": n_zero_fill,
        "origin": dict(origin),
        "rain_comments": dict(comments.most_common(10)),
    }
    return rec, info


def hourly(rec: dict[dt.datetime, tuple[float | None, float | None]]) -> dict:
    acc: dict[dt.datetime, list[tuple[float | None, float | None]]] = {}
    for t, v in rec.items():
        end = t.replace(minute=0, second=0, microsecond=0)
        if t != end:
            end += dt.timedelta(hours=1)
        acc.setdefault(end, []).append(v)
    out = {}
    for end, vals in sorted(acc.items()):
        ok = len(vals) == 4 and all(c is not None for c, _ in vals)
        okr = len(vals) == 4 and all(r is not None for _, r in vals)
        out[end] = (
            sum(c for c, _ in vals) if ok else None,  # type: ignore[misc]
            sum(r for _, r in vals) if okr else None,  # type: ignore[misc]
            len(vals),
        )
    return out


def main(argv: list[str]) -> int:
    root, out, years = Path(argv[0]), Path(argv[1]), set(argv[2:])
    out.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    for f in sorted((root / "Telemétricas").glob("*.xlsx")):
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        rec: dict[dt.datetime, tuple[float | None, float | None]] = {}
        info: dict[str, Any] = {}
        for ws in wb.worksheets:
            if ws.title.strip() not in years:
                continue
            r, i = read_sheet(ws)
            rec.update(r)
            info[ws.title.strip()] = i
        wb.close()
        h = hourly(rec)
        name = f.stem
        complete = sum(1 for v in h.values() if v[0] is not None)
        summary[name] = {"file": f.name, "sheets": info, "hours": len(h), "complete": complete}
        with open(out / f"{name}.csv", "w", encoding="utf-8") as fh:
            fh.write("hour_end_utc,rain_mm,rain_raw_mm,records\n")
            for t, (c, r_, n) in h.items():
                cs = "" if c is None else f"{c:.2f}"
                rs = "" if r_ is None else f"{r_:.2f}"
                fh.write(f"{t:%Y-%m-%dT%H:00},{cs},{rs},{n}\n")
        print(f"{name:28s} hours {len(h):6d} complete {complete:6d}")
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
