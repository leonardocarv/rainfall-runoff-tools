"""Minimal client for ANA HidroWebService (https://www.ana.gov.br/hidrowebservice).

Credentials come from a local file (default ``.ana.env``, git-ignored) with lines
``Identificador: ...`` and ``Senha: ...``. They are sent only as request headers to
the ANA authentication endpoint and are never printed or written to disk. The
token (valid 60 min per the ANA manual) is kept in memory and renewed after 15 min.

Every JSON response is saved under OUT with a provenance line in manifest.jsonl
(URL path, parameters, UTC time, sha256, record count). No credential or token is
written to the manifest.

Usage:
  ana_hidroweb.py OUT inventory UF
  ana_hidroweb.py OUT telemetric-adopted CODE YYYY-MM-DD   (30 days ending on date)
  ana_hidroweb.py OUT conventional SERIES CODE YYYY-MM-DD YYYY-MM-DD
      SERIES in {HidroSerieVazao, HidroSerieCotas, HidroSerieChuva,
                 HidroSerieCurvaDescarga, HidroSerieResumoDescarga}
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

import requests

BASE = "https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas"
_TOKEN: dict[str, object] = {}


def _credentials(path: Path) -> tuple[str, str]:
    vals: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            vals[k.strip().lower()] = v.strip()
    if "identificador" not in vals or "senha" not in vals:
        raise SystemExit(f"{path} must contain 'Identificador:' and 'Senha:' lines")
    return vals["identificador"], vals["senha"]


def _token(cred_file: Path) -> str:
    if _TOKEN and time.monotonic() - float(_TOKEN["t"]) < 15 * 60:  # type: ignore[arg-type]
        return str(_TOKEN["tok"])
    ident, pwd = _credentials(cred_file)
    r = requests.get(f"{BASE}/OAUth/v1", headers={"Identificador": ident, "Senha": pwd}, timeout=60)
    if r.status_code != 200:
        raise SystemExit(f"authentication failed: HTTP {r.status_code}")
    tok = (r.json().get("items") or {}).get("tokenautenticacao")
    if not tok:
        raise SystemExit("authentication failed: no token in response")
    _TOKEN.update(tok=tok, t=time.monotonic())
    return str(tok)


def get(cred_file: Path, out: Path, route: str, params: dict[str, str], name: str) -> list:
    target = out / f"{name}.json"
    if target.exists():
        return json.loads(target.read_text())["items"] or []
    for attempt in range(4):
        r = requests.get(
            f"{BASE}/{route}",
            params=params,
            headers={"Authorization": f"Bearer {_token(cred_file)}"},
            timeout=180,
        )
        if r.status_code == 200:
            break
        if r.status_code == 401:
            _TOKEN.clear()
        time.sleep(5 * (attempt + 1))
    else:
        raise SystemExit(f"{route} {params}: HTTP {r.status_code} {r.text[:200]}")
    body = r.content
    data = json.loads(body)
    items = data.get("items") or []
    out.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    tmp.write_bytes(body)
    tmp.replace(target)
    with open(out / "manifest.jsonl", "a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {
                    "file": target.name,
                    "route": route,
                    "params": params,
                    "retrieved_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "records": len(items),
                    "api_status": data.get("status"),
                    "api_message": data.get("message"),
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    return items


def main(argv: list[str]) -> None:
    cred = Path(".ana.env")
    out = Path(argv[1])
    kind = argv[2]
    if kind == "inventory":
        items = get(
            cred,
            out,
            "HidroInventarioEstacoes/v1",
            {"Unidade Federativa": argv[3]},
            f"inventory_{argv[3]}",
        )
    elif kind == "telemetric-adopted":
        code, day = argv[3], argv[4]
        items = get(
            cred,
            out,
            "HidroinfoanaSerieTelemetricaAdotada/v1",
            {
                "Código da Estação": code,
                "Tipo Filtro Data": "DATA_LEITURA",
                "Data de Busca (yyyy-MM-dd)": day,
                "Range Intervalo de busca": "DIAS_30",
            },
            f"telem_adotada_{code}_{day}",
        )
    elif kind == "conventional":
        series, code, d0, d1 = argv[3:7]
        items = get(
            cred,
            out,
            f"{series}/v1",
            {
                "Código da Estação": code,
                "Tipo Filtro Data": "DATA_LEITURA",
                "Data Inicial (yyyy-MM-dd)": d0,
                "Data Final (yyyy-MM-dd)": d1,
            },
            f"{series}_{code}_{d0}_{d1}",
        )
    else:
        raise SystemExit(__doc__)
    print(f"{kind}: {len(items)} records")


if __name__ == "__main__":
    main(sys.argv)
