"""Audit helper: fetch selected members of a remote zip by HTTP byte range.

Usage (inside the project env):
    python tools/audit/fetch_zip_members_by_range.py <url> <out_dir> <prefix> [<prefix> ...]

Only members whose base name (without extension) equals one of the prefixes
are fetched, e.g. ``hid_trecho_drenagem_l`` selects ``.shp/.shx/.dbf/.prj/.cpg``.
The zip central directory is read first (a few tens of KB); each member is then
fetched from its local header, decompressed, checked against the CRC32 stored in
the archive, written atomically and recorded (sha256, size, source URL, CRC32)
in ``<out_dir>/fetch_manifest.json``. The remote archive is never fully
downloaded. Members already present with a matching CRC32 are skipped.
"""

from __future__ import annotations

import io
import json
import struct
import sys
import urllib.request
import zipfile
import zlib
from datetime import UTC, datetime
from pathlib import Path

from rainfall_runoff.provenance import atomic_write_bytes, sha256_file

_TIMEOUT = 300


def _head_size(url: str) -> int:
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        if resp.headers.get("Accept-Ranges", "").lower() != "bytes":
            raise RuntimeError("server does not advertise byte-range support")
        return int(resp.headers["Content-Length"])


def _get_range(url: str, start: int, end_inclusive: int) -> bytes:
    req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end_inclusive}"})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        if resp.status != 206:
            raise RuntimeError(f"expected HTTP 206 for a range request, got {resp.status}")
        data: bytes = resp.read()
    if len(data) != end_inclusive - start + 1:
        raise RuntimeError(f"short range read at {start}: {len(data)} bytes")
    return data


class _RangeFile(io.RawIOBase):
    """Seekable read-only view of a remote file (used only for the central directory)."""

    def __init__(self, url: str, size: int) -> None:
        self.url, self.size, self.pos, self.fetched = url, size, 0, 0

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, off: int, whence: int = 0) -> int:
        self.pos = {0: off, 1: self.pos + off, 2: self.size + off}[whence]
        return self.pos

    def readinto(self, buf: memoryview) -> int:  # type: ignore[override]
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        data = _get_range(self.url, self.pos, self.pos + n - 1)
        buf[:n] = data
        self.pos += n
        self.fetched += n
        return n


def _member_bytes(url: str, info: zipfile.ZipInfo) -> bytes:
    header = _get_range(url, info.header_offset, info.header_offset + 29)
    sig, *_rest = struct.unpack("<IHHHHHIIIHH", header)
    if sig != 0x04034B50:
        raise RuntimeError(f"{info.filename}: bad local header signature")
    name_len, extra_len = struct.unpack("<HH", header[26:30])
    data_start = info.header_offset + 30 + name_len + extra_len
    if info.compress_size == 0:
        return b""
    comp = _get_range(url, data_start, data_start + info.compress_size - 1)
    if info.compress_type == zipfile.ZIP_STORED:
        data = comp
    elif info.compress_type == zipfile.ZIP_DEFLATED:
        data = zlib.decompress(comp, -15)
    else:
        raise RuntimeError(f"{info.filename}: unsupported compression {info.compress_type}")
    if len(data) != info.file_size:
        raise RuntimeError(f"{info.filename}: size {len(data)} != {info.file_size}")
    if zlib.crc32(data) & 0xFFFFFFFF != info.CRC:
        raise RuntimeError(f"{info.filename}: CRC32 mismatch")
    return data


def main(argv: list[str]) -> int:
    url, out_dir, prefixes = argv[0], Path(argv[1]), set(argv[2:])
    if not prefixes:
        raise SystemExit("give at least one member prefix")
    size = _head_size(url)
    rf = _RangeFile(url, size)
    with zipfile.ZipFile(io.BufferedReader(rf, buffer_size=1 << 16)) as zf:
        infos = [i for i in zf.infolist() if Path(i.filename).stem in prefixes]
    found = {Path(i.filename).stem for i in infos}
    if found != prefixes:
        raise SystemExit(f"members not found for: {sorted(prefixes - found)}")
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "fetch_manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {"source_url": url, "archive_size_bytes": size, "members": {}}
    )
    if manifest["source_url"] != url:
        raise SystemExit("out_dir already holds members of a different archive")
    for info in infos:
        target = out_dir / Path(info.filename).name
        rec = manifest["members"].get(info.filename)
        if target.exists() and rec and rec["crc32"] == f"{info.CRC:08x}":
            if sha256_file(target) == rec["sha256"]:
                print("skip", info.filename)
                continue
        data = _member_bytes(url, info)
        atomic_write_bytes(target, data)
        manifest["members"][info.filename] = {
            "file": target.name,
            "crc32": f"{info.CRC:08x}",
            "size_bytes": info.file_size,
            "compressed_bytes": info.compress_size,
            "sha256": sha256_file(target),
            "retrieved_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        atomic_write_bytes(
            manifest_path, json.dumps(manifest, indent=1, sort_keys=True).encode("utf-8")
        )
        print(f"ok {info.filename} {info.compress_size} -> {info.file_size}")
    print("central-directory bytes read:", rf.fetched)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
