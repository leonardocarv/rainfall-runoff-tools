"""INEA telemetric rain reader (tools/audit/inea_telemetry_rain.py): layouts, time zones,
zero-filled gaps and the hourly rule (missing is never zero)."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import openpyxl
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "audit"))
from inea_telemetry_rain import hourly, read_sheet  # noqa: E402

T0 = dt.datetime(2020, 3, 1, 0, 15)


def sheet(
    title: str, header: list[str], rows: list[list[object]]
) -> openpyxl.worksheet.worksheet.Worksheet:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = title
    ws.append(["Estação X"])  # preamble row before the header
    ws.append(header)
    for r in rows:
        ws.append(r)
    return ws


def quarter(i: int) -> dt.datetime:
    return T0 + dt.timedelta(minutes=15 * i)


def test_2016_2020_layout_utc_and_corrected_column() -> None:
    ws = sheet(
        "2020",
        ["DATA E HORA (UTC)", "CHUVA(mm)", "ORIGEM CHUVA", "CHUVA CORRIGIDA"],
        [[quarter(i), 1.0, "Bruto", 0.5] for i in range(4)],
    )
    rec, info = read_sheet(ws)
    assert info["time_zone"].startswith("UTC (header)")
    assert info["corrected_column"]
    assert rec[quarter(0)] == (0.5, 1.0)
    assert info["origin"] == {"Bruto": 4}


def test_2021_layout_gtm_typo_is_utc() -> None:
    ws = sheet(
        "2021",
        ["Data e Hora (GTM)", "Chuva (mm)", "Correção chuva (mm)"],
        [[quarter(0), 2.0, None]],
    )
    rec, info = read_sheet(ws)
    assert info["time_zone"].startswith("UTC")
    assert rec[quarter(0)] == (2.0, 2.0)  # no corrected value: raw used and counted
    assert info["records_raw_only"] == 1


@pytest.mark.parametrize(("year", "shift_h"), [("2014", 3), ("2015", 0)])
def test_no_zone_header_follows_guide_rule(year: str, shift_h: int) -> None:
    ws = sheet(year, ["DATA", "CHUVA", "CHUVA COLETADA", "NIVEL"], [[quarter(0), 1.0, 9.0, 3.0]])
    rec, _ = read_sheet(ws)
    assert list(rec) == [quarter(0) + dt.timedelta(hours=shift_h)]
    assert rec[quarter(0) + dt.timedelta(hours=shift_h)] == (1.0, 1.0)  # COLETADA ignored


def test_zero_filled_corrected_value_with_missing_raw_is_missing() -> None:
    ws = sheet(
        "2019",
        ["DATA E HORA (UTC)", "CHUVA(mm)", "CHUVA CORRIGIDA"],
        [
            [quarter(0), None, 0],
            [quarter(1), -9.0, 0],
            [quarter(2), 0.0, 0],
            [quarter(3), "x", 1.2],
        ],
    )
    rec, info = read_sheet(ws)
    assert rec[quarter(0)] == (None, None)
    assert rec[quarter(1)] == (None, None)
    assert rec[quarter(2)] == (0.0, 0.0)  # observed zero stays zero
    assert rec[quarter(3)] == (1.2, None)  # a positive correction of a bad raw value is kept
    assert info["corrected_zero_with_invalid_raw_set_missing"] == 2


def test_hourly_needs_four_records_and_is_hour_ending() -> None:
    full = {quarter(i): (0.25, 0.25) for i in range(4)}  # 00:15 .. 01:00 -> hour ending 01:00
    out = hourly(full)
    assert out == {dt.datetime(2020, 3, 1, 1, 0): (1.0, 1.0, 4)}
    partial = {quarter(i): (0.25, 0.25) for i in range(3)}
    assert hourly(partial)[dt.datetime(2020, 3, 1, 1, 0)] == (None, None, 3)
    gap = dict(full)
    gap[quarter(2)] = (None, 0.25)
    assert hourly(gap)[dt.datetime(2020, 3, 1, 1, 0)][0] is None  # never summed as zero
