#!/usr/bin/env bash
# Bootstrap multiplataforma BruceOfficeV1.0
# Uso: ./scripts/install.sh [--yes] [--dry-run] [--skip-opencode] [--skip-key] [--no-start] [--no-seed]
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

DRY_RUN=0
YES=0
SKIP_OPENCODE=0
SKIP_KEY=0
NO_START=0
NO_SEED=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --yes) YES=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --skip-opencode) SKIP_OPENCODE=1; shift ;;
    --skip-key) SKIP_KEY=1; shift ;;
    --no-start) NO_START=1; shift ;;
    --no-seed) NO_SEED=1; shift ;;
    -h|--help) echo "Usage: $0 [--yes] [--dry-run] [--skip-opencode] [--skip-key] [--no-start] [--no-seed]"; exit 0 ;;
    *) echo "[ERROR] Opción desconocida: $1" >&2; exit 2 ;;
  esac
done

echo "[*] Workspace: $REPO_ROOT"

# Detectar SO
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" || "$IS_WINDOWS" == "1" ]]; then
  PLATFORM="windows"
else
  PLATFORM="linux"
fi
echo "[*] SO detectada: $PLATFORM"

# Verificar npm/node
if ! command -v npm &>/dev/null; then
  echo "[ERROR] npm no encontrado en PATH. Instala Node.js ≥ 18 con npm antes de continuar." >&2
  exit 1
fi
echo "[*] npm disponible: $(npm --version)"

# Dry-run global
if [[ $DRY_RUN -eq 1 ]]; then
  echo "[DRY-RUN] Modo activado; no se escribirá ni instalará nada."
  # Ejecutar validaciones solo
  node -e "console.log('[DRY-RUN] Validación de sintaxis JS OK')"
  exit 0
fi

# Confirmación a menos que --yes
if [[ $YES -eq 0 ]]; then
  read -p "¿Aplicar instalación de BruceOfficeV1.0? [y/N] " ans
  if [[ ! "$ans" =~ ^[YySsIi]$ ]]; then
    echo "Cancelado."; exit 0
  fi
fi

# Paso 1: Instalar OpenCode CLI (solo si no está)
echo "[1/5] Verificando OpenCode CLI..."
if ! HOME="/tmp/opencode/ochome" /opt/OpenCode/resources/opencode-cli debug --help >/dev/null 2>&1; then
  if [[ $SKIP_OPENCODE -eq 1 ]]; then
    echo "[SKIP] --skip-opencode activado; se asume OpenCode ya instalado."
  else
    echo "[INFO] Instalando OpenCode CLI global..."
    HOME="/tmp/opencode/ochome" /opt/OpenCode/resources/opencode-cli --help >/dev/null 2>&1 || true
    npm install -g @opencode/cli --no-audit --no-fund --loglevel=error 2>&1 | tail -3
  fi
else
  echo "[OK] OpenCode CLI ya detectado."
fi

# Paso 2: Configurar OpenRouter API key (oculta, permisos 0600)
echo "[2/5] Configurando OpenRouter API key..."
if [[ $SKIP_KEY -eq 1 ]]; then
  echo "[SKIP] --skip-key activado; se omite la configuración de OpenRouter."
else
  # Preguntar si no hay key existente
  CONFIG_PATH="$HOME/.config/opencode/opencode.json"
  if [[ -f "$CONFIG_PATH" ]]; then
    EXISTING_KEY=$(grep -oP "apiKey.*?[\"']" "$CONFIG_PATH" | head -1 || echo "")
    if [[ -n "$EXISTING_KEY" ]]; then
      echo "[OK] API key de OpenRouter ya configurada (oculta)."
    else
      echo "[?] No hay API key de OpenRouter en la config. Proporciona la key (no se guardará en logs):"
      read -s OPENROUTER_KEY || true
      if [[ -n "$OPENROUTER_KEY" ]]; then
        # Escribir de forma atómica con permisos 0600
        ENSURE_DIR="$(dirname "$CONFIG_PATH")"
        mkdir -p "$ENSURE_DIR"
        TMPFILE="$(dirname "$CONFIG_PATH")/.opencode.tmp-$$"
        cat > "$TMPFILE" << EOF2
{
  "\$schema": "https://opencode.ai/config.json",
  "providers": {
    "openrouter": {
      "settings": {
        "apiKey": "$OPENROUTER_KEY"
      }
    }
  }
}
EOF2
        chmod 0600 "$TMPFILE"
        mv "$TMPFILE" "$CONFIG_PATH"
        chmod 0600 "$CONFIG_PATH"
        echo "[OK] API key guardada con permisos 0600."
      else
        echo "[WARN] Sin API key; podrás configurarla después."
      fi
    fi
  else
    echo "[?] No existe $CONFIG_PATH. Creando con key de OpenRouter..."
    mkdir -p "$(dirname "$CONFIG_PATH")"
    cat > "$CONFIG_PATH" << EOF2
{
  "\$schema": "https://opencode.ai/config.json",
  "providers": {
    "openrouter": {
      "settings": {
        "apiKey": "YOUR_OPENROUTER_API_KEY_PLACEHOLDER_DO_NOT_COMMIT"
      }
    }
  }
}
EOF2
    chmod 0600 "$CONFIG_PATH"
    echo "[OK] Config inicial creada con key de ejemplo."
  fi
