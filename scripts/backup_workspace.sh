#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Respaldo cifrado de db/redteam.db y evidence/ (soporta GPG y Age)
# Uso:
#   ./scripts/backup_workspace.sh                    # Cifrado simétrico GPG (AES-256)
#   ./scripts/backup_workspace.sh --method age       # Cifrado con passphrase en Age
#   ./scripts/backup_workspace.sh --method age --recipient age1...
#   ./scripts/backup_workspace.sh --method gpg --recipient tu@correo.com
# ==============================================================================

DB_PATH="${DB_PATH:-./db/redteam.db}"
EVIDENCE_DIR="${EVIDENCE_DIR:-./evidence}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
METHOD="gpg"
RECIPIENT=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --method)
            METHOD="$2"
            shift 2
            ;;
        --recipient)
            RECIPIENT="$2"
            shift 2
            ;;
        --out-dir)
            BACKUP_DIR="$2"
            shift 2
            ;;
        -h|--help)
            echo "Uso: $0 [--method gpg|age] [--recipient KEY_ID_O_PUBKEY] [--out-dir DIR]"
            exit 0
            ;;
        *)
            echo "[ERROR] Opción desconocida: $1" >&2
            exit 1
            ;;
    esac
done

if [[ "$METHOD" != "gpg" && "$METHOD" != "age" ]]; then
    echo "[ERROR] Método no soportado: ${METHOD}. Usa 'gpg' o 'age'." >&2
    exit 1
fi

if ! command -v "$METHOD" >/dev/null 2>&1; then
    echo "[ERROR] '${METHOD}' no está instalado. Instálalo con: sudo apt install ${METHOD}" >&2
    exit 1
fi

if [[ ! -f "$DB_PATH" ]]; then
    echo "[ERROR] No se encontró la base de datos en: ${DB_PATH}" >&2
    exit 1
fi

mkdir -p "$BACKUP_DIR"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# 1. Copia segura de SQLite (evita corrupción si hay escritura activa)
STAGE_DIR="${TMP_DIR}/redteam_backup_${TIMESTAMP}"
mkdir -p "${STAGE_DIR}/db"

if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$DB_PATH" ".backup '${STAGE_DIR}/db/redteam.db'"
else
    cp "$DB_PATH" "${STAGE_DIR}/db/redteam.db"
fi

# 2. Copiar evidencias si existen
if [[ -d "$EVIDENCE_DIR" ]]; then
    cp -a "$EVIDENCE_DIR" "${STAGE_DIR}/evidence"
fi

# 3. Comprimir en archivo temporal
ARCHIVE_TAR="${TMP_DIR}/redteam_backup_${TIMESTAMP}.tar.gz"
tar -czf "$ARCHIVE_TAR" -C "$TMP_DIR" "redteam_backup_${TIMESTAMP}"

# 4. Cifrar según el método elegido
if [[ "$METHOD" == "gpg" ]]; then
    OUT_FILE="${BACKUP_DIR}/redteam_backup_${TIMESTAMP}.tar.gz.gpg"
    if [[ -n "$RECIPIENT" ]]; then
        gpg --yes --encrypt --recipient "$RECIPIENT" --output "$OUT_FILE" "$ARCHIVE_TAR"
    else
        gpg --yes --symmetric --cipher-algo AES256 --output "$OUT_FILE" "$ARCHIVE_TAR"
    fi
else
    OUT_FILE="${BACKUP_DIR}/redteam_backup_${TIMESTAMP}.tar.gz.age"
    if [[ -n "$RECIPIENT" ]]; then
        age -r "$RECIPIENT" -o "$OUT_FILE" "$ARCHIVE_TAR"
    else
        age -p -o "$OUT_FILE" "$ARCHIVE_TAR"
    fi
fi

# 5. Generar checksum de integridad
sha256sum "$OUT_FILE" > "${OUT_FILE}.sha256"
chmod 600 "$OUT_FILE" "${OUT_FILE}.sha256"

echo "[OK] Respaldo cifrado creado: ${OUT_FILE}"
echo "[OK] Hash SHA-256 guardado en: ${OUT_FILE}.sha256"