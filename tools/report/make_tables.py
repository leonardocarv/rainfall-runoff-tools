"""LaTeX tables for docs/report/report.tex, generated from the pilot summaries.

Usage (inside the project env):
    python tools/report/make_tables.py OUT_DIR
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
CFG = ROOT / "configs" / "guanabara"

NAMES = {
    "canal_cunha": "Canal do Cunha",
    "rio_iraja": "Irajá",
    "rio_sao_joao_meriti": "São João de Meriti",
    "rio_sarapui": "Sarapuí",
    "rio_iguacu": "Iguaçu",
    "rio_estrela": "Estrela",
    "rio_surui": "Suruí",
    "rio_iriri": "Iriri",
    "rio_rocandor": "Roncador",
    "canal_de_mage": "Canal de Magé",
    "rio_guapi_macacu": "Guapi-Macacu",
    "rio_guarai": "Guaraí",
    "rio_caceribu": "Caceribu",
    "rio_guaxindiba": "Guaxindiba",
}


def tex(s: str) -> str:
    return s.replace("_", r"\_")


def summary(run: str) -> dict:
    return json.loads((PROC / run / "pilot_summary.json").read_text("utf-8"))


def area(run: str) -> dict[str, float]:
    return {o["outlet_id"]: float(o["catchment_km2"]) for o in summary(run)["outlets"]}


def f1(v: float) -> str:
    return f"{v:,.1f}".replace(",", r"\,")


def gauge_tables(out: Path) -> None:
    """Macros for the gauge comparison and the ANA drainage-area table (D014)."""
    import os

    mac: dict[str, str] = {}
    st = ROOT / "runs" / "ana_stations" / "stations_v3_b10.json"
    if st.exists():
        rows_all = json.loads(st.read_text("utf-8"))
        sel = [r for r in rows_all if r["ana_area_km2"] and r["ana_area_km2"] >= 20]
        sel.sort(key=lambda r: -r["ana_area_km2"])
        lines = []
        ratios = []
        for r in sel:
            ratio = r["d8_area_km2"] / r["ana_area_km2"]
            ratios.append(ratio)
            name = r["name"].strip().title().replace("&", r"\&")
            for w in ("Da", "De", "Do", "Das", "Dos"):
                name = name.replace(f" {w} ", f" {w.lower()} ")
            lines.append(
                f"{r['code']} & {name} & {f1(r['ana_area_km2'])} & {f1(r['d8_area_km2'])} & "
                f"{ratio:.2f} \\\\"
            )
        (out / "tab_gauge_areas.tex").write_text("\n".join(lines) + "\n", "utf-8")
        ra = np.array(ratios)
        mac["gaStations"] = str(len(rows_all))
        mac["gaN"] = str(ra.size)
        mac["gaFive"] = str(int((np.abs(ra - 1) <= 0.05).sum()))
        mac["gaThirty"] = str(int(((np.abs(ra - 1) > 0.05) & (np.abs(ra - 1) <= 0.30)).sum()))
        mac["gaMiss"] = str(int((ra < 0.1).sum()))
        mac["gaOther"] = str(
            int(ra.size) - sum(int(mac[k]) for k in ("gaFive", "gaThirty", "gaMiss"))
        )
    run = ROOT / "runs" / os.environ.get("RRT_GAUGE_RUN", "gauge_59240000_2018")
    if (run / "summary.json").exists():
        g = json.loads((run / "summary.json").read_text("utf-8"))
        mm, me = g["metrics_members"], g["metrics_ensemble_median"]
        mac.update(
            gDays=str(g["days_compared"]),
            gArea=f1(g["delineated_area_km2"]),
            gAnaArea=f1(g["gauge"]["ana_area_km2"]),
            gAreaPct=f"{100 * (g['area_ratio_model_to_ana'] - 1):+.1f}".replace("-", "−"),
            gObsMean=f"{g['obs_mean_m3s']:.1f}",
            gObsMax=f"{g['obs_max_m3s']:.0f}",
            gSimMean=f"{g['sim_mean_m3s_members']['p50']:.1f}",
            gSimMeanLo=f"{g['sim_mean_m3s_members']['p10']:.1f}",
            gSimMeanHi=f"{g['sim_mean_m3s_members']['p90']:.1f}",
            gP=f"{g['P_mm_compared_days']:,.0f}".replace(",", r"\,"),
            gCover=f"{100 * g['band_10_90_coverage']:.0f}",
            gNegEt=str(g["et0_negative_hours_set_to_zero"]),
        )
        lc = {int(k): v for k, v in g["lag_correlation_median"].items()}
        best = max(lc, key=lambda k: lc[k])
        rd = g["runoff_depth_mm"]
        p_mm = g["P_mm_compared_days"]
        mac.update(
            gRzero=f"{lc[0]:.2f}",
            gLagBest=str(best),
            gRbest=f"{lc[best]:.2f}",
            gQobsMm=f"{rd['obs']:.0f}",
            gQsimMm=f"{rd['sim_median']:,.0f}".replace(",", r"\,"),
            gCobs=f"{rd['obs'] / p_mm:.2f}",
            gCsim=f"{rd['sim_median'] / p_mm:.2f}",
        )
        rows = []
        for key, label in (
            ("NSE", "NSE"),
            ("NSE_log", "NSE (log Q)"),
            ("KGE", "KGE"),
            ("bias_pct", r"Bias (\%)"),
        ):
            m = mm[key]
            fmt = "{:+.0f}" if key == "bias_pct" else "{:.2f}"
            vals = [m["min"], m["p10"], m["p50"], m["p90"], m["max"], me[key]]
            cells = " & ".join(fmt.format(v).replace("-", "−") for v in vals)
            rows.append(label + " & " + cells + r" \\")
        (out / "tab_gauge_metrics.tex").write_text("\n".join(rows) + "\n", "utf-8")
    # X4 sensitivity at the gauge (default trial range vs Kirpich-based range)
    x4rows = []
    for name, label in (
        (os.environ.get("RRT_GAUGE_RUN", "gauge_59240000_2018"), "trial (daily-step studies)"),
        (os.environ.get("RRT_GAUGE_RUN_TC", "gauge_59240000_2018_x4tc"), r"0.5–2 $\times t_c$"),
    ):
        f = ROOT / "runs" / name / "summary.json"
        if not f.exists():
            continue
        g = json.loads(f.read_text("utf-8"))
        me = g["metrics_ensemble_median"]
        lc = {int(k): v for k, v in g["lag_correlation_median"].items()}
        best = max(lc, key=lambda k: lc[k])
        lo4, hi4 = g["x4_bounds_hours"]
        cells = [
            label,
            f"{lo4:.1f}–{hi4:.1f}",
            f"{me['NSE']:.2f}",
            f"{me['KGE']:.2f}",
            f"{me['bias_pct']:+.0f}",
            f"{lc[0]:.2f}",
            f"{best:+d} d ({lc[best]:.2f})",
        ]
        cells[2:] = [c.replace("-", "−") for c in cells[2:]]
        x4rows.append(" & ".join(cells) + r" \\")
        mac["gTc"] = f"{g['kirpich_tc_hours']:.1f}"
        mac["gLpKm"] = f"{g['longest_flow_path']['length_m'] / 1000:.0f}"
        mac["gDropM"] = f"{g['longest_flow_path']['drop_m']:,.0f}".replace(",", r"\,")
        mac["gEtZero"] = f"{g['et0_mm']:,.0f}".replace(",", r"\,")
        mac["gAE"] = f"{g['ae_mm_median']:,.0f}".replace(",", r"\,")
    if x4rows:
        (out / "tab_gauge_x4.tex").write_text("\n".join(x4rows) + "\n", "utf-8")
    # ERA5 vs rain gauges
    rc = ROOT / "runs" / os.environ.get("RRT_RAIN_RUN", "rain_check_59240000_2018") / "summary.json"
    if rc.exists():
        r = json.loads(rc.read_text("utf-8"))
        gs, es = r["catchment_gauges_thiessen"], r["catchment_era5"]

        def th(v: float) -> str:
            return f"{v:,.0f}".replace(",", r"\,")

        mac.update(
            rcN=str(len(r["per_gauge"])),
            rcDays=str(r["days_compared"]),
            rcGauge=th(gs["total_mm"]),
            rcEra=th(es["total_mm"]),
            rcRatio=f"{r['ratio_era5_to_gauges']:.2f}",
            rcR=f"{r['r_daily_catchment']:.2f}",
            rcRalt=f"{r['convention_tested']['starting']['r']:.2f}",
            rcWetG=str(gs["wet_days_ge1mm"]),
            rcWetE=str(es["wet_days_ge1mm"]),
            rcPg=f"{gs['p95_wet_mm']:.0f}",
            rcPe=f"{es['p95_wet_mm']:.0f}",
            rcMin=th(min(v["gauge"]["total_mm"] for v in r["per_gauge"].values())),
            rcMax=th(max(v["gauge"]["total_mm"] for v in r["per_gauge"].values())),
        )
    # split-sample calibration (D004)
    cf = ROOT / "runs" / os.environ.get("RRT_CALIB_RUN", "calib_59240000") / "summary.json"
    if cf.exists():
        cb = json.loads(cf.read_text("utf-8"))
        lines = []
        for tag, label in (("calibration", "Calibration"), ("validation", "Validation")):
            m = cb[tag]
            days = cb["periods"]["cal_days" if tag == "calibration" else "val_days"]
            span = cb["periods"]["calibration" if tag == "calibration" else "validation"]
            vals = [
                f"{m['NSE']:.2f}",
                f"{m['NSE_log']:.2f}",
                f"{m['KGE']:.2f}",
                f"{m['bias_pct']:+.0f}",
                f"{m['r']:.2f}",
                f"{100 * m['band_10_90_coverage']:.0f}",
            ]
            vals = [v.replace("-", "−") for v in vals]
            lines.append(
                f"{label} & {span[0][:4]}–{span[1][:4]} & {days} & " + " & ".join(vals) + r" \\"
            )
        (out / "tab_calib.tex").write_text("\n".join(lines) + "\n", "utf-8")
        bp, br = cb["best_params"], cb["behavioural_ranges"]
        mac.update(
            cbXone=f"{bp['X1_mm']:.0f}",
            cbXtwo=f"{bp['X2_mm_per_h']:.3f}".replace("-", "−"),
            cbXthree=f"{bp['X3_mm']:.0f}",
            cbXfour=f"{bp['X4_h']:.1f}",
            cbXoneR=f"{br['X1_mm'][0]:.0f}–{br['X1_mm'][1]:.0f}",
            cbXtwoR=f"{br['X2_mm_per_h'][0]:.3f} to {br['X2_mm_per_h'][1]:.3f}".replace("-", "−"),
            cbXthreeR=f"{br['X3_mm'][0]:.0f}–{br['X3_mm'][1]:.0f}",
            cbXfourR=f"{br['X4_h'][0]:.1f}–{br['X4_h'][1]:.1f}",
            cbExch=f"{cb['best_exchange_mm_per_year']:.0f}".replace("-", "−"),
            cbEvals=str(cb["optimiser"]["evaluations"]),
            cbBehav=str(cb["behavioural_sets"]),
            cbValKGE=f"{cb['validation']['KGE']:.2f}",
            cbCalKGE=f"{cb['calibration']['KGE']:.2f}",
            cbValNSE=f"{cb['validation']['NSE']:.2f}".replace("-", "−"),
            cbValBias=f"{cb['validation']['bias_pct']:+.0f}".replace("-", "−"),
            cbRadZero=str(cb.get("accumulated_negatives_rounded_to_zero", {}).get("ssrd", 0)),
        )
    (out / "gauge_macros.tex").write_text(
        "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()), "utf-8"
    )


def discharge_tables(out: Path, inv: list[dict[str, str]]) -> None:
    import os

    run = ROOT / "runs" / os.environ.get("RRT_DISCHARGE_RUN", "discharge_pilot_v1")
    if not (run / "summary.json").exists():
        print("no discharge run; skipping discharge tables")
        return
    s = json.loads((run / "summary.json").read_text("utf-8"))
    rows = []
    for i, r in enumerate(inv, start=1):
        k = r["outlet_id"]
        o = s["outlets"][k]
        q = o["Q_mean_m3s"]
        rows.append(
            f"{i} & {NAMES[k]} & {f1(o['area_km2'])} & {o['P_mm']:.0f} & {o['ET0_mm']:.0f} & "
            f"{o['AE_mm_p50']:.0f} & {o['runoff_ratio_p50']:.2f} & {q['p10']:.1f} & "
            f"\\textbf{{{q['p50']:.1f}}} & {q['p90']:.1f} & "
            f"{float(r['delft3d_constant_q_m3s']):.1f} \\\\"
        )
    tot = s["bay_total_mean_m3s"]
    dsum = sum(float(r["delft3d_constant_q_m3s"]) for r in inv)
    rows.append(r"\midrule")
    rows.append(
        f"& Sum of the 14 outlets & & & & & & {tot['p10']:.0f} & \\textbf{{{tot['p50']:.0f}}} & "
        f"{tot['p90']:.0f} & {dsum:.1f} \\\\"
    )
    (out / "tab_discharge.tex").write_text("\n".join(rows) + "\n", "utf-8")
    per = s["period"]
    ratios = [s["outlets"][k]["runoff_ratio_p50"] for k in s["outlets"]]
    mac = {
        "dqStart": per["start_interval_end"][:10],
        "dqWarmEnd": per["warmup_end"][:10],
        "dqEnd": per["end_interval_end"][:10],
        "dqDays": f"{per['analysis_hours'] / 24:.0f}",
        "dqMembers": str(s["params"]["members"]),
        "dqTotP": f"{tot['p50']:.0f}",
        "dqTotLo": f"{tot['p10']:.0f}",
        "dqTotHi": f"{tot['p90']:.0f}",
        "dqDelft": f"{dsum:.1f}",
        "dqRrMin": f"{min(ratios):.2f}",
        "dqRrMax": f"{max(ratios):.2f}",
        "dqMassBal": f"{s['mass_balance_abs_max_mm']:.1e}",
        "dqNegEt": str(s["et0_negative_hours_set_to_zero"]),
        "dqNegEtMm": f"{s['et0_negative_total_mm']:.1f}",
        "dqTinyP": str(s["precip_tiny_negatives_set_to_zero"]),
    }
    x4b = {k: v.get("x4_bounds_hours") for k, v in s["outlets"].items()}
    if all(v is not None for v in x4b.values()):
        kmin = min(x4b, key=lambda k: x4b[k][0])
        kmax = max(x4b, key=lambda k: x4b[k][1])
        mac["dqXfourMin"] = f"{x4b[kmin][0]:.1f}–{x4b[kmin][1]:.1f}\\,h ({NAMES[kmin]})"
        mac["dqXfourMax"] = f"{x4b[kmax][0]:.1f}–{x4b[kmax][1]:.1f}\\,h ({NAMES[kmax]})"
    short = per["analysis_hours"] < 24 * 60
    t_start = np.datetime64(per["start_interval_end"][:13])
    warm_h = int((np.datetime64(per["warmup_end"]) - t_start).astype("timedelta64[h]").astype(int))
    warm_days = round(warm_h / 24)
    mac["dqRunNote"] = (
        r"\textbf{Preliminary run.} When this version was compiled, only "
        + per["start_interval_end"][:7]
        + " of the requested ERA5 period was available. The warm-up is only "
        + f"{warm_days} days, so the stores are not spun up, and the numbers below will "
        + "change with the full period."
        if short
        else ""
    )
    ev = out.parent / "figures" / "hourly_event.json"
    if ev.exists():
        e = json.loads(ev.read_text("utf-8"))
        mac["dqEvStart"] = e["start"][:10]
        mac["dqEvEnd"] = e["end"][:10]
        mac["dqEvPeak"] = e["peak_interval_end_utc"][:13].replace("T", " ") + ":00 UTC"
    (out / "dq_macros.tex").write_text(
        "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()), "utf-8"
    )


def _m(v: float, fmt: str) -> str:
    return format(v, fmt).replace("-", "−")


def extension_tables(out: Path) -> None:
    """Tables and macros for the bias test, INEA checks, water-balance audit, impervious."""
    runs = ROOT / "runs"
    mac: dict[str, str] = {}

    # rainfall correction test and calibration without 2016 (D003, D004)
    rows = []
    for run, label in (
        ("calib_59240000", "ERA5 as delivered"),
        ("calib_59240000_monthly", "ERA5, monthly factors"),
        ("calib_59240000_qm", "ERA5, seasonal quantile mapping"),
        ("calib_59240000_gauges", "gauge rainfall, ERA5 hourly pattern"),
        ("calib_59240000_no2016", "ERA5, calibration 2014–2015 (2016 excluded)"),
    ):
        f = runs / run / "summary.json"
        if not f.exists():
            continue
        s = json.loads(f.read_text("utf-8"))
        c, v, bp = s["calibration"], s["validation"], s["best_params"]
        rows.append(
            f"{label} & {_m(c['KGE'], '.2f')} & {_m(v['KGE'], '.2f')} & {_m(v['NSE'], '.2f')} & "
            f"{_m(v['bias_pct'], '+.0f')} & {bp['X1_mm']:.0f} & {_m(bp['X2_mm_per_h'], '.2f')} "
            r"\\"
        )
    (out / "tab_bias.tex").write_text("\n".join(rows) + "\n", "utf-8")

    # INEA 2023: uncalibrated and transferred parameters (D004)
    rows = []
    for tag, label in (
        ("", "uncalibrated ensemble"),
        ("_from_59240000", "transferred, calibration 2014–2016"),
        ("_from_59240000_no2016", "transferred, calibration 2014–2015"),
    ):
        cells = []
        for g in ("cedae", "japuiba"):
            f = runs / f"inea_{g}_2023{tag}" / "summary.json"
            if not f.exists():
                cells += ["", "", ""]
                continue
            s = json.loads(f.read_text("utf-8"))
            m = s["metrics_ensemble_median"]
            cells += [_m(m["KGE"], ".2f"), _m(m["NSE"], ".2f"), _m(m["bias_pct"], "+.0f")]
        rows.append(f"{label} & " + " & ".join(cells) + r" \\")
    (out / "tab_inea2023.tex").write_text("\n".join(rows) + "\n", "utf-8")
    for g, key in (("cedae", "Ced"), ("japuiba", "Jap")):
        f = runs / f"inea_{g}_2023" / "summary.json"
        if f.exists():
            s = json.loads(f.read_text("utf-8"))
            mac[f"in{key}Area"] = f"{s['delineated_area_km2']:.0f}"
            mac[f"in{key}Ref"] = f"{s['gauge']['ana_area_km2']:.0f}"
            mac[f"in{key}Days"] = str(s["days_compared"])
            mac[f"in{key}Qobs"] = f"{s['runoff_depth_mm']['obs']:.0f}"
            mac[f"in{key}Qsim"] = f"{s['runoff_depth_mm']['sim_median']:.0f}"
            mac[f"in{key}P"] = f"{s['P_mm_compared_days']:.0f}"
            mac[f"in{key}ETo"] = f"{s['et0_mm']:.0f}"

    # ERA5 vs INEA rain, 2023 (D003)
    f = runs / "inea_rain_2023" / "summary.json"
    if f.exists():
        s = json.loads(f.read_text("utf-8"))
        rows = []
        for key, label in (
            ("inea_cedae_2023", "Barragem da CEDAE"),
            ("inea_japuiba_2023", "Japuíba"),
        ):
            v = s["per_catchment"][key]
            g, e = v["gauge"], v["era5"]
            rows.append(
                f"{label} & {v['area_km2']:.0f} & {v['gauges_per_day_median']:.0f} & {v['days']} & "
                f"{g['total_mm']:.0f} & {e['total_mm']:.0f} & {v['ratio_era5_to_gauge']:.2f} & "
                f"{v['r_daily']:.2f} & {g['wet_days_ge1mm']}/{e['wet_days_ge1mm']} & "
                f"{g['max_mm']:.0f}/{e['max_mm']:.0f}" + r" \\"
            )
        (out / "tab_rain2023.tex").write_text("\n".join(rows) + "\n", "utf-8")
        ratios = [v["ratio_era5_to_gauge"] for v in s["per_gauge"].values() if v["days"] >= 300]
        mac["rtMin"] = f"{min(ratios):.2f}"
        mac["rtMax"] = f"{max(ratios):.2f}"
        mac["rtN"] = str(len(ratios))

    # annual water-balance audit (D016)
    f = runs / "water_balance_audit" / "water_balance.csv"
    if f.exists():
        with open(f, encoding="utf-8") as fh:
            wb = [r for r in csv.DictReader(fh) if r["Q_mm"] and r["P_era5_mm"]]
        rows = []
        for r in wb:
            flag = r"$^{a}$" if r["snapped_by_ref_area"] == "True" else ""
            ar = r["area_ratio"]
            if ar and not 0.8 <= float(ar) <= 1.25:
                flag += r"$^{b}$"
            g = r["resid_over_ET0_gauge"]
            pg = f"{float(r['P_gauge_mm']):.0f}" if r["P_gauge_mm"] else "--"
            rows.append(
                f"{tex(r['series'])}{flag} & {r['year']} & {float(r['area_km2']):.0f} & "
                f"{float(r['Q_mm']):.0f} & {float(r['P_era5_mm']):.0f} & {pg} & "
                f"{float(r['ET0_mm']):.0f} & {_m(float(r['resid_over_ET0_era5']), '.2f')} & "
                + (_m(float(g), ".2f") if g else "--")
                + r" \\"
            )
        (out / "tab_wb_audit.tex").write_text("\n".join(rows) + "\n", "utf-8")
        mac["wbN"] = str(len(wb))

    # impervious fraction and its effect on the pilot (D015)
    fi = runs / "impervious_v1" / "summary.json"
    f1 = runs / "discharge_pilot_v1" / "summary.json"
    f2 = runs / "discharge_pilot_v2_imp" / "summary.json"
    if fi.exists() and f1.exists() and f2.exists():
        im = json.loads(fi.read_text("utf-8"))
        s1, s2 = json.loads(f1.read_text("utf-8")), json.loads(f2.read_text("utf-8"))
        rows = []
        for i, k in enumerate(s1["outlets"], start=1):
            r = im["per_label"][str(i)]
            q1 = s1["outlets"][k]["Q_mean_m3s"]["p50"]
            q2 = s2["outlets"][k]["Q_mean_m3s"]["p50"]
            rows.append(
                f"{NAMES[k]} & {r['area_km2']:.0f} & {r['ghsl_built_fraction']:.3f} & "
                f"{r['worldcover_built_fraction']:.3f} & {q1:.2f} & {q2:.2f} & "
                f"{s2['outlets'][k]['runoff_ratio_p50']:.2f}" + r" \\"
            )
        (out / "tab_impervious.tex").write_text("\n".join(rows) + "\n", "utf-8")
        a = im["all_catchments"]
        b1, b2 = s1["bay_total_mean_m3s"], s2["bay_total_mean_m3s"]
        mac.update(
            imGhsl=f"{a['ghsl_built_fraction']:.3f}",
            imWc=f"{a['worldcover_built_fraction']:.3f}",
            imArea=f"{a['area_km2']:,.0f}".replace(",", r"\,"),
            imTotOne=f"{b1['p50']:.0f}",
            imTotTwo=f"{b2['p50']:.0f}",
            imTotTwoLo=f"{b2['p10']:.0f}",
            imTotTwoHi=f"{b2['p90']:.0f}",
            imMb=f"{s2['mass_balance_abs_max_mm']:.0e}",
        )
    # ERA5 2019-2022 and calibration with INEA gauge rain (D003 addendum 2026-12-02)
    rows = []
    for split, cal_lab in (("", "2021–22 $\\to$ 2023"), ("_rev", "2023 $\\to$ 2021–22")):
        for mode, rain_lab in (("era5", "ERA5"), ("inea", "INEA gauges")):
            cells = []
            for g in ("cedae", "japuiba"):
                f = runs / f"calib_{g}_{mode}{split}" / "summary.json"
                if not f.exists():
                    cells += ["", "", "", ""]
                    continue
                q = json.loads(f.read_text("utf-8"))
                c, v = q["calibration"], q["validation"]
                cells += [
                    _m(c["KGE"], ".2f"),
                    _m(v["KGE"], ".2f"),
                    _m(v["bias_pct"], "+.0f"),
                    _m(v["r"], ".2f"),
                ]
            rows.append(f"{rain_lab} & {cal_lab} & " + " & ".join(cells) + r" \\")
    (out / "tab_calib_inea.tex").write_text("\n".join(rows) + "\n", "utf-8")
    for g, key in (("cedae", "Ced"), ("japuiba", "Jap")):
        f = runs / f"calib_{g}_inea" / "summary.json"
        if f.exists():
            q = json.loads(f.read_text("utf-8"))
            r_ = q["rain"]["calibration"]
            yrs = r_["hours"] / 8760.0
            mac[f"ci{key}Pg"] = f"{r_['P_mm_gauge_series'] / yrs:,.0f}".replace(",", r"\,")
            mac[f"ci{key}Pe"] = f"{r_['P_mm_era5'] / yrs:,.0f}".replace(",", r"\,")
            area = q["area_km2"]
            mac[f"ci{key}Q"] = (
                f"{q['obs_mean_m3s']['cal'] * 3.15576e7 / (area * 1e3):,.0f}".replace(",", r"\,")
            )

    # Parque Ribeira catchment rain: ERA5 vs ANA gauges by year
    rows = []
    for yr in range(2013, 2023):
        name, note = f"rain_check_59240000_{yr}", ""
        if yr in (2020, 2021):
            name, note = f"rain_check_59240000_{yr}_no2242016", "$^{*}$"
        f = runs / name / "summary.json"
        if not f.exists():
            continue
        q = json.loads(f.read_text("utf-8"))
        rows.append(
            f"{yr}{note} & {q['days_compared']} & "
            f"{q['catchment_gauges_thiessen']['total_mm']:.0f} & "
            f"{q['catchment_era5']['total_mm']:.0f} & {q['ratio_era5_to_gauges']:.2f} & "
            f"{q['r_daily_catchment']:.2f}" + r" \\"
        )
    (out / "tab_rain_pr.tex").write_text("\n".join(rows) + "\n", "utf-8")

    (out / "ext_macros.tex").write_text(
        "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in mac.items()), "utf-8"
    )


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with open(CFG / "outlets_delft3d.csv", newline="", encoding="utf-8") as fh:
        inv = list(csv.DictReader(fh))
    with open(CFG / "outlet_rivers_bc25.csv", newline="", encoding="utf-8") as fh:
        riv = {r["outlet_id"]: r for r in csv.DictReader(fh)}

    # outlet inventory
    rows = []
    for i, r in enumerate(inv, start=1):
        rows.append(
            f"{i} & {NAMES[r['outlet_id']]} & \\texttt{{{tex(r['delft3d_boundary'])}}} & "
            f"{float(r['lon']):.5f} & {float(r['lat']):.5f} & "
            f"({r['delft3d_m']}, {r['delft3d_n']}) & "
            f"\\texttt{{{tex(riv[r['outlet_id']]['mouth_group'])}}} \\\\"
        )
    (out / "tab_outlets.tex").write_text("\n".join(rows) + "\n", "utf-8")

    # areas by run
    v1, v2 = area("terrain_pilot_v1"), area("terrain_pilot_v2")
    b = {d: area(f"terrain_pilot_v3_b{d}") for d in (2, 5, 10)}
    s10 = {o["outlet_id"]: o for o in summary("terrain_pilot_v3_b10")["outlets"]}
    rows = []
    for i, r in enumerate(inv, start=1):
        k = r["outlet_id"]
        share = s10[k]["share"]
        split = {
            "single": "--",
            "main_stem_remainder": "main stem",
            "tributary_own_area": "tributary",
        }[s10[k]["split"]]
        rows.append(
            f"{i} & {NAMES[k]} & {f1(v1[k])} & {f1(v2[k])} & {f1(b[2][k])} & {f1(b[5][k])} & "
            f"\\textbf{{{f1(b[10][k])}}} & {split} & {share:.2f} \\\\"
        )
    tot = {
        "v1": sum(v1.values()),
        "v2": sum(v2.values()),
        **{f"b{d}": sum(b[d].values()) for d in b},
    }
    rows.append(r"\midrule")
    rows.append(
        f"& Assigned total & {f1(tot['v1'])} & {f1(tot['v2'])} & {f1(tot['b2'])} & "
        f"{f1(tot['b5'])} & \\textbf{{{f1(tot['b10'])}}} & & \\\\"
    )
    est = {
        "v1": summary("terrain_pilot_v1")["contributing_km2"]["estuary"],
        "v2": summary("terrain_pilot_v2")["contributing_km2"]["estuary"],
        **{f"b{d}": summary(f"terrain_pilot_v3_b{d}")["contributing_km2"]["estuary"] for d in b},
    }
    rows.append(
        f"& Draining to the estuary & {f1(est['v1'])} & {f1(est['v2'])} & {f1(est['b2'])} & "
        f"{f1(est['b5'])} & {f1(est['b10'])} & & \\\\"
    )
    (out / "tab_areas.tex").write_text("\n".join(rows) + "\n", "utf-8")

    # run-level checks
    rows = []
    for label, run in (
        ("v1", "terrain_pilot_v1"),
        ("v2", "terrain_pilot_v2"),
        ("v3, 2 m", "terrain_pilot_v3_b2"),
        ("v3, 5 m", "terrain_pilot_v3_b5"),
        ("v3, 10 m", "terrain_pilot_v3_b10"),
    ):
        s = summary(run)
        c = s["contributing_km2"]
        burn = s.get("burning", {})
        chk = s.get("checks", {})
        near = chk.get("burned_named_cells_near_stream")
        other = chk.get("other_named_cells_near_stream")
        rows.append(
            f"{label} & {len(burn.get('names', [])) or '--'} & "
            f"{burn.get('cells', '--') if burn else '--'} & {f1(c['estuary'])} & "
            f"{f1(c['grid_edge'])} & {f1(c['interior_pit'])} & "
            f"{f1(s['estuary_contributing_assigned_km2'])} & "
            f"{(f'{100 * near:.0f}' if near is not None else '--')} & "
            f"{(f'{100 * other:.0f}' if other is not None else '--')} \\\\"
        )
    (out / "tab_runs.tex").write_text("\n".join(rows) + "\n", "utf-8")
    discharge_tables(out, inv)
    gauge_tables(out)
    extension_tables(out)
    print("tables written to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
