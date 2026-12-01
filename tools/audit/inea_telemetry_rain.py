"""Extract hourly rainfall from INEA 15-min telemetric workbooks (D016).

Usage (inside the project env):
    python tools/audit/inea_telemetry_rain.py INEA_ROOT OUT_DIR YEAR [YEAR ...]

INEA_ROOT  data/raw/inea (workbooks in "Telemétricas/", one sheet per year)
OUT_DIR    one CSV per station: hour_end_utc, rain_mm, rain_raw_mm, records; summary.json

Reading rules
 * header row = the row whose first cell starts with "Data e Hora"; times are GMT
   (column title; INEA guide: UTC from 2015);
 * rain = "Correção chuva (mm)" (INEA's corrected value), with the raw "Chuva (mm)"
   kept alongside; non-numeric or negative values are treated as missing;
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
from collections import Counter
from pathlib import Path
from typing import Any

import openpyxl


def num(v: Any) -> float | None:
    if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
        return float(v)
    return None


def read_sheet(ws: Any) -> tuple[dict[dt.datetime, tuple[float | None, float | None]], dict]:
    rows = ws.iter_rows(values_only=True)
    hdr: tuple[Any, ...] | None = None
    for r in rows:
        if r and isinstance(r[0], str) and r[0].startswith("Data e Hora"):
            hdr = r
            break
    if hdr is None:
        return {}, {"error": "no header"}
    names = [str(h).strip() if h is not None else "" for h in hdr]
    if "GMT" not in names[0] and "UTC" not in names[0]:
        return {}, {"error": f"time column not GMT/UTC: {names[0]}"}

    def col(prefix: str) -> int | None:
        return next((i for i, n in enumerate(names) if n.startswith(prefix)), None)

    c_raw, c_cor = col("Chuva"), col("Correção chuva")
    c_org, c_com = col("Origem Chuva"), col("Comentários Chuva")
    if c_raw is None:
        return {}, {"error": "no rain column"}
    rec: dict[dt.datetime, tuple[float | None, float | None]] = {}
    origin: Counter[str] = Counter()
    comments: Counter[str] = Counter()
    dup = 0
    for r in rows:
        t = r[0] if r else None
        if not isinstance(t, dt.datetime):
            continue
        if t in rec:
            dup += 1
            continue
        raw = num(r[c_raw]) if len(r) > c_raw else None
        cor = num(r[c_cor]) if c_cor is not None and len(r) > c_cor else raw
        rec[t] = (cor, raw)
        if c_org is not None and len(r) > c_org and r[c_org]:
            origin[str(r[c_org]).strip()] += 1
        if c_com is not None and len(r) > c_com and r[c_com]:
            comments[str(r[c_com]).strip()[:80]] += 1
    info = {
        "records": len(rec),
        "duplicates": dup,
        "corrected_column": c_cor is not None,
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
