import hashlib
import os
import stat

import pytest

from rainfall_runoff.config import load_config
from rainfall_runoff.provenance import (
    AssetRecord,
    append_manifest,
    atomic_write_bytes,
    directory_bytes,
    read_manifest,
    sha256_file,
    storage_report,
)


def test_atomic_write_and_hash(tmp_path):
    target = atomic_write_bytes(tmp_path / "a" / "x.bin", b"hello")
    assert target.read_bytes() == b"hello"
    assert sha256_file(target) == hashlib.sha256(b"hello").hexdigest()
    assert not list(target.parent.glob("*.part"))


def test_atomic_write_keeps_old_content_on_failure(tmp_path, monkeypatch):
    target = atomic_write_bytes(tmp_path / "x.bin", b"old")

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr("os.replace", boom)
    with pytest.raises(OSError):
        atomic_write_bytes(target, b"new")
    assert target.read_bytes() == b"old"
    assert not list(tmp_path.glob("*.part"))


META = dict(provider="p", product="x", version="1", source="https://h/x", license="L")


@pytest.mark.parametrize(
    "override",
    [
        {"license": " "},
        {"source": "https://h/x?api_key=abc"},
        {"source": "https://user:pw@h/x"},
        {"retrieved_utc": "2026-11-30 22:00"},
        {"local_path": "/abs/x.bin"},
        {"size_bytes": -1},
    ],
)
def test_asset_record_rejects_bad_fields(override):
    kw = dict(META, asset_id="a", sha256="0" * 64, size_bytes=1, local_path="x.bin")
    kw.update(override)
    with pytest.raises(ValueError):
        AssetRecord(**kw)


def test_manifest_truncated_tail_skipped_but_corrupt_middle_raises(tmp_path):
    m = tmp_path / "m.jsonl"
    m.write_text('{"a": 1}\n{"a": 2')
    with pytest.warns(UserWarning):
        assert read_manifest(m) == [{"a": 1}]
    m.write_text('{"a": 1}\n{bad\n{"a": 3}\n')
    with pytest.raises(ValueError):
        read_manifest(m)


def test_atomic_write_permissions_follow_umask(tmp_path):
    old = os.umask(0o022)
    try:
        f = atomic_write_bytes(tmp_path / "p.bin", b"x")
    finally:
        os.umask(old)
    assert stat.S_IMODE(f.stat().st_mode) == 0o644


def test_asset_record_rules_and_manifest_append(tmp_path):
    f = atomic_write_bytes(tmp_path / "d.bin", b"12345")
    ok = AssetRecord.from_file(f, tmp_path, **META, asset_id="a1")
    assert ok.size_bytes == 5 and ok.local_path == "d.bin"
    with pytest.raises(ValueError):
        AssetRecord(**META, asset_id="a2")  # ok without hash
    failed = AssetRecord(**META, asset_id="a3", status="failed", error="HTTP 404")
    with pytest.raises(ValueError):
        AssetRecord(**META, asset_id="a4", status="failed")
    m = tmp_path / "manifest.jsonl"
    append_manifest(m, ok)
    append_manifest(m, failed)
    rows = read_manifest(m)
    assert [r["asset_id"] for r in rows] == ["a1", "a3"]
    assert rows[1]["status"] == "failed"


def test_storage_report_flags_over_budget(tmp_path):
    cfg_path = tmp_path / "case.yaml"
    cfg_path.write_text(
        "case_id: t\nregion: {}\nterrain: {max_native_pixel_size_m: 10}\nforcing: {}\n"
        "model: {}\nreferences: {library_path: refs}\n"
        "paths: {raw: raw, processed: proc, runs: runs, cache: cache}\n"
        "storage: {raw_gb: 1.0e-9, processed_gb: 1, cache_gb: 1, ceiling_gb: 3}\n"
    )
    atomic_write_bytes(tmp_path / "raw" / "f.bin", b"0123456789")
    assert directory_bytes(tmp_path / "raw") == 10
    rows = {r.area: r for r in storage_report(load_config(cfg_path))}
    assert rows["raw"].over_budget
    assert not rows["processed"].over_budget and rows["processed"].used_gb == 0
    assert not rows["total"].over_budget
    assert rows["runs"].budget_gb is None


def test_storage_warns_near_budget_and_rejects_overlap(tmp_path):
    cfg_path = tmp_path / "case.yaml"
    body = (
        "case_id: t\nregion: {}\nterrain: {max_native_pixel_size_m: 10}\nforcing: {}\n"
        "model: {}\nreferences: {library_path: refs}\n"
        "paths: {raw: raw, processed: PROC, runs: runs}\n"
        "storage: {raw_gb: 1.0e-8, processed_gb: 1, cache_gb: 1, ceiling_gb: 3,"
        " warn_fraction: 0.5}\n"
    )
    cfg_path.write_text(body.replace("PROC", "proc"))
    atomic_write_bytes(tmp_path / "raw" / "f.bin", b"x" * 6)  # 60 % of 1e-8 GB
    rows = {r.area: r for r in storage_report(load_config(cfg_path))}
    assert rows["raw"].near_budget and not rows["raw"].over_budget
    cfg_path.write_text(body.replace("PROC", "raw/proc"))
    with pytest.raises(ValueError, match="overlap"):
        storage_report(load_config(cfg_path))
