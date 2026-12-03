"""Plausibility diagnostics of the ERA5 hindcast water temperature (D019 step 3).

Usage (inside the project env, from the repository root):
    python tools/ops/temperature_diagnostics.py CONFIG START END

Reads the stored hindcast statistics (``output_dir/hindcast``) and prints, per outlet, the
mean, the monthly climatology (UTC months) of ``t_mean_c``, the mean diel range and the
5-95 % range; plus the discharge-weighted bay total. Compares with the constant river
temperature of the Delft3D Guanabara case (21.9 °C, deflt3d-operational D058/D073).
This is not a validation: no river temperature observation is used.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime

import numpy as np

from rainfall_runoff import operational as ops
from rainfall_runoff.config import load_config

DELFT_CONSTANT_C = 21.9


def main(argv: list[str]) -> int:
    cfg = load_config(argv[0])
    case = ops.load_case(cfg)
    t0 = ops._t(datetime.fromisoformat(argv[1].replace("Z", "+00:00")))
    t1 = ops._t(datetime.fromisoformat(argv[2].replace("Z", "+00:00")))
    st = ops.load_hindcast(case, t0, t1)
    if st is None or st.t_mean is None:
        raise SystemExit("no stored temperature statistics for the period")
    t, q = st.t_mean, st.mean
    months = st.interval_end.astype("datetime64[M]").astype(int) % 12 + 1
    days = st.interval_end.astype("datetime64[D]")
    out: dict[str, object] = {"period": [argv[1], argv[2]], "hours": int(t.shape[0])}
    rows = {}
    for k, oid in enumerate(case.outlet_ids):
        clim = [
            float(t[months == m, k].mean()) if (months == m).any() else None for m in range(1, 13)
        ]
        rng = [float(np.ptp(t[days == d, k])) for d in np.unique(days)]
        rows[oid] = {
            "mean_c": round(float(t[:, k].mean()), 2),
            "p05_p95_c": [round(float(x), 2) for x in np.percentile(t[:, k], [5, 95])],
            "monthly_c": [None if x is None else round(x, 2) for x in clim],
            "mean_diel_range_c": round(float(np.mean(rng)), 2),
            "mean_band_p90_p10_c": round(float(np.mean(st.t_p90[:, k] - st.t_p10[:, k])), 2),
        }
    bay = (q * t).sum(axis=1) / q.sum(axis=1)
    out["outlets"] = rows
    out["bay_discharge_weighted"] = {
        "mean_c": round(float(bay.mean()), 2),
        "monthly_c": [
            round(float(bay[months == m].mean()), 2) if (months == m).any() else None
            for m in range(1, 13)
        ],
        "delft_constant_c": DELFT_CONSTANT_C,
    }
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
