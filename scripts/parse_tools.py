#!/usr/bin/env python3
"""Normaliza salidas de herramientas a JSON estructurado.

Subcomandos:
  nikto     --file salida.txt
  gobuster  --file salida.txt
  headers   --file cabeceras_curl_I.txt
  nmap-xml  --file scan.xml

La salida JSON se imprime en stdout o se guarda con --out.
No registra nada en SQLite por sí mismo: eso lo hace el flujo con revisión humana.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import write_private  # noqa: E402

SECURITY_HEADERS = [
    "strict-transport-security",
    "content-security-policy",
    "x-content-type-options",
    "x-frame-options",
    "referrer-policy",
    "permissions-policy",
]

_GOBUSTER_RE = re.compile(
    r"^(?P<path>\S+)\s+\(Status:\s*(?P<status>\d+)\)"
    r"(?:\s+\[Size:\s*(?P<size>\d+)\])?"
    r"(?:\s+\[-->\s*(?P<redirect>[^\]]+)\])?"
)
_REF_RE = re.compile(r"(?:OSVDB-\d+|CVE-\d{4}-\d{4,})")
_TARGET_RE = re.compile(r"^\+\s+Target\s+(?P<key>\w+):\s+(?P<value>.+?)\s*$")


def parse_nikto(text: str) -> dict:
    """Parsea la salida de Nikto y extrae objetivo, servidor y registros con CVE/OSVDB."""
    targets: dict[str, str] = {}
    records: list[dict] = []
    server = None
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("+ "):
            continue
        body = line[2:].strip()
        m = _TARGET_RE.match(line)
        if m and m.group("key") in ("IP", "Hostname", "Port"):
            targets[m.group("key").lower()] = m.group("value")
            continue
        refs = _REF_RE.findall(body)
        cleaned = _REF_RE.sub("", body).strip(" :.-")
        if body.lower().startswith("server:"):
            server = body.split(":", 1)[1].strip()
            continue
        records.append(
            {
                "raw": body,
                "references": sorted(set(refs)),
                "summary": cleaned,
            }
        )
    return {
        "tool": "nikto",
        "target": targets,
        "server": server,
        "records": records,
        "record_count": len(records),
    }


def parse_gobuster(text: str) -> dict:
    """Parsea la salida de Gobuster y agrupa las entradas por código de estado."""
    entries: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _GOBUSTER_RE.match(line)
        if not m:
            continue
        entries.append(
            {
                "path": m.group("path"),
                "status": int(m.group("status")),
                "size": int(m.group("size")) if m.group("size") else None,
                "redirect": m.group("redirect").strip() if m.group("redirect") else None,
            }
        )
    by_status: dict[str, int] = {}
    for e in entries:
        by_status[str(e["status"])] = by_status.get(str(e["status"]), 0) + 1
    return {"tool": "gobuster", "entries": entries, "count": len(entries), "by_status": by_status}


def parse_headers(text: str) -> dict:
    """Parsea respuestas HTTP (``curl -I``) y calcula cabeceras de seguridad ausentes."""
    responses: list[dict] = []
    current: dict | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip("\r")
        if line.startswith("HTTP/"):
            parts = line.split(None, 2)
            status = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
            current = {"status_line": line, "status": status, "headers": {}}
            responses.append(current)
            continue
        if current is None or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key_l = key.strip().lower()
        current["headers"][key_l] = value.strip()
    for r in responses:
        present = set(r["headers"].keys())
        r["missing_security_headers"] = [h for h in SECURITY_HEADERS if h not in present]
    return {"tool": "curl-headers", "responses": responses, "count": len(responses)}


def parse_nmap_xml(xml_path: Path) -> dict:
    """Parsea un XML de Nmap (``-oX``) a hosts, puertos, servicios y extraports."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    hosts: list[dict] = []
    for host in root.findall("host"):
        status = host.find("status")
        addr = next(
            (
                a.attrib.get("addr")
                for a in host.findall("address")
                if a.attrib.get("addrtype") in ("ipv4", "ipv6")
            ),
            None,
        )
        if not addr:
            continue
        hostnames = [
            h.attrib.get("name")
            for h in host.findall("./hostnames/hostname")
            if h.attrib.get("name")
        ]
        os_match = host.find("./os/osmatch")
        os_name = os_match.attrib.get("name", "") if os_match is not None else ""
        extraports = [
            {
                "state": ep.attrib.get("state"),
                "reason": ep.attrib.get("reason"),
                "count": int(ep.attrib.get("count", "0") or 0),
            }
            for ep in host.findall("./ports/extraports")
        ]
        ports = []
        for port in host.findall("./ports/port"):
            state = port.find("state")
            svc = port.find("service")
            ports.append(
                {
                    "portid": int(port.attrib.get("portid", "0") or 0),
                    "protocol": port.attrib.get("protocol", "tcp"),
                    "state": state.attrib.get("state") if state is not None else None,
                    "reason": state.attrib.get("reason") if state is not None else None,
                    "service": {
                        "name": svc.attrib.get("name") if svc is not None else None,
                        "product": svc.attrib.get("product") if svc is not None else None,
                        "version": svc.attrib.get("version") if svc is not None else None,
                        "extrainfo": svc.attrib.get("extrainfo") if svc is not None else None,
                        "cpe": [c.text for c in svc.findall("cpe")] if svc is not None else [],
                    },
                }
            )
        hosts.append(
            {
                "address": addr,
                "hostnames": hostnames,
                "os": os_name,
                "status": status.attrib.get("state") if status is not None else None,
                "extraports": extraports,
                "ports": ports,
                "open_ports": [p["portid"] for p in ports if p["state"] == "open"],
            }
        )
    return {
        "tool": "nmap-xml",
        "hosts": hosts,
        "host_count": len(hosts),
        "note": (
            "El estado 'up' del XML no prueba alcanzabilidad si el escaneo se lanzó con -Pn. "
            "Revisar extraports/state/reason y respuestas reales antes de concluir."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalizador de salidas de herramientas.")
    parser.add_argument("--out", help="Guardar el JSON en esta ruta (0600)")
    sub = parser.add_subparsers(dest="tool", required=True)

    p_nikto = sub.add_parser("nikto")
    p_nikto.add_argument("--file", required=True)

    p_gobuster = sub.add_parser("gobuster")
    p_gobuster.add_argument("--file", required=True)

    p_headers = sub.add_parser("headers")
    p_headers.add_argument("--file", required=True)

    p_nmap = sub.add_parser("nmap-xml")
    p_nmap.add_argument("--file", required=True)

    args = parser.parse_args()
    path = Path(args.file)
    if not path.is_file():
        raise SystemExit(f"[ERROR] No existe el archivo: {path}")

    if args.tool == "nmap-xml":
        result = parse_nmap_xml(path)
    else:
        text = path.read_text(encoding="utf-8", errors="replace")
        if args.tool == "nikto":
            result = parse_nikto(text)
        elif args.tool == "gobuster":
            result = parse_gobuster(text)
        else:
            result = parse_headers(text)

    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        write_private(args.out, rendered)
        print(f"[OK] JSON normalizado guardado en: {args.out}")
    else:
        print(rendered)


if __name__ == "__main__":
    main()
