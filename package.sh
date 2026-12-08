#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DIST_DIR="$ROOT_DIR/dist"
OUT_FILE="$DIST_DIR/org.custom.wavebar.plasmoid"

mkdir -p "$DIST_DIR"

python3 - "$ROOT_DIR/plasmoid" "$OUT_FILE" <<'EOF'
import sys
import zipfile
from pathlib import Path

src_dir = Path(sys.argv[1])
out_file = Path(sys.argv[2])

with zipfile.ZipFile(out_file, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for path in sorted(src_dir.rglob("*")):
        if path.is_file():
            zf.write(path, path.relative_to(src_dir).as_posix())

print(f"Created {out_file}")
EOF
