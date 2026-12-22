#!/usr/bin/env python3
"""Recolector OSINT PASIVO con registro de procedencia.

Solo consulta servicios de terceros (no envía tráfico al activo objetivo):
  - rdap              : RDAP (rdap.org)
  - ripestat          : Prefix overview (stat.ripe.net)
  - shodan-internetdb : Shodan InternetDB (sin API key)
  - reverse-dns       : PTR vía DNS
  - crt-sh            : Certificados (solo dominios)
  - wayback           : URLs históricas archivadas (Wayback CDX; solo dominios)

Guarda el JSON crudo en `evidence/<ENG>/osint/` con SHA-256 (con tope
`--max-raw-bytes`) y registra la fuente en `osint_sources` y afirmaciones NO
verificadas en `osint_findings`.

Uso:
  python3 scripts/osint_collect.py --code ENG-2026-002 --asset-id 3 --dry-run
  python3 scripts/osint_collect.py --code ENG-2026-002 --asset-id 3 \
      --sources rdap,ripestat,shodan-internetdb,reverse-dns --workers 3 --compact
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import socket
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    REPO_ROOT,
    connect_db,
    emit_json,
    extract_host,
    get_engagement,
    iso_utc,
    sha256_bytes,
    sha256_file,
    utc_now,
    write_private,
)

USER_AGENT = "BruceOffice-OSINT/1.0 (passive authorized security audit)"
DEFAULT_SOURCES = ["rdap", "ripestat", "shodan-internetdb", "reverse-dns", "wayback"]
DEFAULT_MAX_RAW_BYTES = 524288  # 512 KiB por respuesta cruda

# Rutas frecuentes que aumentan la superficie de ingeniería social (solo indicio).
SENSITIVE_PATH_HINTS = (
    "admin",
    "login",
    "backup",
    "config",
    ".env",
    "password",
    "secret",
    "internal",
    "private",
    "vpn",
    "portal",
)


def _fetch_json(url: str, timeout: int) -> tuple[object, int]:
    """Realiza un GET y devuelve ``(json, http_status)``."""
    resp = requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp.json(), resp.status_code


def collect_rdap(identifier: str, timeout: int) -> dict:
    """Consulta RDAP (rdap.org) y extrae la procedencia del rango/IP."""
    url = f"https://rdap.org/ip/{quote(identifier)}"
    data, status = _fetch_json(url, timeout)
    claims = []
    handle = data.get("handle") if isinstance(data, dict) else None
    name = data.get("name") if isinstance(data, dict) else None
    country = data.get("country") if isinstance(data, dict) else None
    if handle or name:
        claims.append(
            {
                "category": "registro",
                "claim": "Registro RDAP del rango/IP",
                "value": " | ".join(v for v in (handle, name, country) if v),
                "confidence": "high",
            }
        )
    return {
        "url": url,
        "query": identifier,
        "payload": data,
        "http_status": status,
        "claims": claims,
    }


def collect_ripestat(identifier: str, timeout: int) -> dict:
    """Consulta RIPEstat (prefix-overview) y resume prefijos/ASN anunciados."""
    url = f"https://stat.ripe.net/data/prefix-overview/data.json?resource={quote(identifier)}"
    data, status = _fetch_json(url, timeout)
    claims = []
    prefixes = []
    if isinstance(data, dict):
        try:
            for p in data.get("data", {}).get("prefixes", []) or []:
                prefix = p.get("prefix")
                asns = ",".join(str(a.get("asn")) for a in (p.get("asns") or []) if a.get("asn"))
                if prefix:
                    prefixes.append(f"{prefix} (AS{asns})" if asns else prefix)
        except (AttributeError, TypeError):
            pass
    if prefixes:
        claims.append(
            {
                "category": "enrutamiento",
                "claim": "Prefijos anunciados hacia el origen",
                "value": "; ".join(prefixes),
                "confidence": "high",
            }
        )
    return {
        "url": url,
        "query": identifier,
        "payload": data,
        "http_status": status,
        "claims": claims,
    }


def collect_shodan_internetdb(identifier: str, timeout: int) -> dict:
    """Consulta Shodan InternetDB (sin API key) y resume puertos/CPE/CVE/hostnames."""
    url = f"https://internetdb.shodan.io/{quote(identifier)}"
    data, status = _fetch_json(url, timeout)
    claims = []
    if isinstance(data, dict):
        ports = data.get("ports") or []
        cpes = data.get("cpes") or []
        vulns = data.get("vulns") or []
        hostnames = data.get("hostnames") or []
        if ports:
            claims.append(
                {
                    "category": "puertos_reportados",
                    "claim": "Puertos reportados por Shodan InternetDB (no verificado)",
                    "value": ", ".join(str(p) for p in ports),
                    "confidence": "medium",
                }
            )
        if cpes:
            claims.append(
                {
                    "category": "cpes",
                    "claim": "CPEs detectados por Shodan InternetDB (no verificado)",
                    "value": "; ".join(str(c) for c in cpes[:30]),
                    "confidence": "low",
                }
            )
        if vulns:
            claims.append(
                {
                    "category": "cves_reportados",
                    "claim": "CVE reportados por Shodan InternetDB (no verificado)",
                    "value": f"{len(vulns)} referencias (ver crudo)",
                    "confidence": "low",
                }
            )
        if hostnames:
            claims.append(
                {
                    "category": "dns",
                    "claim": "Hostnames reportados por Shodan InternetDB (no verificado)",
                    "value": ", ".join(hostnames[:20]),
                    "confidence": "medium",
                }
            )
    return {
        "url": url,
        "query": identifier,
        "payload": data,
        "http_status": status,
        "claims": claims,
    }


def collect_reverse_dns(identifier: str, _timeout: int) -> dict:
    """Resuelve el PTR (DNS inverso) del identificador."""
    claims = []
    try:
        hostname, aliases, _addrs = socket.gethostbyaddr(identifier)
        ptr = hostname
        value = hostname + (f" | aliases: {', '.join(aliases)}" if aliases else "")
    except (socket.herror, socket.gaierror, OSError) as exc:
        ptr = None
        value = f"sin PTR ({exc.__class__.__name__})"
    claims.append(
        {
            "category": "dns",
            "claim": "Registro PTR (DNS inverso)",
            "value": value,
            "confidence": "medium",
        }
    )
    data = {"ptr": ptr, "value": value}
    return {
        "url": "dns://reverse",
        "query": identifier,
        "payload": data,
        "http_status": None,
        "claims": claims,
    }


def collect_crt_sh(identifier: str, timeout: int) -> dict:
    """Consulta crt.sh y resume los nombres presentes en certificados públicos."""
    url = f"https://crt.sh/?q=%25.{quote(identifier)}&output=json"
    data, status = _fetch_json(url, timeout)
    claims = []
    if isinstance(data, list):
        names = sorted(
            {
                entry.get("name_value", "")
                for entry in data
                if isinstance(entry, dict) and entry.get("name_value")
            }
        )
        claims.append(
            {
                "category": "certificados",
                "claim": "Nombres en certificados públicos (crt.sh)",
                "value": f"{len(data)} certificado(s); nombres: {', '.join(names)[:800]}",
                "confidence": "medium",
            }
        )
    return {
        "url": url,
        "query": identifier,
        "payload": data,
        "http_status": status,
        "claims": claims,
    }


def collect_wayback(identifier: str, timeout: int) -> dict:
    """Consulta Wayback CDX y resume URLs históricas y rutas potencialmente sensibles."""
    url = (
        "https://web.archive.org/cdx/search/cdx"
        f"?url={quote(identifier)}&matchType=domain&output=json"
        "&fl=original,timestamp,statuscode&collapse=urlkey&limit=200"
        "&filter=statuscode:200"
    )
    data, status = _fetch_json(url, timeout)
    claims = []
    urls: list[str] = []
    if isinstance(data, list) and len(data) > 1:
        for row in data[1:]:
            if isinstance(row, list) and row and str(row[0]).strip():
                urls.append(str(row[0]).strip())
        urls = sorted(set(urls))
        if urls:
            claims.append(
                {
                    "category": "exposicion_web",
                    "claim": "URLs históricas archivadas (Wayback CDX, no verificado)",
                    "value": f"{len(urls)} URL(s); {', '.join(urls[:15])[:800]}",
                    "confidence": "medium",
                }
            )
        sensitive = [u for u in urls if any(hint in u.lower() for hint in SENSITIVE_PATH_HINTS)]
        if sensitive:
            claims.append(
                {
                    "category": "rutas_expuestas",
                    "claim": "Rutas potencialmente sensibles en archivo histórico (indicio)",
                    "value": f"{len(sensitive)} URL(s); {', '.join(sensitive[:10])[:600]}",
                    "confidence": "low",
                }
            )
    return {
        "url": url,
        "query": identifier,
        "payload": data,
        "http_status": status,
        "claims": claims,
    }


COLLECTORS: dict[str, Callable[[str, int], dict]] = {
    "rdap": collect_rdap,
    "ripestat": collect_ripestat,
    "shodan-internetdb": collect_shodan_internetdb,
    "reverse-dns": collect_reverse_dns,
    "crt-sh": collect_crt_sh,
    "wayback": collect_wayback,
}

# Descripción legible para `--dry-run`; única fuente de verdad de las consultas planificadas.
PLANNED_REQUESTS: dict[str, Callable[[str], str]] = {
    "rdap": lambda i: f"rdap: https://rdap.org/ip/{quote(i)}",
    "ripestat": lambda i: (
        f"ripestat: https://stat.ripe.net/data/prefix-overview/data.json?resource={quote(i)}"
    ),
    "shodan-internetdb": lambda i: f"shodan-internetdb: https://internetdb.shodan.io/{quote(i)}",
    "reverse-dns": lambda i: f"reverse-dns: PTR de {i}",
    "crt-sh": lambda i: f"crt-sh: https://crt.sh/?q=%25.{quote(i)}&output=json",
    "wayback": lambda i: f"wayback: https://web.archive.org/cdx/search/cdx?url={quote(i)}",
}


def _serialize_payload(payload: object, max_bytes: int) -> str:
    """Serializa el payload crudo respetando ``max_bytes`` (si excede, guarda resumen)."""
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    raw = text.encode("utf-8")
    if max_bytes <= 0 or len(raw) <= max_bytes:
        return text
    preview_limit = min(2048, max(0, max_bytes // 2))
    wrapper = {
        "truncated": True,
        "original_bytes": len(raw),
        "original_sha256": sha256_bytes(raw),
        "note": "Payload original excede --max-raw-bytes; consultar la fuente para el completo.",
        "preview": text[:preview_limit],
    }
    return json.dumps(wrapper, ensure_ascii=False, indent=2, sort_keys=True)


def _safe_collect(
    name: str, identifier: str, timeout: int
) -> tuple[dict | None, Exception | None]:
    """Ejecuta un colector capturando errores esperables (para uso secuencial o en pool)."""
    try:
        return COLLECTORS[name](identifier, timeout), None
    except (requests.RequestException, ValueError) as exc:
        return None, exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Recolector OSINT pasivo con procedencia.")
    parser.add_argument("--code", required=True)
    parser.add_argument("--asset-id", type=int, required=True)
    parser.add_argument("--sources", default=",".join(DEFAULT_SOURCES))
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--out-root", default=str(REPO_ROOT / "evidence"))
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--delay", type=float, default=1.0, help="Pausa entre consultas (segundos)")
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Consultas concurrentes (con >1 ignora --delay); por defecto 1",
    )
    parser.add_argument(
        "--max-raw-bytes",
        type=int,
        default=DEFAULT_MAX_RAW_BYTES,
        help="Tope de tamaño del JSON crudo guardado (por defecto 512 KiB)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Mostrar consultas sin ejecutarlas")
    parser.add_argument(
        "--compact", action="store_true", help="JSON compacto en una línea (menos tokens)"
    )
    args = parser.parse_args()

    if args.workers < 1:
        raise SystemExit("[ERROR] --workers debe ser >= 1")

    source_names = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = [s for s in source_names if s not in COLLECTORS]
    if unknown:
        raise SystemExit(
            f"[ERROR] Fuentes desconocidas: {', '.join(unknown)}. Válidas: {', '.join(COLLECTORS)}"
        )

    conn_r = connect_db(args.db, readonly=True)
    try:
        eng = get_engagement(conn_r, args.code)
        asset = conn_r.execute(
            "SELECT * FROM assets WHERE id = ? AND engagement_id = ?", (args.asset_id, eng["id"])
        ).fetchone()
    finally:
        conn_r.close()
    if not asset:
        raise SystemExit(f"[ERROR] El activo #{args.asset_id} no pertenece a {args.code}")

    identifier = asset["identifier"]
    try:
        ipaddress.ip_address(identifier)
        is_ip = True
    except ValueError:
        is_ip = False
        # Normaliza activos webapp/URL al hostname para consultar fuentes pasivas.
        identifier = extract_host(identifier) or identifier

    selected = list(source_names)
    if not is_ip:
        selected = [s for s in selected if s != "shodan-internetdb"]
        if "crt-sh" not in selected:
            selected.append("crt-sh")
    else:
        selected = [s for s in selected if s not in ("crt-sh", "wayback")]

    if args.dry_run:
        planned = [PLANNED_REQUESTS[name](identifier) for name in selected]
        emit_json(
            {
                "dry_run": True,
                "engagement": eng["code"],
                "asset": identifier,
                "planned_requests": planned,
            },
            compact=args.compact or None,
        )
        print("[DRY-RUN] No se realizaron consultas ni escrituras.")
        return

    out_dir = Path(args.out_root) / eng["code"] / "osint"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []

    # Fase 1: consultas (secuenciales con pausa, o en paralelo con --workers).
    outcomes: list[tuple[dict | None, Exception | None]] = []
    if args.workers > 1:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            outcomes = list(
                pool.map(lambda name: _safe_collect(name, identifier, args.timeout), selected)
            )
    else:
        for idx, name in enumerate(selected):
            if idx > 0 and args.delay > 0:
                time.sleep(args.delay)
            outcomes.append(_safe_collect(name, identifier, args.timeout))

    # Fase 2: persistencia secuencial (SQLite y disco) preservando el orden de fuentes.
    conn = connect_db(args.db, readonly=False)
    try:
        for name, (outcome, exc) in zip(selected, outcomes, strict=True):
            ts = utc_now()
            retrieved_at = iso_utc(ts)
            if exc is not None or outcome is None:
                source_url = getattr(exc, "request", None)
                source_url = getattr(source_url, "url", None)
                exc_name = exc.__class__.__name__ if exc is not None else "UnknownError"
                conn.execute(
                    """
                    INSERT INTO osint_sources (
                        engagement_id, asset_id, source_name, source_url, query, source_type,
                        retrieved_at, confidence, notes
                    ) VALUES (?, ?, ?, ?, ?, 'passive', ?, 'low', ?)
                    """,
                    (
                        eng["id"],
                        asset["id"],
                        name,
                        source_url,
                        identifier,
                        retrieved_at,
                        f"error: {exc_name}",
                    ),
                )
                conn.commit()
                results.append({"source": name, "status": "error", "error": exc_name})
                continue

            raw_ts = ts.strftime("%Y%m%dT%H%M%SZ")
            raw_path = (
                out_dir / f"{name}_{identifier.replace('/', '_').replace(':', '_')}_{raw_ts}.json"
            )
            raw_text = _serialize_payload(outcome["payload"], args.max_raw_bytes)
            write_private(raw_path, raw_text)
            raw_sha = sha256_file(raw_path)
            try:
                rel_raw = str(raw_path.resolve().relative_to(REPO_ROOT.resolve()))
            except ValueError:
                rel_raw = str(raw_path.resolve())

            cur = conn.execute(
                """
                INSERT INTO osint_sources (
                    engagement_id, asset_id, source_name, source_url, query, source_type,
                    retrieved_at, raw_file_path, raw_sha256, confidence, notes
                ) VALUES (?, ?, ?, ?, ?, 'passive', ?, ?, ?, 'medium', ?)
                """,
                (
                    eng["id"],
                    asset["id"],
                    name,
                    outcome["url"],
                    outcome["query"],
                    retrieved_at,
                    rel_raw,
                    raw_sha,
                    f"http_status={outcome.get('http_status')}",
                ),
            )
            source_id = cur.lastrowid
            for claim in outcome.get("claims", []):
                conn.execute(
                    """
                    INSERT INTO osint_findings (
                        source_id, engagement_id, asset_id, category, claim, value, confidence, verified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        source_id,
                        eng["id"],
                        asset["id"],
                        claim["category"],
                        claim["claim"],
                        claim.get("value"),
                        claim.get("confidence", "medium"),
                    ),
                )
            conn.commit()
            results.append(
                {
                    "source": name,
                    "status": "ok",
                    "source_id": source_id,
                    "raw_file_path": rel_raw,
                    "raw_sha256": raw_sha,
                    "claims": len(outcome.get("claims", [])),
                    "truncated": raw_text.lstrip().find('"truncated": true') != -1,
                }
            )

        conn.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, target, result)
            VALUES (?, 'social-engineering-specialist', ?, 1, ?, ?)
            """,
            (
                eng["id"],
                f"[OSINT-PASIVA] {len([r for r in results if r['status'] == 'ok'])}/{len(results)} fuentes registradas para {identifier}.",
                identifier,
                "ok",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    emit_json({"asset": identifier, "results": results}, compact=args.compact or None)
    failed = [r for r in results if r["status"] != "ok"]
    if failed:
        print(
            f"[WARN] {len(failed)} fuente(s) fallaron; quedaron registradas con nota de error.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
