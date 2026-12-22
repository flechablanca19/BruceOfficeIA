#!/usr/bin/env python3
"""Importa resultados de Nmap XML (``-oX``) hacia la tabla ``assets`` de la BD.

Reutiliza el parser común de ``parse_tools.py`` y las utilidades de ``bruce_lib.py``
para evitar lógica XML y de conexión duplicada.

Uso:
  python3 scripts/import_nmap.py --code ENG-2026-001 --xml evidence/ENG-2026-001/scans/scan.xml
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, connect_db, get_engagement  # noqa: E402
from parse_tools import parse_nmap_xml  # noqa: E402


def summarize_hosts(parsed: dict) -> list[dict]:
    """Convierte la salida de ``parse_nmap_xml`` en resúmenes para ``assets``."""
    hosts: list[dict] = []
    for host in parsed.get("hosts", []):
        if host.get("status") != "up":
            continue
        ip = host.get("address")
        if not ip:
            continue

        services: list[str] = []
        for port in host.get("ports", []):
            if port.get("state") != "open":
                continue
            svc = port.get("service") or {}
            detail = " ".join(
                str(part)
                for part in (
                    f"{port.get('portid')}/{port.get('protocol')}",
                    svc.get("name") or "",
                    svc.get("product") or "",
                    svc.get("version") or "",
                )
                if part
            ).strip()
            services.append(detail)

        hosts.append(
            {
                "ip": ip,
                "hostnames": ", ".join(host.get("hostnames") or []),
                "os": host.get("os") or "",
                "services": "; ".join(services) if services else "Sin puertos abiertos detectados",
            }
        )
    return hosts


def import_to_db(db_path: Path, engagement_code: str, hosts: list[dict]) -> int:
    """Inserta/actualiza los hosts como ``assets`` y registra la acción; devuelve nuevos."""
    conn = connect_db(db_path, readonly=False)
    try:
        eng = get_engagement(conn, engagement_code)
        eng_id = eng["id"]

        inserted = 0
        for h in hosts:
            stack = h["os"] or "SO no identificado"
            notes = f"Hostnames: {h['hostnames'] or 'N/A'} | Servicios: {h['services']}"

            existing = conn.execute(
                "SELECT id FROM assets WHERE engagement_id = ? AND identifier = ?",
                (eng_id, h["ip"]),
            ).fetchone()

            if existing:
                conn.execute(
                    "UPDATE assets SET os_or_stack = ?, notes = ? WHERE id = ?",
                    (stack, notes, existing["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO assets (engagement_id, identifier, asset_type, os_or_stack, notes)
                    VALUES (?, ?, 'host', ?, ?)
                    """,
                    (eng_id, h["ip"], stack, notes),
                )
                inserted += 1

        conn.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user)
            VALUES (?, 'penetration-tester', ?, 1)
            """,
            (eng_id, f"Importación Nmap XML: {len(hosts)} hosts procesados ({inserted} nuevos)."),
        )
        conn.commit()
        return inserted
    finally:
        conn.close()


def main() -> None:
    """Punto de entrada CLI."""
    parser = argparse.ArgumentParser(description="Importar Nmap XML a SQLite.")
    parser.add_argument("--code", required=True, help="Código del proyecto (ej: ENG-2026-001)")
    parser.add_argument("--xml", required=True, help="Ruta al archivo XML de Nmap")
    parser.add_argument(
        "--db", default=os.getenv("DB_PATH", str(DEFAULT_DB)), help="Ruta a redteam.db"
    )
    args = parser.parse_args()

    xml_path = Path(args.xml)
    if not xml_path.is_file():
        raise SystemExit(f"[ERROR] Archivo XML no encontrado: {xml_path}")

    parsed = parse_nmap_xml(xml_path)
    hosts = summarize_hosts(parsed)
    inserted = import_to_db(Path(args.db), args.code, hosts)
    print(
        f"[OK] Nmap procesado: {len(hosts)} hosts activos encontrados, "
        f"{inserted} insertados en SQLite."
    )


if __name__ == "__main__":
    main()
