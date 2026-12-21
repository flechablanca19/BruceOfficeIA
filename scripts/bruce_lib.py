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
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "db" / "redteam.db"


# ---------------------------------------------------------------------------
# Fechas / hashing / JSON
# ---------------------------------------------------------------------------
def utc_now() -> datetime:
    """Devuelve la fecha/hora actual en UTC (timezone-aware)."""
    return datetime.now(UTC)


def iso_utc(dt: datetime | None = None) -> str:
    """Formatea una fecha como ISO-8601 UTC con sufijo ``Z``."""
    dt = dt or utc_now()
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(value: str) -> datetime:
    """Parsea una fecha ISO-8601 (con ``Z`` o offset) a ``datetime`` UTC."""
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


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


@lru_cache(maxsize=512)
def _ip_address(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Parsea una IP literal (cacheado para evitar repeticiones en barridos de alcance)."""
    try:
        return ipaddress.ip_address(value.strip("[]"))
    except ValueError:
        return None


@lru_cache(maxsize=512)
def _ip_network(value: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    """Parsea un CIDR/IP como red (cacheado)."""
    try:
        return ipaddress.ip_network(value, strict=False)
    except ValueError:
        return None


@lru_cache(maxsize=512)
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
    ip = _ip_address(t)
    if ip is not None:
        net = _ip_network(ident)
        if net is not None:
            return ip.version == net.version and ip in net
        return str(ip) == ident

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


def _sort_matches(matches: list[sqlite3.Row], target: str) -> list[sqlite3.Row]:
    """Ordena coincidencias de la más específica (exacta) a la más general (CIDR/subdominio)."""
    ident_target = (target or "").strip()
    host_target = extract_host(target or "")

    def _specificity(row: sqlite3.Row) -> tuple[int, int]:
        ident = (row["identifier"] or "").strip()
        exact = ident == ident_target or extract_host(ident) == host_target
        return (0 if exact else 1, int(row["id"]))

    return sorted(matches, key=_specificity)


def find_scope_matches(
    conn: sqlite3.Connection, engagement_id: int, target: str
) -> list[sqlite3.Row]:
    """Activos del engagement que cubren ``target``, del más específico al más general."""
    rows = conn.execute(
        "SELECT id, identifier, asset_type, os_or_stack FROM assets WHERE engagement_id = ? ORDER BY id",
        (engagement_id,),
    ).fetchall()
    matches = [r for r in rows if target_matches_asset(target, r["identifier"], r["asset_type"])]
    return _sort_matches(matches, target)


def _scope_result(eng: sqlite3.Row, target: str, matches: list[sqlite3.Row]) -> dict:
    """Construye el resultado normalizado de una comprobación de alcance."""
    return {
        "allowed": bool(matches),
        "engagement_id": eng["id"],
        "engagement_code": eng["code"],
        "target": target,
        "matches": [dict(m) for m in matches],
        "reason": "ok" if matches else "target_out_of_scope",
    }


def check_scope(conn: sqlite3.Connection, engagement_code: str, target: str) -> dict:
    """Verifica un objetivo contra los activos autorizados del engagement."""
    eng = get_engagement(conn, engagement_code)
    matches = find_scope_matches(conn, eng["id"], target)
    return _scope_result(eng, target, matches)


def check_scope_many(conn: sqlite3.Connection, engagement_code: str, targets: list[str]) -> dict:
    """Verifica varios objetivos reutilizando una sola lectura de activos y engagement."""
    eng = get_engagement(conn, engagement_code)
    asset_rows = conn.execute(
        "SELECT id, identifier, asset_type, os_or_stack FROM assets WHERE engagement_id = ? ORDER BY id",
        (eng["id"],),
    ).fetchall()
    results = []
    for target in targets:
        matches = [
            r
            for r in asset_rows
            if target_matches_asset(target, r["identifier"], r["asset_type"])
        ]
        results.append(_scope_result(eng, target, _sort_matches(matches, target)))
    return {
        "engagement_code": eng["code"],
        "engagement_id": eng["id"],
        "all_allowed": all(r["allowed"] for r in results) if results else False,
        "results": results,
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
    r"(?P<path>/(?:home/[A-Za-z0-9._-]+|Users/[A-Za-z0-9._-]+|root|etc/mcp-kali)"
    r"(?:/[^\s`'\")\]]*)?)"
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
def emit_json(obj: object, compact: bool | None = None) -> None:
    """Imprime ``obj`` como JSON ordenado por claves en stdout.

    Con ``compact=True`` (o la variable de entorno ``BRUCE_JSON_COMPACT=1``) se
    emite una sola línea sin espacios: reduce tokens al consumir la salida desde
    agentes sin perder validez JSON.
    """
    if compact is None:
        compact = os.getenv("BRUCE_JSON_COMPACT", "").strip().lower() in {"1", "true", "yes", "on"}
    if compact:
        print(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    else:
        print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))
