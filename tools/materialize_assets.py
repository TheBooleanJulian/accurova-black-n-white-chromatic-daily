#!/usr/bin/env python3
"""Materialise ABCD's binary assets from their base64 sources.

Why base64? The toolchain that prepared this branch cannot push binary
files to GitHub (its file API is UTF-8-only and corrupts binaries), so
the four assets ship as `*.b64` text alongside this script. Running it
decodes them to the real paths layout.py expects, verifying SHA-256.

Asset provenance: these payloads are Julian's actual files from
`accurova-abcd.zip` — the 953x953 Accurova icon mask and the three
Liberation TTFs, byte-for-byte. The icon mask is the source of truth;
do not regenerate or redraw it. See assets/PROVENANCE.md.

Once the real binaries are committed to the repo (the bootstrap-assets
workflow does this automatically), this script becomes a no-op and the
.b64 files can be deleted.

Usage: python tools/materialize_assets.py
"""

from __future__ import annotations

import base64
import hashlib
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

# (base64 source, target path, expected sha256 of decoded bytes)
ASSETS = [
    ("assets/fonts/LiberationSans-Bold.ttf.b64",
     "assets/fonts/LiberationSans-Bold.ttf",
     "3973aa5054fb467dd5627245d3dc82e37bf16fe075756156a570455871351582"),
    ("assets/fonts/LiberationSans-Regular.ttf.b64",
     "assets/fonts/LiberationSans-Regular.ttf",
     "4659bc0c58c5028dd488ec928d41d9265db43d9b669fc14ca8b0832daca7b144"),
    ("assets/fonts/LiberationSerif-Italic.ttf.b64",
     "assets/fonts/LiberationSerif-Italic.ttf",
     "eaeaf7f2b12544ecde64290c1fa7ec403ff70fd58b313637b265400b20249242"),
    ("assets/accurova_icon_mask.png.b64",
     "assets/accurova_icon_mask.png",
     "f6a642b4c302dfd47daa285a8c87156c2c3d1bda09813506175c76ada6cc4e22"),
]


def ensure_assets() -> None:
    for src_rel, dst_rel, expected in ASSETS:
        dst = BASE / dst_rel
        if dst.exists() and hashlib.sha256(dst.read_bytes()).hexdigest() == expected:
            continue
        src = BASE / src_rel
        if not src.exists():
            raise FileNotFoundError(f"missing asset source: {src_rel}")
        data = base64.b64decode(src.read_text())
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected:
            raise ValueError(f"{src_rel}: sha256 mismatch ({digest} != {expected})")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        print(f"materialised {dst_rel} ({len(data)} bytes)")


if __name__ == "__main__":
    try:
        ensure_assets()
    except (FileNotFoundError, ValueError) as exc:
        sys.exit(f"materialize_assets: {exc}")
    print("assets ready")
