#!/usr/bin/env bash
# Escaneo de secretos en archivos de texto del proyecto (sin salir a red).
# Uso: ./scripts/secret_scan.sh [DIRECTORIO]
# Código de salida: 0 = sin coincidencias, 1 = coincidencias encontradas, 2 = error.
# Nunca imprime el contenido de la línea: solo archivo:línea.
set -uo pipefail

ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT" || exit 2

PATTERNS=(
  'sk-or-[A-Za-z0-9_-]{16,}'
  '-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----'
  '\bgh[pousr]_[A-Za-z0-9]{20,}\b'
  '\bAKIA[0-9A-Z]{16}\b'
  '\bAIza[0-9A-Za-z_-]{30,}\b'
  '(^|[^A-Za-z])Bearer[[:space:]]+[A-Za-z0-9._~+/-]{20,}=*'
  '(api[_-]?key|secret[_-]?key|password|passwd)[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"'$[:space:]]{8,}["'"'"']'
)

mapfile -d '' FILES < <(
  find . \
    \( -type d \( -name '.git' -o -name 'node_modules' -o -name '__pycache__' \
                 -o -name 'backups' -o -name '.venv' -o -name 'evidence' -o -name 'evidences' \
                 -o -name 'reports' -o -name 'osint_pasivo' -o -name 'agency-agents' \
                 -o -name 'opencode-pixel-office' -o -name 'dist' \) \) -prune -o \
    -type f \
    \( -name '*.md' -o -name '*.py' -o -name '*.sh' -o -name '*.mjs' -o -name '*.js' \
       -o -name '*.json' -o -name '*.sql' -o -name '*.txt' -o -name '*.example' \
       -o -name '*.yml' -o -name '*.yaml' -o -name '*.env' \) \
    ! -name 'secret_scan.sh' \
    ! -name '*.bak*' ! -name '*.pdf' ! -name '*.db' ! -name '*.pyc' ! -name '*.tar.gz' \
    ! -path './.env' \
    ! -path './config/openwebui-sessions.json' \
    ! -path './config/kali-mcp.json' \
    -print0
)

if [[ ${#FILES[@]} -eq 0 ]]; then
  echo "[ERROR] No se encontraron archivos para escanear en $ROOT" >&2
  exit 2
fi

GREP_ARGS=()
for pat in "${PATTERNS[@]}"; do
  GREP_ARGS+=(-e "$pat")
done

# Allowlist explícita y acotada (revisada manualmente el 2026-12-18):
# - Cabeceras PEM de ejemplo en documentación (sin cuerpo de clave).
# - Fixtures de test del plugin nuclei (valores de prueba, no secretos).
ALLOW_EXACT=(
  "./agency-agents/security/security-senior-secops.md:46"
  "./agency-agents/security/security-senior-secops.md:47"
  "./agency-agents/security/security-senior-secops.md:48"
)
ALLOW_PREFIXES=(
  "./opencode-pixel-office/plugin/nuclei-plugin/internal/tests/integration/testdata/"
)

is_allowed() {
  local hit="$1"
  for a in "${ALLOW_EXACT[@]}"; do
    [[ "$hit" == "$a" ]] && return 0
  done
  for p in "${ALLOW_PREFIXES[@]}"; do
    [[ "$hit" == "$p"* ]] && return 0
  done
  return 1
}

# Una sola pasada de grep sobre todos los archivos; se descarta el contenido de la línea.
MATCHES=$(printf '%s\0' "${FILES[@]}" | xargs -0 -r grep -nIEH "${GREP_ARGS[@]}" -- 2>/dev/null \
  | awk -F: '{print $1 ":" $2}' | sort -u)

echo "[INFO] Archivos escaneados: ${#FILES[@]}"
REAL=0
ALLOWED=0
if [[ -n "$MATCHES" ]]; then
  while IFS= read -r hit; do
    [[ -n "$hit" ]] || continue
    if is_allowed "$hit"; then
      ALLOWED=$((ALLOWED + 1))
    else
      echo "[SECRET?] $hit"
      REAL=$((REAL + 1))
    fi
  done <<< "$MATCHES"
fi
if [[ "$ALLOWED" -gt 0 ]]; then
  echo "[INFO] Coincidencias en allowlist revisada: ${ALLOWED}"
fi
if [[ "$REAL" -gt 0 ]]; then
  echo "[FAIL] Se detectaron ${REAL} posible(s) secreto(s). Revisar, rotar/eliminar (valores no mostrados)."
  exit 1
fi
echo "[OK] Escaneo de secretos sin coincidencias fuera de la allowlist."
exit 0
