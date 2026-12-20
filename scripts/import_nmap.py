#!/usr/bin/env python3
"""
Importa resultados de Nmap XML (-oX) hacia la tabla `assets` de db/redteam.db.
Uso: python3 scripts/import_nmap.py --code ENG-2026-001 --xml evidence/ENG-2026-001/scans/scan.xml
"""

import argparse
import os
import sqlite3
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_nmap_xml(xml_path: Path) -> list[dict]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    parsed_hosts = []

    for host in root.findall("host"):
        status = host.find("status")
        if status is None or status.attrib.get("state") != "up":
            continue

        ip = None
        for addr in host.findall("address"):
            if addr.attrib.get("addrtype") in ("ipv4", "ipv6"):
                ip = addr.attrib.get("addr")
                break
        if not ip:
            continue

        hostnames = [
            hn.attrib.get("name")
            for hn in host.findall("./hostnames/hostname")
            if hn.attrib.get("name")
        ]

        os_match = host.find("./os/osmatch")
        os_name = os_match.attrib.get("name") if os_match is not None else ""

        open_services = []
        for port in host.findall("./ports/port"):
            state = port.find("state")
            if state is None or state.attrib.get("state") != "open":
                continue
            portid = port.attrib.get("portid", "")
            proto = port.attrib.get("protocol", "tcp")
            svc = port.find("service")
            svc_name = svc.attrib.get("name", "unknown") if svc is not None else "unknown"
            product = svc.attrib.get("product", "") if svc is not None else ""
            version = svc.attrib.get("version", "") if svc is not None else ""
            detail = f"{portid}/{proto} {svc_name} {product} {version}".strip()
            open_services.append(detail)

        parsed_hosts.append(
            {
                "ip": ip,
                "hostnames": ", ".join(hostnames),
                "os": os_name,
                "services": "; ".join(open_services) if open_services else "Sin puertos abiertos detectados",
            }
        )

    return parsed_hosts


def import_to_db(db_path: Path, engagement_code: str, hosts: list[dict]) -> int:
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT id FROM engagements WHERE code = ?", (engagement_code,)
        ).fetchone()
        if not row:
            raise ValueError(f"No existe el proyecto '{engagement_code}' en {db_path}")
        eng_id = row[0]

        inserted = 0
        for h in hosts:
            stack = h["os"] or "SO no identificado"
            notes = f"Hostnames: {h['hostnames'] or 'N/A'} | Servicios: {h['services']}"

            existing = cur.execute(
                "SELECT id FROM assets WHERE engagement_id = ? AND identifier = ?",
                (eng_id, h["ip"]),
            ).fetchone()

            if existing:
                cur.execute(
                    "UPDATE assets SET os_or_stack = ?, notes = ? WHERE id = ?",
                    (stack, notes, existing[0]),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO assets (engagement_id, identifier, asset_type, os_or_stack, notes)
                    VALUES (?, ?, 'host', ?, ?)
                    """,
                    (eng_id, h["ip"], stack, notes),
                )
                inserted += 1

        cur.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user)
            VALUES (?, 'pentester', ?, 1)
            """,
            (eng_id, f"Importación Nmap XML: {len(hosts)} hosts procesados ({inserted} nuevos)."),
        )
        conn.commit()
    return inserted


def main() -> None:
    parser = argparse.ArgumentParser(description="Importar Nmap XML a SQLite.")
    parser.add_argument("--code", required=True, help="Código del proyecto (ej: ENG-2026-001)")
    parser.add_argument("--xml", required=True, help="Ruta al archivo XML de Nmap")
    parser.add_argument("--db", default=os.getenv("DB_PATH", "./db/redteam.db"), help="Ruta a redteam.db")
    args = parser.parse_args()

    xml_path = Path(args.xml)
    if not xml_path.exists():
        raise FileNotFoundError(f"Archivo XML no encontrado: {xml_path}")

    hosts = parse_nmap_xml(xml_path)
    inserted = import_to_db(Path(args.db), args.code, hosts)
    print(f"[OK] Nmap procesado: {len(hosts)} hosts activos encontrados, {inserted} insertados en SQLite.")


if __name__ == "__main__":
    main()