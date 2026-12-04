"""Delivery to object storage (D023): S3 client parsing/signing and the publish/retention flow."""

from __future__ import annotations

import json
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml

from rainfall_runoff import operational as ops
from rainfall_runoff.config import load_config
from rainfall_runoff.publish import deliver
from rainfall_runoff.publish.s3 import S3Client, S3Object, read_env


class FakeS3(S3Client):
    def __init__(self) -> None:
        super().__init__("https://acct.example", "bkt", "AK", "SECRET")
        self.store: dict[str, bytes] = {}
        self.order: list[str] = []

    def put(self, key: str, body: bytes, content_type: str = "") -> None:
        self.store[key] = body
        self.order.append(key)

    def get(self, key: str) -> bytes:
        return self.store[key]

    def delete(self, key: str) -> None:
        del self.store[key]
        self.order.append("DEL " + key)

    def list(self, prefix: str = "", delimiter: str = "") -> tuple[list[S3Object], list[str]]:
        keys = sorted(k for k in self.store if k.startswith(prefix))
        if not delimiter:
            return [S3Object(k, len(self.store[k]), datetime.now(UTC)) for k in keys], []
        subs = sorted(
            {
                prefix + k[len(prefix) :].split(delimiter)[0] + delimiter
                for k in keys
                if delimiter in k[len(prefix) :]
            }
        )
        return [], subs


def test_read_env_and_repr_hide_secrets(tmp_path: Path) -> None:
    f = tmp_path / ".env"
    f.write_text(
        "# c\nR2_BUCKET='b'\nexport R2_ACCESS_KEY_ID=ak\nR2_SECRET_ACCESS_KEY=\"sk\"\n"
        "R2_ENDPOINT_URL=https://x.example/\nOTHER=1\n"
    )
    assert read_env(f) == {
        "R2_BUCKET": "b",
        "R2_ACCESS_KEY_ID": "ak",
        "R2_SECRET_ACCESS_KEY": "sk",
        "R2_ENDPOINT_URL": "https://x.example/",
    }
    c = S3Client.from_env_file(f)
    assert "sk" not in repr(c) and c.endpoint == "https://x.example"


