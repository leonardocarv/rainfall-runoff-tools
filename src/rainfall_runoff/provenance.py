"""Provenance records, hashing, atomic writes and storage-budget checks.

Asset records follow docs/DATA_CONTRACTS.md. Records are appended to a JSON
Lines manifest; existing lines are never rewritten. Failed requests are
recorded too (``status="failed"``). Spatial and temporal fields are optional
because some assets (station catalogues, documents) have no grid or period;
a workflow that needs them must check them explicitly.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import warnings
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from .config import CaseConfig

_CHUNK = 1 << 20
_UTC_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_SECRET_HINT = re.compile(
    r"(?i)(api[_-]?key|token|password|passwd|secret|signature|credential)\s*[=:]|//[^/\s:@]+:[^/\s@]+@"
)


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:  # e.g. platforms without directory fds
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _current_umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


def atomic_write_bytes(path: str | Path, data: bytes) -> Path:
    """Write ``data`` to ``path`` via a temporary file in the same directory.

    The target either keeps its old content or receives the complete new
    content; a partially written file is never left under the final name.
    The file gets the usual permissions (0666 minus the umask).
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".part", dir=path.parent)
    try:
        try:
            fh = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            raise
        with fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o666 & ~_current_umask())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    _fsync_dir(path.parent)
    return path


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class AssetRecord:
    """One raw asset (or one failed attempt to obtain it)."""

    asset_id: str
    provider: str
    product: str
    version: str
    source: str  # URL or request parameters, never credentials
    license: str
    status: Literal["ok", "failed"] = "ok"
    retrieved_utc: str = field(default_factory=utc_now)
    local_path: str | None = None  # relative to the case raw directory
    sha256: str | None = None
    size_bytes: int | None = None
    bbox_lonlat: tuple[float, float, float, float] | None = None
    crs: str | None = None
    native_resolution: str | None = None
    time_coverage: tuple[str, str] | None = None
    lineage: str | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        for name in ("asset_id", "provider", "product", "version", "source", "license"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        if _SECRET_HINT.search(self.source):
            raise ValueError("source appears to contain credentials; record it without secrets")
        if not _UTC_STAMP.match(self.retrieved_utc):
            raise ValueError("retrieved_utc must look like YYYY-MM-DDTHH:MM:SSZ")
        if self.local_path is not None and Path(self.local_path).is_absolute():
            raise ValueError("local_path must be relative (portable manifests)")
        if self.size_bytes is not None and self.size_bytes < 0:
            raise ValueError("size_bytes must be >= 0")
        if self.status == "ok" and (self.sha256 is None or self.size_bytes is None):
            raise ValueError("a successful asset record needs sha256 and size_bytes")
        if self.status == "failed" and not self.error:
            raise ValueError("a failed asset record needs an error message")

    @classmethod
    def from_file(cls, path: str | Path, relative_to: str | Path, **kwargs: Any) -> AssetRecord:
        path = Path(path)
        return cls(
            local_path=path.resolve().relative_to(Path(relative_to).resolve()).as_posix(),
            sha256=sha256_file(path),
            size_bytes=path.stat().st_size,
            **kwargs,
        )


def append_manifest(manifest: str | Path, record: AssetRecord) -> None:
    """Append one record to a JSON Lines manifest (append-only, fsynced)."""
    manifest = Path(manifest)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(asdict(record), sort_keys=True, ensure_ascii=False)
    with manifest.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def read_manifest(manifest: str | Path) -> list[dict[str, Any]]:
    """Read a manifest. A truncated final line (interrupted append) is skipped
    with a warning; a corrupt line anywhere else raises ``ValueError``."""
    lines = Path(manifest).read_text(encoding="utf-8").splitlines()
    rows: list[dict[str, Any]] = []
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            if i == len(lines) - 1:
                warnings.warn(f"{manifest}: skipping truncated last line", stacklevel=2)
            else:
                raise ValueError(f"{manifest}: corrupt line {i + 1}") from exc
    return rows


def directory_bytes(path: str | Path) -> int:
    """Total apparent size of regular files under ``path`` (symlinks not followed)."""
    path = Path(path)
    if not path.exists():
        return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            p = Path(root) / name
            if not p.is_symlink():
                total += p.stat().st_size
    return total


@dataclass(frozen=True)
class StorageUsage:
    area: str
    path: str
    used_gb: float
    budget_gb: float | None  # None: counted in the total but without its own budget
    warn_fraction: float = 1.0

    @property
    def over_budget(self) -> bool:
        return self.budget_gb is not None and self.used_gb > self.budget_gb

    @property
    def near_budget(self) -> bool:
        return self.budget_gb is not None and self.used_gb > self.warn_fraction * self.budget_gb


def storage_report(cfg: CaseConfig) -> list[StorageUsage]:
    """Use of each budgeted area, plus runs, and the total against the ceiling.

    GB means 10**9 bytes. Configured areas must not be nested inside each
    other, otherwise their files are counted twice.
    """
    if cfg.storage is None:
        raise ValueError("no storage budget configured (decision pending)")
    st = cfg.storage
    areas: list[tuple[str, Path, float | None]] = [
        ("raw", cfg.paths.raw, st.raw_gb),
        ("processed", cfg.paths.processed, st.processed_gb),
        ("runs", cfg.paths.runs, None),
    ]
    if cfg.paths.cache is not None:
        areas.append(("cache", cfg.paths.cache, st.cache_gb))
    resolved = [(a, cfg.resolve(p), b) for a, p, b in areas]
    for i, (a1, p1, _) in enumerate(resolved):
        for a2, p2, _ in resolved[i + 1 :]:
            if p1 == p2 or p1 in p2.parents or p2 in p1.parents:
                raise ValueError(f"storage areas {a1!r} and {a2!r} overlap")
    rows = [
        StorageUsage(a, str(p), directory_bytes(p) / 1e9, b, st.warn_fraction)
        for a, p, b in resolved
    ]
    total = sum(r.used_gb for r in rows)
    rows.append(StorageUsage("total", "-", total, st.ceiling_gb, st.warn_fraction))
    return rows
