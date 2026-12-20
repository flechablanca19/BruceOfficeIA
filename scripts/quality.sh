#!/usr/bin/env bash
# Suite de calidad local para BruceOfficeV1.0.
#
# Uso:
#   ./scripts/quality.sh                  # validaciones base + lint si está instalado
#   ./scripts/quality.sh --no-lint        # solo validaciones base
#   ./scripts/quality.sh --lint-only      # solo ruff + black + mypy
#   ./scripts/quality.sh --require-lint   # falla si falta ruff/black/mypy
#
# Variables:
#   QUALITY_BIN  Directorio con los binarios ruff/black/mypy (si no están en PATH).
#
# Validaciones base: py_compile, unittest, secret_scan y node --check (si hay node).
# Lint: ruff check scripts tests, black --check scripts tests, mypy scripts.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

RUN_BASE=1
RUN_LINT=1
REQUIRE_LINT=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-lint) RUN_LINT=0; shift ;;
    --lint-only) RUN_BASE=0; RUN_LINT=1; shift ;;
    --require-lint) REQUIRE_LINT=1; shift ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "[ERROR] Opción desconocida: $1" >&2; exit 2 ;;
  esac
done

command -v python3 >/dev/null 2>&1 || { echo "[ERROR] python3 no encontrado" >&2; exit 1; }

find_tool() {
  local name="$1"
  if [[ -n "${QUALITY_BIN:-}" && -x "${QUALITY_BIN}/${name}" ]]; then
    printf '%s\n' "${QUALITY_BIN}/${name}"
    return 0
  fi
  if command -v "$name" >/dev/null 2>&1; then
    command -v "$name"
    return 0
  fi
  return 1
}

run_base() {
  echo "[*] Sintaxis Python (py_compile)..."
  python3 -m py_compile scripts/*.py tests/*.py
  echo "[*] Pruebas unitarias (unittest)..."
  python3 -m unittest discover -s tests
  echo "[*] Escaneo de secretos..."
  bash scripts/secret_scan.sh
  if command -v node >/dev/null 2>&1; then
    echo "[*] Sintaxis JavaScript (node --check)..."
    node --check bridge/openwebui-opencode-bridge.mjs
  else
    echo "[SKIP] node no instalado; se omite la comprobación del bridge."
  fi
}

run_lint() {
  local missing=0
  local tool path

  for tool in ruff black mypy; do
    if ! path="$(find_tool "$tool")"; then
      echo "[SKIP] ${tool} no instalado (instálalo o define QUALITY_BIN)."
      missing=1
      continue
    fi
    case "$tool" in
      ruff)
        echo "[*] ruff check scripts tests..."
        "$path" check scripts tests
        ;;
      black)
        echo "[*] black --check scripts tests..."
        "$path" --check scripts tests
        ;;
      mypy)
        echo "[*] mypy scripts..."
        "$path" scripts
        ;;
    esac
  done

  if [[ "$missing" -eq 1 && "$REQUIRE_LINT" -eq 1 ]]; then
    echo "[ERROR] Faltan herramientas de lint. Instálalas con:" >&2
    echo "        python3 -m pip install -r requirements-dev.txt" >&2
    echo "        o crea un venv con 'uv venv .venv && uv pip install --python .venv/bin/python ruff black mypy' y exporta QUALITY_BIN=.venv/bin" >&2
    exit 1
  fi
}

if [[ "$RUN_BASE" -eq 1 ]]; then
  run_base
fi
if [[ "$RUN_LINT" -eq 1 ]]; then
  run_lint
fi

echo "[OK] Calidad completada."
