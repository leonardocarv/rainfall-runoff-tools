"""Fetch selected internal 512x512 tiles of a remote tiled GeoTIFF by HTTP range (no resampling)."""
import datetime
import hashlib
import json
import os
import struct
import sys
import urllib.request

url, outdir, lon0, lon1, lat0, lat1 = sys.argv[1], sys.argv[2], *map(float, sys.argv[3:7])
def rng(a, n):
    r = urllib.request.Request(url, headers={'Range': f'bytes={a}-{a+n-1}', 'User-Agent': 'rainfall-runoff-tools-audit'})
    d = urllib.request.urlopen(r, timeout=120).read(); assert len(d) == n, (a, n, len(d)); return d
head = rng(0, 65536); bo = '<'; assert head[:4] == b'II*\x00'
off = struct.unpack('<I', head[4:8])[0]; n = struct.unpack('<H', head[off:off+2])[0]; tags = {}
for i in range(n):
    e = head[off+2+12*i: off+14+12*i]; tag, typ, cnt = struct.unpack('<HHI', e[:8]); vb = e[8:]
    sz = {2:1,3:2,4:4,12:8}.get(typ, 1) * cnt
    raw = vb[:sz] if sz <= 4 else head[struct.unpack('<I', vb)[0]:][:sz]
    fmt = {3:'H',4:'I',12:'d'}.get(typ)
    tags[tag] = raw.decode() if typ == 2 else struct.unpack('<' + fmt*cnt, raw)
W, H = tags[256][0], tags[257][0]; tw, th = tags[322][0], tags[323][0]
sx, sy = tags[33550][0], tags[33550][1]; x0, y0 = tags[33922][3], tags[33922][4]
offs, cnts = tags[324], tags[325]; ntx = -(-W // tw)
c0, c1 = int((lon0 - x0) / sx) // tw, int((lon1 - x0) / sx) // tw
r0, r1 = int((y0 - lat1) / sy) // th, int((y0 - lat0) / sy) // th
os.makedirs(outdir, exist_ok=True)
open(os.path.join(outdir, 'header_0_65535.bin'), 'wb').write(head)
tiles = []
for r in range(r0, r1+1):
    for c in range(c0, c1+1):
        k = r*ntx + c; d = rng(offs[k], cnts[k]); fn = f'tile_r{r:03d}_c{c:03d}.deflate'
        tmp = os.path.join(outdir, fn + '.part'); open(tmp, 'wb').write(d); os.replace(tmp, os.path.join(outdir, fn))
        tiles.append(dict(file=fn, row=r, col=c, byte_offset=offs[k], byte_count=cnts[k], sha256=hashlib.sha256(d).hexdigest()))
man = dict(source_url=url, retrieved_utc=datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'), method='HTTP byte-range of internal TIFF tiles; bytes stored verbatim; no resampling',
           width=W, height=H, tile_w=tw, tile_h=th, pixel_scale_deg=[sx, sy], origin_lonlat_upper_left=[x0, y0], compression=tags[259][0], predictor=tags.get(317,[None])[0],
           sample_format=tags[339][0], bits=tags[258][0], nodata=tags.get(42113), geoascii=tags.get(34737), requested_bbox=[lon0, lat0, lon1, lat1],
           tile_rows=[r0, r1], tile_cols=[c0, c1], header_sha256=hashlib.sha256(head).hexdigest(), tiles=tiles)
json.dump(man, open(os.path.join(outdir, 'fetch_manifest.json'), 'w'), indent=1)
print(json.dumps({k: man[k] for k in ['retrieved_utc','tile_rows','tile_cols','compression','predictor','nodata']}), sum(t['byte_count'] for t in tiles), 'bytes')
