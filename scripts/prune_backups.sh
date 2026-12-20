#!/usr/bin/env bash
# Política de retención de respaldos y backfill de hashes faltantes.
# POR DEFECTO CONSERVA SOLO EL RESPALDO MÁS RECIENTE (política 2026-12-19).
# Por defecto es DRY-RUN: muestra qué haría sin borrar nada.
#
# Uso:
#   ./scripts/prune_backups.sh --hash-missing          # genera .sha256 faltantes (seguro)
#   ./scripts/prune_backups.sh                         # dry-run: conserva solo el último
#   ./scripts/prune_backups.sh --apply                 # aplica la política (conserva 1)
#   ./scripts/prune_backups.sh --keep N [--apply]      # sobrescribe retención (N >= 1)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KEEP="${BACKUP_KEEP:-1}"
APPLY=0
HASH_MISSING=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --keep) KEEP="${2:?falta número}"; shift 2 ;;
    --apply) APPLY=1; shift ;;
    --hash-missing) HASH_MISSING=1; shift ;;
    -h|--help) echo "Uso: $0 [--keep N] [--apply] [--hash-missing] (por defecto --keep 1)"; exit 0 ;;
    *) echo "[ERROR] Opción desconocida: $1" >&2; exit 2 ;;
  esac
done

if ! [[ "$KEEP" =~ ^[0-9]+$ ]] || [[ "$KEEP" -lt 1 ]]; then
  echo "[ERROR] --keep debe ser un entero >= 1" >&2
  exit 2
fi

cd "$ROOT"

if [[ "$HASH_MISSING" -eq 1 ]]; then
  for f in db/*.bak db/*.bak.*; do
    [[ -e "$f" ]] || continue
    [[ "$f" == *.sha256 ]] && continue
    if [[ ! -f "${f}.sha256" ]]; then
      sha256sum "$f" > "${f}.sha256"
      chmod 600 "${f}.sha256"
      echo "[OK] hash generado: ${f}.sha256"
    fi
  done
fi

# Candidatos: respaldos .bak (sin su .sha256) y archivos en backups/
mapfile -t CANDIDATES < <(
  {
    find db -maxdepth 1 -type f -name '*.bak' -print 2>/dev/null
    find backups -maxdepth 1 -type f \( -name '*.gpg' -o -name '*.age' \) -print 2>/dev/null
  } | xargs -r ls -1t 2>/dev/null
)

count=${#CANDIDATES[@]}
echo "Respaldos encontrados: ${count} | retención: ${KEEP} más recientes"
if [[ "$count" -le "$KEEP" ]]; then
  echo "[OK] No hay respaldos que excedan la retención."
  exit 0
fi

for ((i=KEEP; i<count; i++)); do
  f="${CANDIDATES[$i]}"
  if [[ "$APPLY" -eq 1 ]]; then
    rm -f -- "$f" "${f}.sha256"
    echo "[DELETED] $f"
  else
    echo "[DRY-RUN] se eliminaría: $f"
  fi
done

if [[ "$APPLY" -eq 0 ]]; then
  echo "[INFO] Ejecutar con --apply para borrar los respaldos listados."
fi
