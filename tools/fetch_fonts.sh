#!/usr/bin/env bash
# Fetch the three Liberation fonts ABCD needs into assets/fonts/.
# Primary source: official Liberation Fonts 2.1.5 release tarball.
# Fallback: Debian/Ubuntu fonts-liberation package (same upstream).
set -euo pipefail

DEST="assets/fonts"
mkdir -p "$DEST"
WANT=(LiberationSans-Bold.ttf LiberationSans-Regular.ttf LiberationSerif-Italic.ttf)

tmp="$(mktemp -d)"
url="https://github.com/liberationfonts/liberation-fonts/releases/download/2.1.5/liberation-fonts-ttf-2.1.5.tar.gz"
if curl -fsSL "$url" -o "$tmp/fonts.tar.gz"; then
  tar -xzf "$tmp/fonts.tar.gz" -C "$tmp"
  src="$(find "$tmp" -name 'LiberationSans-Bold.ttf' -exec dirname {} \;)"
  for f in "${WANT[@]}"; do cp "$src/$f" "$DEST/$f"; done
else
  echo "release download failed; falling back to apt fonts-liberation" >&2
  sudo apt-get update -qq && sudo apt-get install -y -qq fonts-liberation
  for f in "${WANT[@]}"; do cp "/usr/share/fonts/truetype/liberation/$f" "$DEST/$f"; done
fi

# Sanity: real TrueType files (magic 0x00010000).
python3 - <<'PY'
from pathlib import Path
for name in ("LiberationSans-Bold.ttf", "LiberationSans-Regular.ttf", "LiberationSerif-Italic.ttf"):
    data = Path("assets/fonts", name).read_bytes()
    assert data[:4] == b"\x00\x01\x00\x00", f"{name}: not a TTF"
    print(f"{name}: OK ({len(data)} bytes)")
PY
