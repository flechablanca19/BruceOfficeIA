#!/usr/bin/env python3
"""Utilidades comunes de BruceOfficeV1.0.

Centraliza conexión SQLite, hashing, canonicalización JSON, verificación de
alcance contra la tabla `assets` y redacción de secretos. Todas las herramientas
del flujo (check_scope, authorize, run_evidence, generate_report, validate_report,
verify_evidence, osint_collect) importan este módulo para evitar lógica duplicada.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "db" / "redteam.db"


# ---------------------------------------------------------------------------
# Fechas / hashing / JSON
# ---------------------------------------------------------------------------
def utc_now() -> datetime:
    """Devuelve la fecha/hora actual en UTC (timezone-aware)."""
    return datetime.now(timezone.utc)


def iso_utc(dt: datetime | None = None) -> str:
    """Formatea una fecha como ISO-8601 UTC con sufijo ``Z``."""
    dt = dt or utc_now()
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: str) -> datetime:
    """Parsea una fecha ISO-8601 (con ``Z`` o offset) a ``datetime`` UTC."""
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def sha256_bytes(data: bytes) -> str:
    """Calcula el SHA-256 hexadecimal de un bloque de bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str, chunk_size: int = 65536) -> str:
    """Calcula el SHA-256 hexadecimal de un archivo por bloques."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj: object) -> str:
    """Serializa a JSON canónico (claves ordenadas, sin espacios, UTF-8)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write_private(path: Path | str, content: str | bytes) -> Path:
    """Escribe un archivo con permisos 0600 (crea directorios con 0700)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p.parent, 0o700)
    except OSError:
        pass
    if isinstance(content, str):
        p.write_text(content, encoding="utf-8")
    else:
        p.write_bytes(content)
    os.chmod(p, 0o600)
    return p


# ---------------------------------------------------------------------------
# SQLite
# ---------------------------------------------------------------------------
def connect_db(db_path: Path | str | None = None, readonly: bool = False) -> sqlite3.Connection:
    """Abre la base SQLite con ``foreign_keys`` activado y filas tipo ``Row``."""
    path = Path(db_path) if db_path else DEFAULT_DB
    if not path.is_file():
        raise FileNotFoundError(f"No existe la base de datos: {path}")
    if readonly:
        uri = f"file:{quote(str(path.resolve()))}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
    else:
        conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_engagement(conn: sqlite3.Connection, code: str) -> sqlite3.Row:
    """Devuelve la fila del engagement por código o lanza ``ValueError``."""
    row = conn.execute("SELECT * FROM engagements WHERE code = ?", (code,)).fetchone()
    if not row:
        raise ValueError(f"No existe el engagement '{code}'")
    return row


# ---------------------------------------------------------------------------
# Alcance
# ---------------------------------------------------------------------------
_PORT_RE = re.compile(r"^(\[[0-9a-fA-F:]+\]|[^:]+):(\d{1,5})$")


def extract_host(value: str) -> str:
    """Extrae host normalizado (minúsculas) de una URL, IP, host:puerto o dominio."""
    raw = (value or "").strip()
    if not raw:
        return ""
    if "://" in raw:
        return (urlparse(raw).hostname or "").lower().rstrip(".")
    host = raw
    m = _PORT_RE.match(raw)
    if m:
        host = m.group(1).strip("[]")
    return host.lower().rstrip(".")


def target_matches_asset(target: str, identifier: str, asset_type: str) -> bool:
    """True si `target` cae dentro del activo declarado.

    - IP exacta o dentro de un CIDR declarado como activo (`asset_type` ip/network/host/other).
    - Dominio: coincidencia exacta o subdominio del dominio declarado.
    - URL: se compara el host.
    Deny-by-default: cualquier formato no reconocido devuelve False.
    """
    t = (target or "").strip()
    ident = (identifier or "").strip()
    if not t or not ident:
        return False

    # 1) IP literal
    try:
        ip = ipaddress.ip_address(t.strip("[]"))
        try:
            net = ipaddress.ip_network(ident, strict=False)
            return ip.version == net.version and ip in net
        except ValueError:
            pass
        return str(ip) == ident
    except ValueError:
        pass

    # 2) Host / URL / dominio
    host = extract_host(t)
    ident_host = extract_host(ident)
    if not host or not ident_host:
        return False
    if host == ident_host:
        return True
    if asset_type == "domain" and host.endswith("." + ident_host):
        return True
    return False


def find_scope_matches(conn: sqlite3.Connection, engagement_id: int, target: str) -> list[sqlite3.Row]:
    """Activos del engagement que cubren ``target``, del más específico al más general."""
    rows = conn.execute(
        "SELECT id, identifier, asset_type, os_or_stack FROM assets WHERE engagement_id = ? ORDER BY id",
        (engagement_id,),
    ).fetchall()
    matches = [r for r in rows if target_matches_asset(target, r["identifier"], r["asset_type"])]

    def _specificity(row: sqlite3.Row) -> tuple[int, int]:
        ident = (row["identifier"] or "").strip()
        target_s = (target or "").strip()
        # 0 = coincidencia exacta (IP/host/URL), 1 = CIDR o subdominio
        exact = ident == target_s or extract_host(ident) == extract_host(target_s)
        return (0 if exact else 1, int(row["id"]))

    return sorted(matches, key=_specificity)


def check_scope(conn: sqlite3.Connection, engagement_code: str, target: str) -> dict:
    """Verifica un objetivo contra los activos autorizados del engagement."""
    eng = get_engagement(conn, engagement_code)
    matches = find_scope_matches(conn, eng["id"], target)
    return {
        "allowed": bool(matches),
        "engagement_id": eng["id"],
        "engagement_code": eng["code"],
        "target": target,
        "matches": [dict(m) for m in matches],
        "reason": "ok" if matches else "target_out_of_scope",
    }


# ---------------------------------------------------------------------------
# Redacción de secretos
# ---------------------------------------------------------------------------
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("openrouter_key", re.compile(r"sk-or-[A-Za-z0-9_-]{16,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{20,}=*")),
]


def redact_secrets(text: str) -> str:
    out = text or ""
    for _name, pat in SECRET_PATTERNS:
        out = pat.sub("<REDACTED>", out)
    return out


INTERNAL_PATH_SANITIZE_RE = re.compile(
    r"(?P<path>/(?:home/kali|home/soporte|root|etc/mcp-kali)(?:/[^\s`'\")\]]*)?)"
)


def sanitize_internal_paths(text: str) -> tuple[str, int]:
    """Redacta rutas internas de estación de trabajo en un texto de informe."""
    count = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "<ruta-interna-redactada>"

    return INTERNAL_PATH_SANITIZE_RE.sub(_repl, text or ""), count


def find_secret_hits(text: str) -> list[tuple[str, str]]:
    """Devuelve ``(patrón, vista_parcial)`` por cada posible secreto encontrado."""
    hits: list[tuple[str, str]] = []
    for name, pat in SECRET_PATTERNS:
        for m in pat.finditer(text or ""):
            hits.append((name, m.group(0)[:12] + "…"))
    return hits


# ---------------------------------------------------------------------------
# Utilidades de consola
# ---------------------------------------------------------------------------
def emit_json(obj: object) -> None:
    """Imprime ``obj`` como JSON legible ordenado por claves en stdout."""
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))
