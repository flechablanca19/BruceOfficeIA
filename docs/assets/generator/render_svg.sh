#!/usr/bin/env bash
# Renderiza cada SVG de docs/assets a PNG @2x con Chrome/Chromium headless.
# Uso: bash docs/assets/generator/render_svg.sh
set -euo pipefail

GEN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ASSETS="$(cd "$GEN_DIR/.." && pwd)"
CHROME_BIN="${CHROME_BIN:-}"
if [ -z "$CHROME_BIN" ]; then
  for candidate in google-chrome google-chrome-stable chromium chromium-browser; do
    if command -v "$candidate" >/dev/null 2>&1; then
      CHROME_BIN="$candidate"
      break
    fi
  done
fi
if [ -z "$CHROME_BIN" ]; then
  echo "No se encontró Chrome/Chromium; exporta CHROME_BIN=/ruta/al/binario" >&2
  exit 1
fi

cd "$ASSETS"
find . -name '*.svg' -print0 | while IFS= read -r -d '' f; do
  dims=$(python3 - "$f" <<'PY'
import re
import sys

head = open(sys.argv[1], encoding="utf-8").read(400)
match = re.search(r'width="(\d+)" height="(\d+)"', head)
if not match:
    raise SystemExit(f"sin dimensiones en {sys.argv[1]}")
print(match.group(1), match.group(2))
PY
)
  read -r w h <<< "$dims"
  out="${f%.svg}.png"
  timeout 60 "$CHROME_BIN" --headless=new --no-sandbox --disable-gpu --hide-scrollbars \
    --force-device-scale-factor=2 --window-size="${w},${h}" --screenshot="$out" \
    "file://$ASSETS/${f#./}" >/dev/null 2>&1
  echo "$f -> ${out} (${w}x${h} @2x)"
done

# Optimización opcional de PNG (cuantización a 256 colores) si Pillow está disponible.
if python3 -c "import PIL" >/dev/null 2>&1; then
  python3 "$GEN_DIR/optimize_png.py"
else
  echo "[aviso] Pillow no está instalado; los PNG conservan color de 24 bits." >&2
fi
