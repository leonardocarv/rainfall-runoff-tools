"""Fetch selected files from INEA's public hydrometeorological Google Drive (D004).

The folder is published in INEA's official guide "Orientações para uso dos dados"
(updated 2023-01-30, www.inea.rj.gov.br, Monitoramento Hidrometeorológico). Data are
raw unless stated otherwise by INEA; telemetric times are local until 2014 and UTC
from 2015 (INEA guide). No licence is stated; cite INEA as the source.

Usage (inside the project env):
    python tools/audit/inea_drive_fetch.py LISTING OUT REGEX [REGEX ...]

LISTING  text file of "<file id> <relative path>" lines (gdown folder listing)
OUT      destination root; files keep their relative paths
REGEX    a file is fetched if its path matches any expression

Each file is written atomically (.part) and recorded in OUT/manifest.jsonl with its
Drive id, path, size and sha256. Existing files are skipped.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

import gdown


def main(argv: list[str]) -> int:
    listing, out, pats = Path(argv[0]), Path(argv[1]), [re.compile(p) for p in argv[2:]]
    rows = []
    for line in listing.read_text(encoding="utf-8").splitlines():
        parts = line.split(" ", 1)
        if len(parts) == 2 and re.fullmatch(r"[A-Za-z0-9_-]{20,}", parts[0]):
            rows.append(parts)
    sel = [(i, p) for i, p in rows if any(r.search(p) for r in pats)]
    print(f"{len(sel)} of {len(rows)} files selected")
    out.mkdir(parents=True, exist_ok=True)
    for fid, rel in sel:
        target = out / rel
        if ".." in Path(rel).parts:
            raise SystemExit(f"unsafe path {rel}")
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        got = gdown.download(id=fid, output=str(part), quiet=True)
        if not got or not part.exists():
            print("FAILED", rel)
            continue
        data = part.read_bytes()
        part.replace(target)
        with open(out / "manifest.jsonl", "a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "path": rel,
                        "drive_id": fid,
                        "bytes": len(data),
                        "sha256": hashlib.sha256(data).hexdigest(),
                        "retrieved_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                        "source": "INEA public Google Drive (guide 'Orientações')",
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        print(f"{len(data):>12,d}  {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
