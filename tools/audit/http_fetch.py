"""Download public files over HTTPS with atomic writes and a provenance manifest (D009).

Usage (inside the project env):
    python tools/audit/http_fetch.py OUT_DIR URL [URL ...]

Each file is streamed to OUT_DIR/<name>.part and renamed only after the size
matches Content-Length (when given). OUT_DIR/manifest.jsonl gets one line per file
with url, size, sha256 and UTC time. Existing files are skipped, never overwritten.
No credentials are used; only anonymous public URLs are accepted.
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path


def fetch(url: str, out: Path) -> dict[str, object] | None:
    if not url.startswith("https://"):
        raise SystemExit(f"only https URLs are accepted: {url}")
    dest = out / url.rsplit("/", 1)[-1]
    if dest.exists():
        print(f"exists, skipped: {dest.name}")
        return None
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    n = 0
    req = urllib.request.Request(url, headers={"User-Agent": "rainfall-runoff-tools"})
    with urllib.request.urlopen(req, timeout=120) as r, open(part, "wb") as fh:
        expected = r.headers.get("Content-Length")
        while chunk := r.read(1 << 20):
            fh.write(chunk)
            h.update(chunk)
            n += len(chunk)
    if expected is not None and int(expected) != n:
        part.unlink()
        raise SystemExit(f"size mismatch for {url}: {n} != {expected}")
    part.rename(dest)
    print(f"{dest.name}: {n} bytes")
    return {
        "url": url,
        "file": dest.name,
        "bytes": n,
        "sha256": h.hexdigest(),
        "retrieved_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def main(argv: list[str]) -> int:
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for url in argv[1:]:
        rec = fetch(url, out)
        if rec is not None:
            with open(out / "manifest.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
