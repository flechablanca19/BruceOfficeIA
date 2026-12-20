#!/usr/bin/env bash
# Bootstrap seguro del workspace BruceOfficeV1.0 (no regenera ni sobrescribe código).
# Uso:
#   ./scripts/setup.sh [--with-mcp] [--no-pip] [--test] [--lint]
#
#   --with-mcp  Registra el MCP kali-linux en ~/.config/opencode/opencode.json (opt-in;
#               modifica configuración global del usuario).
#   --no-pip    No intenta instalar requirements.txt (solo verifica imports).
#   --test      Ejecuta validaciones base (py_compile, tests unitarios, secretos).
#   --lint      Ejecuta análisis estático (ruff, black, mypy); requiere herramientas.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

WITH_MCP=0
SKIP_PIP=0
RUN_TESTS=0
RUN_LINT=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-mcp) WITH_MCP=1; shift ;;
    --no-pip) SKIP_PIP=1; shift ;;
    --test) RUN_TESTS=1; shift ;;
    --lint) RUN_LINT=1; shift ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "[ERROR] Opción desconocida: $1" >&2; exit 2 ;;
  esac
done

echo "[*] Workspace: $REPO_ROOT"
command -v python3 >/dev/null 2>&1 || { echo "[ERROR] python3 no encontrado" >&2; exit 1; }

for f in db/schema.sql requirements.txt scripts/bruce_lib.py scripts/migrate_db.py \
         scripts/init_db.py templates/pentest_report_template.md; do
  [[ -f "$f" ]] || { echo "[ERROR] Falta archivo requerido: $f" >&2; exit 1; }
done

mkdir -p backups evidence reports config db templates
chmod 700 db config reports backups evidence 2>/dev/null || true
chmod +x scripts/*.py scripts/*.sh 2>/dev/null || true
chmod 700 scripts/set_openrouter_key.sh 2>/dev/null || true

if [[ ! -f .env ]]; then
  if [[ -f .env.example ]]; then
    cp .env.example .env
    chmod 600 .env
    echo "[OK] .env creado desde .env.example (0600)."
  else
    echo "[WARN] No existe .env ni .env.example; revisa variables DB_PATH/REPORTS_DIR/EVIDENCE_DIR."
  fi
fi

if ! python3 - <<'PY' >/dev/null 2>&1
import jinja2, markdown, weasyprint, requests, dns  # noqa: F401
PY
then
  if [[ "$SKIP_PIP" -eq 1 ]]; then
    echo "[WARN] Faltan dependencias Python y --no-pip está activo; instala con:"
    echo "       python3 -m pip install --user -r requirements.txt"
  else
    echo "[*] Instalando dependencias Python (modo usuario)..."
    if ! python3 -m pip install --user -r requirements.txt; then
      echo "[WARN] Instalación de dependencias falló (¿sin red?). El flujo Markdown funciona; PDF requiere weasyprint/markdown." >&2
    fi
  fi
else
  echo "[OK] Dependencias Python presentes."
fi

if [[ ! -f db/redteam.db ]]; then
  echo "[*] Inicializando base de datos..."
  python3 scripts/init_db.py --db db/redteam.db --schema db/schema.sql
else
  echo "[OK] Base de datos existente: db/redteam.db"
fi
chmod 600 db/redteam.db 2>/dev/null || true
python3 scripts/migrate_db.py --db db/redteam.db

if [[ "$WITH_MCP" -eq 1 ]]; then
  OPENCODE_CFG="${HOME}/.config/opencode/opencode.json"
  mkdir -p "$(dirname "$OPENCODE_CFG")"
  [[ -f "$OPENCODE_CFG" ]] && cp "$OPENCODE_CFG" "${OPENCODE_CFG}.bak-$(date +%Y%m%d-%H%M%S)"
  python3 - "$OPENCODE_CFG" "$REPO_ROOT/config/kali-mcp.json" <<'PY'
import json, os, sys
cfg_path, proj_path = sys.argv[1], sys.argv[2]
cfg = {}
if os.path.exists(cfg_path) and os.path.getsize(cfg_path) > 0:
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
with open(proj_path, encoding="utf-8") as fh:
    mcp = json.load(fh)
cfg.setdefault("mcp", {})
cfg["mcp"]["kali-linux"] = mcp["mcp"]["kali-linux"]
with open(cfg_path, "w", encoding="utf-8") as fh:
    json.dump(cfg, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
print(f"[OK] MCP 'kali-linux' registrado en {cfg_path}")
PY
else
  echo "[INFO] MCP no modificado (usa --with-mcp para registrar config/kali-mcp.json en opencode)."
fi

if [[ "$RUN_TESTS" -eq 1 ]]; then
  bash scripts/quality.sh --no-lint
fi
if [[ "$RUN_LINT" -eq 1 ]]; then
  bash scripts/quality.sh --lint-only --require-lint
fi

echo ""
echo "[OK] Bootstrap completado."
echo "     Checklist: templates/pentest_checklist.md"
echo "     Documentación: docs/OPERACIONES.md"
echo "     Estado BD: python3 scripts/verify_evidence.py --code <ENG>"
echo "     Reportes: python3 scripts/generate_report.py --code <ENG> [--asset-id N] [--register]"
