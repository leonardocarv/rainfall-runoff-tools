"""Extract INEA daily discharge ("Vazão calculada") from the rating-curve workbooks (D004).

Usage (inside the project env):
    python tools/audit/inea_daily_discharge.py INEA_ROOT OUT_DIR

INEA_ROOT  data/raw/inea (files from tools/audit/inea_drive_fetch.py)
OUT_DIR    one CSV per station (date, discharge_m3s, sheet) plus summary.json

The workbooks in "Curvas-Chave/Dados Consistidos" have no common layout. For each
sheet the reader looks in the first 15 rows for a header cell containing "vaz"
(discharge) and takes the nearest column to its left that holds dates in the rows
below as the date column. Only numeric discharge values are kept; text, blanks and
negative values are reported, never converted to zero. Duplicate dates across sheets
keep the first value and are counted. INEA labels this folder "Dados Consistidos";
the guide warns that other folders hold raw data. Dates are calendar days as given
by INEA (no time zone stated for the daily values).
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import openpyxl


def find_columns(rows: list[tuple[Any, ...]]) -> tuple[int, int, int] | None:
    """(header_row, date_col, q_col) or None."""
    for i, r in enumerate(rows[:15]):
        for j, v in enumerate(r):
            if isinstance(v, str) and "vaz" in v.lower() and "máx" not in v.lower():
                below = rows[i + 1 : i + 60]
                best, best_n = None, 0
                for k in range(j - 1, -1, -1):
                    n = sum(1 for b in below if len(b) > k and isinstance(b[k], dt.datetime))
                    if n > best_n:
                        best, best_n = k, n
                    if n >= 0.5 * max(len(below), 1):
                        break
                if best is not None and best_n > 0:
                    return i, best, j
    return None


def main(argv: list[str]) -> int:
    root, out = Path(argv[0]), Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {}
    for f in sorted((root / "Curvas-Chave" / "Dados Consistidos").glob("*/*.xls*")):
        station = f.parent.name
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        series: dict[str, tuple[float, str]] = {}
        info: dict[str, Any] = {"file": str(f.relative_to(root)), "sheets": {}}
        dup = nonnum = neg = 0
        for ws in wb.worksheets:
            rows = [tuple(r) for r in ws.iter_rows(values_only=True)]
            cols = find_columns(rows)
            if cols is None:
                info["sheets"][ws.title] = "no discharge column found"
                continue
            h, dc, qc = cols
            kept = 0
            for r in rows[h + 1 :]:
                if len(r) <= max(dc, qc) or not isinstance(r[dc], dt.datetime):
                    continue
                q = r[qc]
                if q is None or q == "":
                    continue
                if not isinstance(q, (int, float)):
                    nonnum += 1
                    continue
                if q < 0:
                    neg += 1
                    continue
                key = r[dc].date().isoformat()
                if key in series:
                    dup += 1
                    continue
                series[key] = (float(q), ws.title)
                kept += 1
            info["sheets"][ws.title] = {
                "header_row": h + 1,
                "date_col": dc + 1,
                "q_col": qc + 1,
                "q_header": str(rows[h][qc]).strip(),
                "days": kept,
            }
        keys = sorted(series)
        info.update(
            days=len(keys),
            first=keys[0] if keys else None,
            last=keys[-1] if keys else None,
            duplicates_skipped=dup,
            non_numeric_skipped=nonnum,
            negative_skipped=neg,
        )
        summary[station] = info
        if keys:
            with open(out / f"{station}.csv", "w", encoding="utf-8") as fh:
                fh.write("date,discharge_m3s,sheet\n")
                for k in keys:
                    fh.write(f"{k},{series[k][0]:.4f},{series[k][1]}\n")
        print(f"{station:24s} {len(keys):6d} days  {info['first']} .. {info['last']}")
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
