"""Figures of the operational chain and river temperature for the report (D018-D024).

Usage (inside the project env, from the repository root):
    python tools/report/make_figures_ops.py OUT_DIR TSENS_DIR CYCLE_DIR CONFIG

OUT_DIR    docs/report/figures
TSENS_DIR  output of tools/ops/temperature_sensitivity.py (V0_D019_samples.csv, V3_A2B_short_*)
CYCLE_DIR  one published product folder, e.g. runs/ops/output/cycles/2026120400
CONFIG     case configuration (stored hindcast statistics for the diel figure)
"""

from __future__ import annotations

import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

SLOT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
INK, INK2, GRID = "#191919", "#666666", "#d9d9d9"
plt.rcParams.update(
    {
        "font.family": "Nimbus Sans",
        "font.size": 8,
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.5,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "legend.frameon": False,
        "pdf.fonttype": 42,
    }
)
KIND_COLOR = {
    "era5": "#cce3fd",
    "gfs_bridge": "#ffe0c2",
    "ifs_bridge": "#fff1b8",
    "ifs_forecast": "#d6f5ec",
    "gfs_forecast": "#e8e0fb",
}


def _samples(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rows = list(csv.DictReader(open(path)))
    obs = np.array([float(r["t_obs"]) for r in rows])
    mod = np.array([float(r["model_daily"]) for r in rows])
    mon = np.array([int(r["day"][5:7]) for r in rows])
    return obs, mod, mon


def fig_temperature_test(out: Path, tsens: Path) -> None:
    o, m0, mon = _samples(tsens / "V0_D019_samples.csv")
    _, m3, _ = _samples(tsens / "V3_A2B_short_samples.csv")
    fig, ax = plt.subplots(1, 2, figsize=(6.8, 2.8), gridspec_kw={"width_ratios": [1.5, 1]})
    seasons = [(12, 1, 2), (3, 4, 5), (6, 7, 8), (9, 10, 11)]
    names = ["DJF", "MAM", "JJA", "SON"]
    for vals, lab, col, mk in (
        (o, "INEA samples", INK, "o"),
        (m0, "V0 (D019)", SLOT[1], "s"),
        (m3, "V3 (D024, production)", SLOT[0], "^"),
    ):
        means = [vals[np.isin(mon, s)].mean() for s in seasons]
        ax[0].plot(names, means, marker=mk, color=col, label=lab, lw=1.4, ms=4)
    ax[0].set_ylabel("water temperature (°C)")
    ax[0].set_title("(a) Seasonal means at the sampling days, 2008–2010", loc="left", fontsize=8)
    ax[0].legend(fontsize=7)
    lim = (14, 32)
    ax[1].plot(lim, lim, color=INK2, lw=0.6)
    ax[1].scatter(o, m0, s=7, color=SLOT[1], alpha=0.6, label="V0", lw=0)
    ax[1].scatter(o, m3, s=7, color=SLOT[0], alpha=0.8, label="V3", lw=0)
    ax[1].set_xlim(lim)
    ax[1].set_ylim(lim)
    ax[1].set_xlabel("observed (°C)")
    ax[1].set_ylabel("model, outlet daily mean (°C)")
    ax[1].set_title("(b) 114 samples, 13 stations", loc="left", fontsize=8)
    ax[1].legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(out / "fig25_temperature_test.pdf")
    plt.close(fig)


def fig_product_cycle(out: Path, cycle: Path) -> None:
    rows = list(csv.DictReader(open(cycle / "discharge.csv")))
    by: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by[r["outlet_id"]].append(r)
    show = ["rio_guapi_macacu", "rio_iguacu", "canal_cunha"]
    fig, ax = plt.subplots(2, 1, figsize=(6.8, 4.0), sharex=True)
    t = np.array([np.datetime64(r["interval_end_utc"].rstrip("Z")) for r in by[show[0]]])
    kinds = [r["forcing_kind"] for r in by[show[0]]]
    start = 0
    for i in range(1, len(kinds) + 1):
        if i == len(kinds) or kinds[i] != kinds[start]:
            for a in ax:
                a.axvspan(
                    t[start] - np.timedelta64(1, "h"),
                    t[i - 1],
                    color=KIND_COLOR[kinds[start]],
                    lw=0,
                    zorder=0,
                )
            start = i
    for j, oid in enumerate(show):
        q = np.array([float(r["q_mean_m3s"]) for r in by[oid]])
        lo = np.array([float(r["q_p10_m3s"]) for r in by[oid]])
        hi = np.array([float(r["q_p90_m3s"]) for r in by[oid]])
        tm = np.array([float(r["t_mean_c"]) for r in by[oid]])
        ax[0].fill_between(t, lo, hi, color=SLOT[j], alpha=0.18, lw=0)
        ax[0].plot(t, q, color=SLOT[j], lw=1, label=oid)
        ax[1].plot(t, tm, color=SLOT[j], lw=1)
    ax[0].set_yscale("log")
    ax[0].set_ylabel(r"discharge (m$^3$ s$^{-1}$)")
    ax[1].set_ylabel("water temperature (°C)")
    ax[0].legend(fontsize=7, ncol=3, loc="upper left")
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in KIND_COLOR.values()]
    present = [k for k in KIND_COLOR if k in set(kinds)]
    ax[1].legend(
        [handles[list(KIND_COLOR).index(k)] for k in present],
        present,
        fontsize=7,
        ncol=len(present),
        loc="lower left",
    )
    ax[0].set_title(
        f"Product {cycle.name}: ensemble mean and p10–p90 (discharge)", loc="left", fontsize=8
    )
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(out / "fig26_product_cycle.pdf")
    plt.close(fig)


def fig_diel(out: Path, config: str) -> None:
    from rainfall_runoff import operational as ops
    from rainfall_runoff.config import load_config

    case = ops.load_case(load_config(config))
    st = ops.load_hindcast(
        case, np.datetime64("2026-09-01T00", "s"), np.datetime64("2026-11-27T23", "s")
    )
    assert st is not None and st.t_mean is not None
    loc = st.interval_end - np.timedelta64(30, "m") - np.timedelta64(3, "h")
    hour = (loc - loc.astype("datetime64[D]")).astype("timedelta64[m]").astype(int) // 60
    show = ["rio_guarai", "canal_cunha", "rio_caceribu", "rio_iguacu", "rio_guapi_macacu"]
    fig, ax = plt.subplots(figsize=(4.6, 2.8))
    for j, oid in enumerate(show):
        k = case.outlet_ids.index(oid)
        x = st.t_mean[:, k]
        prof = np.array([x[hour == h].mean() for h in range(24)])
        ax.plot(range(24), prof - prof.mean(), color=SLOT[j], lw=1.3, label=oid)
    ax.set_xlabel("local time (h, UTC−3)")
    ax.set_ylabel("anomaly from daily mean (°C)")
    ax.set_xticks(range(0, 24, 3))
    ax.set_title("Mean diel cycle, ERA5 hindcast Sep–Nov 2026", loc="left", fontsize=8)
    ax.legend(fontsize=6.5)
    fig.tight_layout()
    fig.savefig(out / "fig27_diel_cycle.pdf")
    plt.close(fig)


def main(argv: list[str]) -> int:
    out, tsens, cycle, config = Path(argv[0]), Path(argv[1]), Path(argv[2]), argv[3]
    out.mkdir(parents=True, exist_ok=True)
    fig_temperature_test(out, tsens)
    fig_product_cycle(out, cycle)
    fig_diel(out, config)
    print("written fig25, fig26, fig27 in", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
