"""Minimal S3-compatible client (Cloudflare R2) with the standard library only (D023).

AWS Signature Version 4 (``UNSIGNED-PAYLOAD`` is not used: the payload SHA-256 is signed),
path-style URLs ``{endpoint}/{bucket}/{key}``, region ``auto`` (R2). Operations: put, list
(ListObjectsV2, paginated), delete. Credentials come from an env file the caller names; they
are never logged or printed.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
Sender = Callable[[urllib.request.Request, float], tuple[int, bytes]]


def _send(req: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return int(r.status), bytes(r.read())


def read_env(path: Path, prefix: str = "R2_") -> dict[str, str]:
    """KEY=value lines (quotes stripped) whose key starts with ``prefix``."""
    out = {}
    for line in path.read_text("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().removeprefix("export ").strip()
        if k.startswith(prefix):
            out[k] = v.strip().strip("'\"")
    return out


@dataclass(frozen=True)
class S3Object:
    key: str
    size: int
    last_modified: _dt.datetime


@dataclass
class S3Client:
    endpoint: str  # https://<account>.r2.cloudflarestorage.com
    bucket: str
    access_key: str
    secret_key: str
    region: str = "auto"
    timeout: float = 120.0
    sender: Sender = _send

    def __repr__(self) -> str:  # never show the keys
        return f"S3Client(endpoint={self.endpoint!r}, bucket={self.bucket!r})"

    @classmethod
    def from_env_file(cls, path: Path) -> S3Client:
        e = read_env(path)
        missing = [
            k
            for k in ("R2_ENDPOINT_URL", "R2_BUCKET", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")
            if not e.get(k)
        ]
        if missing:
            raise ValueError(f"{path}: missing {missing}")
        return cls(
            e["R2_ENDPOINT_URL"].rstrip("/"),
            e["R2_BUCKET"],
            e["R2_ACCESS_KEY_ID"],
            e["R2_SECRET_ACCESS_KEY"],
        )

    # ------------------------------------------------------------ signing

    def _request(
        self,
        method: str,
        key: str = "",
        query: dict[str, str] | None = None,
        body: bytes = b"",
        headers: dict[str, str] | None = None,
        now: _dt.datetime | None = None,
    ) -> urllib.request.Request:
        now = now or _dt.datetime.now(_dt.UTC)
        amz_date = now.strftime("%Y%m%dT%H%M%SZ")
        day = now.strftime("%Y%m%d")
        host = urllib.parse.urlparse(self.endpoint).netloc
        path = "/" + self.bucket + ("/" + urllib.parse.quote(key, safe="/~") if key else "")
        q = sorted((query or {}).items())
        cq = "&".join(
            f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
            for k, v in q
        )
        payload_hash = hashlib.sha256(body).hexdigest()
        hdrs = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amz_date,
            **{k.lower(): v for k, v in (headers or {}).items()},
        }
        signed = ";".join(sorted(hdrs))
        canonical = "\n".join(
            [
                method,
                path,
                cq,
                "".join(f"{k}:{hdrs[k].strip()}\n" for k in sorted(hdrs)),
                signed,
                payload_hash,
            ]
        )
        scope = f"{day}/{self.region}/s3/aws4_request"
        to_sign = "\n".join(
            [
                "AWS4-HMAC-SHA256",
                amz_date,
                scope,
                hashlib.sha256(canonical.encode()).hexdigest(),
            ]
        )

        def h(k: bytes, m: str) -> bytes:
            return hmac.new(k, m.encode(), hashlib.sha256).digest()

        k = h(h(h(h(("AWS4" + self.secret_key).encode(), day), self.region), "s3"), "aws4_request")
        sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
        hdrs["authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.access_key}/{scope}, "
            f"SignedHeaders={signed}, Signature={sig}"
        )
        hdrs.pop("host")
        url = self.endpoint + path + (f"?{cq}" if cq else "")
        return urllib.request.Request(url, data=body or None, method=method, headers=hdrs)

    # ------------------------------------------------------------ operations

    def put(self, key: str, body: bytes, content_type: str = "application/octet-stream") -> None:
        req = self._request("PUT", key, body=body, headers={"content-type": content_type})
        status, _ = self.sender(req, self.timeout)
        if status not in (200, 201):
            raise OSError(f"PUT {key}: HTTP {status}")

    def put_file(self, key: str, path: Path, content_type: str | None = None) -> None:
        ct = content_type or {
            ".csv": "text/csv",
            ".json": "application/json",
            ".txt": "text/plain",
        }.get(path.suffix, "application/octet-stream")
        self.put(key, path.read_bytes(), ct)

    def get(self, key: str) -> bytes:
        status, body = self.sender(self._request("GET", key), self.timeout)
        if status != 200:
            raise OSError(f"GET {key}: HTTP {status}")
        return body

    def delete(self, key: str) -> None:
        status, _ = self.sender(self._request("DELETE", key), self.timeout)
        if status not in (200, 204):
            raise OSError(f"DELETE {key}: HTTP {status}")

    def list(self, prefix: str = "", delimiter: str = "") -> tuple[list[S3Object], list[str]]:
        """Objects and common prefixes under ``prefix`` (all pages)."""
        objs: list[S3Object] = []
        prefixes: list[str] = []
        token = ""
        while True:
            q = {"list-type": "2", "prefix": prefix}
            if delimiter:
                q["delimiter"] = delimiter
            if token:
                q["continuation-token"] = token
            status, body = self.sender(self._request("GET", query=q), self.timeout)
            if status != 200:
                raise OSError(f"LIST {prefix}: HTTP {status}")
            root = ET.fromstring(body)
            for c in root.findall(f"{NS}Contents"):
                lm = c.findtext(f"{NS}LastModified", "").replace("Z", "+00:00")
                objs.append(
                    S3Object(
                        c.findtext(f"{NS}Key", ""),
                        int(c.findtext(f"{NS}Size", "0")),
                        _dt.datetime.fromisoformat(lm),
                    )
                )
            prefixes += [p.findtext(f"{NS}Prefix", "") for p in root.findall(f"{NS}CommonPrefixes")]
            if root.findtext(f"{NS}IsTruncated") != "true":
                return objs, prefixes
            token = root.findtext(f"{NS}NextContinuationToken", "")