def test_signed_request_and_list_pagination() -> None:
    pages = [
        b'<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<Contents><Key>p/a</Key><Size>3</Size><LastModified>2026-12-01T00:00:00.000Z"
        b"</LastModified></Contents><IsTruncated>true</IsTruncated>"
        b"<NextContinuationToken>t1</NextContinuationToken></ListBucketResult>",
        b'<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
        b"<CommonPrefixes><Prefix>p/x/</Prefix></CommonPrefixes>"
        b"<IsTruncated>false</IsTruncated></ListBucketResult>",
    ]
    seen: list[urllib.request.Request] = []

    def sender(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
        seen.append(req)
        return 200, pages[len(seen) - 1]

    c = S3Client("https://acct.example", "bkt", "AK", "SECRET", sender=sender)
    objs, prefixes = c.list("p/", "/")
    assert [o.key for o in objs] == ["p/a"] and prefixes == ["p/x/"]
    assert "continuation-token=t1" in seen[1].full_url
    auth = seen[0].get_header("Authorization")
    assert auth.startswith("AWS4-HMAC-SHA256 Credential=AK/") and "/auto/s3/aws4_request" in auth
    assert "SECRET" not in auth and seen[0].full_url.startswith("https://acct.example/bkt?")
    # deterministic signature for a fixed time
    t = datetime(2026, 12, 3, 12, tzinfo=UTC)
    a = c._request("PUT", "k/x.csv", body=b"1", now=t).get_header("Authorization")
    b = c._request("PUT", "k/x.csv", body=b"1", now=t).get_header("Authorization")
    d = c._request("PUT", "k/x.csv", body=b"2", now=t).get_header("Authorization")
    assert a == b != d


def _cycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[object, Path]:
    from tests.unit.test_ops_synthetic_case import _case, _fake_gfs

    path = _case(tmp_path)
    d = yaml.safe_load(path.read_text())
    d["operational"]["publish"] = {
        "env_file": str(tmp_path / ".env"),
        "prefix": "private/rivers/test",
        "retention_days": 7,
        "hindcast_start_utc": "2030-01-02T00:00:00Z",
    }
    path.write_text(yaml.safe_dump(d))
    cfg = load_config(path)
    _fake_gfs(monkeypatch, missing=set())
    assert ops.ops_cycle(cfg, now=datetime(2030, 1, 12, 10, tzinfo=UTC), fetch_era5=False) == 0
    return cfg, deliver.latest_cycle_dir(cfg)


def test_publish_flow_ready_last_and_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, cdir = _cycle(tmp_path, monkeypatch)
    s3 = FakeS3()
    res = deliver.publish_cycle(cfg, cdir, s3, now=datetime(2030, 1, 12, 11, tzinfo=UTC))  # type: ignore[arg-type]
    assert not res.skipped and s3.order[-1] == "private/rivers/test/2030011206/_READY.json"
    ready = json.loads(s3.store[s3.order[-1]])
    names = {f["name"] for f in ready["files"]}
    assert {"discharge.csv", "hindcast/discharge.csv", "README.txt"} <= names
    assert ready["era5_end_utc"] == "2030-01-10T23:00:00Z"
    hc = s3.store["private/rivers/test/2030011206/hindcast/discharge.csv"].decode().splitlines()
    assert hc[1].split(",")[1] == "2030-01-02T00:00:00Z"  # from hindcast_start_utc
    n = len(s3.order)
    assert deliver.publish_cycle(cfg, cdir, s3).skipped and len(s3.order) == n  # type: ignore[arg-type]


def test_retention_only_old_runs_under_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, _ = _cycle(tmp_path, monkeypatch)
    s3 = FakeS3()
    for k in (
        "private/rivers/test/2030010100/_READY.json",
        "private/rivers/test/2030010100/a.csv",
        "private/rivers/test/2030011000/a.csv",
        "private/rivers/test/notes/x.txt",
        "private/roms/2030010100/a.nc",
    ):
        s3.store[k] = b"x"
    deleted = deliver.retention(cfg, s3, now=datetime(2030, 1, 12, 10, tzinfo=UTC))  # type: ignore[arg-type]
    assert deleted == [
        "private/rivers/test/2030010100/a.csv",
        "private/rivers/test/2030010100/_READY.json",
    ]
    assert (
        "private/roms/2030010100/a.nc" in s3.store and "private/rivers/test/notes/x.txt" in s3.store
    )


def test_clean_local_keeps_recent_and_non_cycle_folders(tmp_path: Path) -> None:
    from tests.unit.test_ops_synthetic_case import _case

    cfg = load_config(_case(tmp_path))
    for rel in ("out/cycles/2030010100", "out/cycles/2030011100", "gfs/2030010100", "gfs/misc"):
        (tmp_path / rel).mkdir(parents=True)
    (tmp_path / "out" / "hindcast").mkdir()
    removed = ops.clean_local(cfg, 7, now=datetime(2030, 1, 12, tzinfo=UTC))
    assert sorted(p.relative_to(tmp_path).as_posix() for p in removed) == [
        "gfs/2030010100",
        "out/cycles/2030010100",
    ]
    assert (tmp_path / "out/cycles/2030011100").exists() and (tmp_path / "gfs/misc").exists()


def test_publish_replace_removes_ready_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg, cdir = _cycle(tmp_path, monkeypatch)
    s3 = FakeS3()
    deliver.publish_cycle(cfg, cdir, s3)  # type: ignore[arg-type]
    s3.order.clear()
    res = deliver.publish_cycle(cfg, cdir, s3, replace=True)  # type: ignore[arg-type]
    assert not res.skipped
    assert s3.order[0] == "DEL private/rivers/test/2030011206/_READY.json"
    assert s3.order[-1] == "private/rivers/test/2030011206/_READY.json"
