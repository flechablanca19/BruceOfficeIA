#!/usr/bin/env python3
"""Recolector OSINT PASIVO con registro de procedencia.

Solo consulta servicios de terceros (no envía tráfico al activo objetivo):
  - rdap              : RDAP (rdap.org)
  - ripestat          : Prefix overview (stat.ripe.net)
  - shodan-internetdb : Shodan InternetDB (sin API key)
  - reverse-dns       : PTR vía DNS
  - crt-sh            : Certificados (solo dominios)

Guarda el JSON crudo en `evidence/<ENG>/osint/` con SHA-256 y registra la fuente
en `osint_sources` y afirmaciones NO verificadas en `osint_findings`.

Uso:
  python3 scripts/osint_collect.py --code ENG-2026-002 --asset-id 3 --dry-run
  python3 scripts/osint_collect.py --code ENG-2026-002 --asset-id 3 \
      --sources rdap,ripestat,shodan-internetdb,reverse-dns
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import socket
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    REPO_ROOT,
    connect_db,
    emit_json,
    get_engagement,
    iso_utc,
    sha256_file,
    utc_now,
    write_private,
)

USER_AGENT = "BruceOffice-OSINT/1.0 (passive authorized security audit)"
DEFAULT_SOURCES = ["rdap", "ripestat", "shodan-internetdb", "reverse-dns"]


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


COLLECTORS = {
    "rdap": collect_rdap,
    "ripestat": collect_ripestat,
    "shodan-internetdb": collect_shodan_internetdb,
    "reverse-dns": collect_reverse_dns,
    "crt-sh": collect_crt_sh,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Recolector OSINT pasivo con procedencia.")
    parser.add_argument("--code", required=True)
    parser.add_argument("--asset-id", type=int, required=True)
    parser.add_argument("--sources", default=",".join(DEFAULT_SOURCES))
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--out-root", default=str(REPO_ROOT / "evidence"))
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--delay", type=float, default=1.0, help="Pausa entre consultas (segundos)")
    parser.add_argument("--dry-run", action="store_true", help="Mostrar consultas sin ejecutarlas")
    args = parser.parse_args()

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

    selected = list(source_names)
    if not is_ip:
        selected = [s for s in selected if s != "shodan-internetdb"]
        if "crt-sh" not in selected:
            selected.append("crt-sh")
    else:
        selected = [s for s in selected if s != "crt-sh"]

    if args.dry_run:
        planned = []
        for name in selected:
            if name == "rdap":
                planned.append(f"rdap: https://rdap.org/ip/{identifier}")
            elif name == "ripestat":
                planned.append(
                    f"ripestat: https://stat.ripe.net/data/prefix-overview/data.json?resource={identifier}"
                )
            elif name == "shodan-internetdb":
                planned.append(f"shodan-internetdb: https://internetdb.shodan.io/{identifier}")
            elif name == "reverse-dns":
                planned.append(f"reverse-dns: PTR de {identifier}")
            elif name == "crt-sh":
                planned.append(f"crt-sh: https://crt.sh/?q=%25.{identifier}&output=json")
        emit_json(
            {
                "dry_run": True,
                "engagement": eng["code"],
                "asset": identifier,
                "planned_requests": planned,
            }
        )
        print("[DRY-RUN] No se realizaron consultas ni escrituras.")
        return

    out_dir = Path(args.out_root) / eng["code"] / "osint"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    conn = connect_db(args.db, readonly=False)
    try:
        for idx, name in enumerate(selected):
            if idx > 0 and args.delay > 0:
                time.sleep(args.delay)
            ts = utc_now()
            retrieved_at = iso_utc(ts)
            collector = COLLECTORS[name]
            try:
                outcome = collector(identifier, args.timeout)
            except (requests.RequestException, ValueError) as exc:
                source_url = getattr(exc, "request", None)
                source_url = getattr(source_url, "url", None)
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
                        f"error: {exc.__class__.__name__}",
                    ),
                )
                conn.commit()
                results.append({"source": name, "status": "error", "error": exc.__class__.__name__})
                continue

            raw_ts = ts.strftime("%Y%m%dT%H%M%SZ")
            raw_path = (
                out_dir / f"{name}_{identifier.replace('/', '_').replace(':', '_')}_{raw_ts}.json"
            )
            raw_text = json.dumps(outcome["payload"], ensure_ascii=False, indent=2, sort_keys=True)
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
                }
            )

        conn.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, target, result)
            VALUES (?, 'soceng-engineer', ?, 1, ?, ?)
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

    emit_json({"asset": identifier, "results": results})
    failed = [r for r in results if r["status"] != "ok"]
    if failed:
        print(
            f"[WARN] {len(failed)} fuente(s) fallaron; quedaron registradas con nota de error.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