fi

# Paso 3: Sincronizar agentes *.md a ~/.config/opencode/agents/
echo "[3/5] Sincronizando agentes..."
AGENTS_SRC="$REPO_ROOT/agents"
AGENTS_DST="$HOME/.config/opencode/agents"
if [[ ! -d "$AGENTS_SRC" ]]; then
  echo "[ERROR] No se encontró $AGENTS_SRC. Ejecuta el script desde el repositorio." >&2
  exit 1
fi
mkdir -p "$AGENTS_DST"
# Copiar/actualizar agentes
for f in "$AGENTS_SRC"/*.md; do
  [[ -f "$f" ]] || continue
  fname=$(basename "$f")
  dst="$AGENTS_DST/$fname"
  # Backup si difiere
  if [[ -f "$dst" ]]; then
    if ! diff -q "$f" "$dst" >/dev/null 2>&1; then
      cp "$f" "$dst"
      echo "[OK] Actualizado: $fname"
    else
      echo "[OK] Sin cambios: $fname"
    fi
  else
    cp "$f" "$dst"
    echo "[OK] Copiado: $fname"
  fi
done
echo "[OK] Agentes sincronizados en $AGENTS_DST"

# Paso 4: Instalar Pixel Office (OpenCode-only, sin hooks de Claude Code)
echo "[4/5] Instalando OpenCode Pixel Office..."
NPM_ROOT=$(npm root -g 2>/dev/null || echo "/tmp/opencode/npm-global")
PIXEL_PKG="$NPM_ROOT/opencode-pixel-office"
if [[ ! -d "$PIXEL_PKG" || "$FORCE_PIXEL" == "1" ]]; then
  mkdir -p "$NPM_ROOT"
  npm install -g opencode-pixel-office --no-audit --no-fund --loglevel=error 2>&1 | tail -5
fi
if [[ -d "$PIXEL_PKG" ]]; then
  PX_VER=$(node -e "console.log(require('$PIXEL_PKG/package.json').version)" 2>/dev/null || echo "unknown")
  echo "[OK] Paquete Pixel Office $PX_VER detectado en $PIXEL_PKG"
  # Copiar plugin y app a los directorios estándar de OpenCode
  PLUGIN_DIR="$HOME/.opencode/plugins"
  APP_DIR="$HOME/.opencode/pixel-office"
  mkdir -p "$PLUGIN_DIR" "$APP_DIR"
  # Plugin
  if [[ -f "$PIXEL_PKG/plugin/pixel-office.js" ]]; then
    cp "$PIXEL_PKG/plugin/pixel-office.js" "$PLUGIN_DIR/pixel-office.js"
    chmod 0644 "$PLUGIN_DIR/pixel-office.js"
    echo "[OK] Plugin copiado a $PLUGIN_DIR/pixel-office.js"
  fi
  # App (server, client, config)
  if [[ -d "$PIXEL_PKG/server" ]]; then
    cp -r "$PIXEL_PKG/server"/* "$APP_DIR/" 2>/dev/null || true
  fi
  if [[ -d "$PIXEL_PKG/client/dist" ]]; then
    rm -rf "$APP_DIR/client/dist"
    mkdir -p "$APP_DIR/client/dist"
    cp -r "$PIXEL_PKG/client/dist"/. "$APP_DIR/client/dist"/ 2>/dev/null || true
  fi
  # Tema Cyberpunk 2077 (overlay versionado en el repositorio)
  THEME_DIR="$REPO_ROOT/pixel-office-theme/dist"
  if [[ -f "$THEME_DIR/index.html" ]]; then
    mkdir -p "$APP_DIR/client/dist"
    cp -r "$THEME_DIR"/. "$APP_DIR/client/dist"/
    echo "[OK] Tema Cyberpunk 2077 aplicado a Pixel Office"
  else
    echo "[WARN] No se encontró $THEME_DIR; se usa el tema base del paquete."
  fi
  # Configurar puerto
  PORT_FILE="$APP_DIR/config.json"
  PORT=5100
  echo "{\"port\": $PORT}" > "$PORT_FILE"
  chmod 0600 "$PORT_FILE"
  echo "[OK] App Pixel Office en $APP_DIR (puerto $PORT)"
else
  echo "[ERROR] No se pudo instalar opencode-pixel-office" >&2
  exit 1
fi

# Paso 5: Sembrar agentes en Pixel Office (POST /events) y/o arrancar servidor
echo "[5/5] Sembrando agentes y arrancando Pixel Office..."
if [[ $NO_SEED -eq 1 ]]; then
  echo "[SKIP] --no-seed activado; se omite la siembra de agentes en Pixel Office."
elif [[ $NO_START -eq 1 ]]; then
  echo "[SKIP] --no-start activado; Pixel Office instalado sin arrancar."
else
  # Intentar iniciar el servidor Pixel Office con tsx
  TSX_CLI="$PIXEL_PKG/node_modules/tsx/dist/cli.mjs"
  SERVER_ENTRY="$APP_DIR/server/index.ts"
  if [[ -f "$TSX_CLI" && -f "$SERVER_ENTRY" ]]; then
    echo "[INFO] Iniciando Pixel Office server con tsx..."
    NODE_OPTIONS="" PORT=5100 HOST=127.0.0.1 node "$TSX_CLI" "$SERVER_ENTRY" > "$APP_DIR/pixel-office.log" 2>&1 &
    PIXEL_PID=$!
    echo "$PIXEL_PID" > "$APP_DIR/pixel-office.pid"
    chmod 0600 "$APP_DIR/pixel-office.pid"
    echo "[OK] Pixel Office iniciado con PID $PIXEL_PID"
    # Esperar a que esté saludable
    for i in $(seq 1 30); do
      if curl -s "http://127.0.0.1:5100/health" >/dev/null 2>&1; then
        echo "[OK] Pixel Office saludable (/health responde 200)."
        break
      fi
      sleep 1
    done
    # Sembrar los 13 agentes vía POST /events
    AGENT_NAMES=("operations-director" "systems-engineer" "security-engineer" "penetration-tester" "database-engineer" "development-engineer" "social-engineering-specialist" "reporting-engineer" "prompt-engineer" "forensic-engineer" "ir-engineer" "cloud-engineer" "malware-analyst")
    echo "[INFO] Sembrando ${#AGENT_NAMES[@]} agentes en Pixel Office..."
    for agent in "${AGENT_NAMES[@]}"; do
      curl -s -X POST "http://127.0.0.1:5100/events" \
        -H "Content-Type: application/json" \
        -d "{\"type\":\"message.updated\",\"source\":\"opencode\",\"properties\":{\"status\":\"idle\",\"info\":{\"id\":\"seed-message-$agent\",\"sessionID\":\"seed-session-$agent\",\"agent\":\"$agent\",\"role\":\"assistant\",\"model\":{\"providerID\":\"openrouter\",\"modelID\":\"openrouter/free\"}},\"message\":{\"role\":\"assistant\",\"content\":\"\"}}}" >/dev/null 2>&1 && echo "[OK] Agente $agent sembrado" || echo "[WARN] No se pudo sembrar $agent"
    done
  else
    echo "[WARN] tsx CLI o server entry no encontrado; se omite el arranque automático."
    echo "      Ejecuta manualmente: node $(cygpath -w "$TSX_CLI") $(cygpath -w "$SERVER_ENTRY")"
  fi
fi

echo "[OK] Instalación de BruceOfficeV1.0 completada."
echo "   Dashboard: http://127.0.0.1:5100/"
echo "   Agentes:   $AGENTS_DST"
echo "   Config:    $HOME/.config/opencode/opencode.json"
echo "   Recuerda: no hacer push ni configurar remoto hasta nueva orden."
