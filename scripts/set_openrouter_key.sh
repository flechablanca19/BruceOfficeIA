#!/usr/bin/env bash
# ==============================================================================
# Instala de forma segura una API key de OpenRouter en la configuración de OpenCode.
#
# La clave NUNCA se imprime, no se pasa por argumentos de línea de comandos y no
# queda en el historial del shell: se lee por stdin o con `read -s`.
#
# Uso:
#   ./scripts/set_openrouter_key.sh              # pide la clave por teclado (oculta)
#   printf '%s' "$KEY" | ./scripts/set_openrouter_key.sh   # por stdin
#
# Efectos:
#   - Respaldo con permisos 600 de ~/.config/opencode/opencode.json
#   - Actualiza provider.openrouter.options.apiKey de forma atómica
#   - Deja opencode.json en 600
#   - Actualiza también OPENROUTER_API_KEY en el .env del proyecto si existe
#     (respaldo 600 y escritura atómica; se puede omitir con OPENROUTER_ENV_FILE=)
#   - Verifica el JSON resultante sin imprimir la clave
# ==============================================================================
set -euo pipefail
umask 077

CONFIG="${OPENCODE_CONFIG:-$HOME/.config/opencode/opencode.json}"
ENV_FILE="${OPENROUTER_ENV_FILE-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/.env}"
MIN_LEN=20

if [ ! -f "$CONFIG" ]; then
  echo "ERROR: no existe $CONFIG" >&2
  exit 1
fi

# --- Leer la clave sin mostrarla ---
if [ -t 0 ]; then
  printf 'Pega la API key de OpenRouter (no se mostrará): ' >&2
  IFS= read -rs KEY || true
  printf '\n' >&2
else
  IFS= read -r KEY || true
fi

# Limpiar espacios/CR accidentales
KEY="${KEY//$'\r'/}"
KEY="$(printf '%s' "$KEY" | sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//')"

if [ -z "$KEY" ]; then
  echo "ERROR: clave vacía" >&2
  exit 1
fi
if [ "${#KEY}" -lt "$MIN_LEN" ]; then
  echo "ERROR: clave demasiado corta (${#KEY} < $MIN_LEN)" >&2
  exit 1
fi
if printf '%s' "$KEY" | grep -qE '[[:space:]]'; then
  echo "ERROR: la clave contiene espacios" >&2
  exit 1
fi

# Validación de formato habitual de OpenRouter (informativa, no bloqueante)
case "$KEY" in
  sk-or-v1-*) : ;;
  *) echo "AVISO: la clave no empieza por 'sk-or-v1-'; se instalará igualmente." >&2 ;;
esac

# --- Respaldo ---
TS="$(date -u +%Y%m%dT%H%M%SZ)"
BAK="${CONFIG}.bak.${TS}"
cp -p "$CONFIG" "$BAK"
chmod 600 "$BAK"

# --- Actualización atómica vía Python (la clave entra por stdin, no por argv) ---
KEY="$KEY" CONFIG="$CONFIG" python3 - <<'PY'
import json, os, sys, tempfile

config = os.environ["CONFIG"]
key = os.environ["KEY"]

with open(config, "r", encoding="utf-8") as fh:
    data = json.load(fh)

prov = data.setdefault("provider", {}).setdefault("openrouter", {})
prov.setdefault("options", {})["apiKey"] = key

directory = os.path.dirname(os.path.abspath(config))
fd, tmp = tempfile.mkstemp(dir=directory, prefix=".opencode-json-", suffix=".tmp")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, config)
except Exception:
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
PY

# --- Verificación (sin imprimir la clave) ---
chmod 600 "$CONFIG"
python3 - "$CONFIG" <<'PY'
import json, sys
p = sys.argv[1]
d = json.load(open(p, encoding="utf-8"))
k = d.get("provider", {}).get("openrouter", {}).get("options", {}).get("apiKey", "")
if not isinstance(k, str) or len(k) < 20:
    print("ERROR: la clave no quedó guardada correctamente", file=sys.stderr)
    sys.exit(1)
print(f"OK: provider.openrouter.options.apiKey actualizada (longitud={len(k)})")
print(f"OK: JSON válido; permisos de {p}: 600")
PY

echo "Respaldo: $BAK (600)"

# --- Actualizar el .env del proyecto (si existe) sin imprimir la clave ---
if [ -n "$ENV_FILE" ] && [ -f "$ENV_FILE" ]; then
  cp -p "$ENV_FILE" "${ENV_FILE}.bak.${TS}"
  chmod 600 "${ENV_FILE}.bak.${TS}"
  KEY="$KEY" ENV_FILE="$ENV_FILE" python3 - <<'PY'
import os, tempfile

path = os.environ["ENV_FILE"]
key = os.environ["KEY"]
with open(path, "r", encoding="utf-8") as fh:
    lines = fh.read().splitlines(keepends=True)

found = False
out = []
for line in lines:
    stripped = line.lstrip()
    if not stripped.startswith("#") and stripped.startswith("OPENROUTER_API_KEY="):
        out.append(f"OPENROUTER_API_KEY={key}\n")
        found = True
    else:
        out.append(line)
if not found:
    if out and not out[-1].endswith("\n"):
        out[-1] += "\n"
    out.append(f"OPENROUTER_API_KEY={key}\n")

directory = os.path.dirname(os.path.abspath(path))
fd, tmp = tempfile.mkstemp(dir=directory, prefix=".env-", suffix=".tmp")
try:
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.writelines(out)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
except Exception:
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
PY
  chmod 600 "$ENV_FILE"
  KEY="$KEY" python3 - "$ENV_FILE" <<'PY'
import os, sys
path = sys.argv[1]
expected = os.environ["KEY"]
values = []
with open(path, encoding="utf-8") as fh:
    for line in fh:
        if line.startswith("OPENROUTER_API_KEY="):
            values.append(line.rstrip("\n").split("=", 1)[1])
if not values or values[-1] != expected or len(values[-1]) < 20:
    print("ERROR: OPENROUTER_API_KEY no quedó actualizada correctamente en .env", file=sys.stderr)
    sys.exit(1)
print(f"OK: OPENROUTER_API_KEY actualizada en {path} (longitud={len(values[-1])}, permisos=600)")
PY
  echo "Respaldo .env: ${ENV_FILE}.bak.${TS} (600; contiene la clave anterior)"
else
  echo "[INFO] No se actualizó .env (ausente o OPENROUTER_ENV_FILE vacío)."
fi

echo "Recuerda reiniciar OpenCode/bridge para que tome la nueva clave:"
echo "  pm2 restart openwebui-opencode-bridge"
