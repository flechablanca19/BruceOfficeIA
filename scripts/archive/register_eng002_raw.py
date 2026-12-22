#!/usr/bin/env python3
"""Registra la evidencia cruda histórica copiada de Kali (2026-12-16) en SQLite.

- Genera manifiesto SHA-256 de todos los archivos en
  `evidence/ENG-2026-002/kali_pentest-e002/`.
- Registra el lote como ejecución histórica en `evidence_runs` (idempotente).
- Añade filas en `evidences` enlazadas a los hallazgos de ENG-2026-002.
- Actualiza captions antiguas que indicaban que el crudo de Kali no era accesible.

Uso: python3 scripts/register_eng002_raw.py [--db db/redteam.db] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    REPO_ROOT,
    connect_db,
    get_engagement,
    sha256_file,
    utc_now,
    write_private,
)

RAW_DIR = REPO_ROOT / "evidence" / "ENG-2026-002" / "kali_pentest-e002"
MANIFEST = REPO_ROOT / "evidence" / "ENG-2026-002" / "kali_pentest-e002.manifest.json"
RUN_ID = "RUN-LEGACY-20261216-KALI-E002"

# finding_code -> [(archivo, evidencia_tipo, herramienta, caption)]
EVIDENCE_MAP: dict[str, list[tuple[str, str, str, str]]] = {
    "FND-2026-003": [
        ("body_80.html", "scan_output", "curl", "Cuerpo HTTP puerto 80 (banner Apache 2.2.11 / OpenSSL 0.9.8k / PHP 5.2.9)"),
        ("body_6060.html", "scan_output", "curl", "Cuerpo HTTP puerto 6060 (Apache 2.4.7 / PHP 5.5.9)"),
        ("body_8080.html", "scan_output", "curl", "Cuerpo HTTP puerto 8080 (Oracle HTTP Server Apache 1.3.19 / PHP 5.3.5)"),
        ("http_headers.txt", "scan_output", "curl", "Cabeceras HTTP de 80, 6060, 7070 y 8080/8082/8083/8086"),
        ("nikto_80.txt", "scan_output", "nikto", "Nikto puerto 80: ETag/CVE-2003-1418, mod_ssl y PHP EOL"),
        ("nikto_6060.txt", "scan_output", "nikto", "Nikto puerto 6060: PHP/5.5.9 EOL"),
        ("nmap_sv_209.txt", "scan_output", "nmap", "Detección de servicios/versiones en puertos web y 2000/3000/5060"),
        ("nmap_http_port80.txt", "scan_output", "nmap", "Scripts HTTP sobre puerto 80 (http-server-header)"),
        ("nmap_http_scripts_209.txt", "scan_output", "nmap", "Salida vacía del lote de scripts HTTP sobre 209.13.97.59"),
    ],
    "FND-2026-004": [
        ("gobuster_80.txt", "scan_output", "gobuster", "Enumeración de rutas en 80; inclusión de /prueba (301)"),
        ("prueba1.html", "other", "curl", "Contenido servido por /prueba/ (listado de directorios); no reproducir en informes"),
        ("prueba2.js", "other", "curl", "Recurso JS servido por /prueba/; no reproducir en informes"),
    ],
    "FND-2026-005": [
        ("gobuster_8080.txt", "scan_output", "gobuster", "Rutas con redirección a la IP interna 10.1.1.155:8080 en 8080"),
    ],
    "FND-2026-007": [
        ("gobuster_80.txt", "scan_output", "gobuster", "Rutas administrativas con respuesta 403 en 80"),
        ("body_6060.html", "scan_output", "curl", "Respuesta del puerto 6060 (flujo hacia /xampp)"),
    ],
    "FND-2026-008": [
        ("http_headers.txt", "scan_output", "curl", "Cabeceras con ETag que expone inodo/metadatos (CVE-2003-1418)"),
        ("nikto_80.txt", "scan_output", "nikto", "Nikto reporta fuga de inodos vía ETag (CVE-2003-1418)"),
    ],
    "FND-2026-009": [
        ("nmap_full_209.txt", "scan_output", "nmap", "Escaneo TCP completo: puertos 2000, 3000 y 5060 abiertos"),
        ("nmap_banner_2000_209.txt", "scan_output", "nmap", "Sondeo de banner/servicio en 2000/tcp (sin identificación concluyente)"),
        ("nmap_banner_3000_209.txt", "scan_output", "nmap", "Sondeo de banner/servicio en 3000/tcp (sin identificación concluyente)"),
        ("nmap_banner_5060_209.txt", "scan_output", "nmap", "Sondeo de banner/servicio en 5060/tcp (sin identificación concluyente)"),
        ("nmap_top200_both.txt", "scan_output", "nmap", "Top-200 TCP sobre 209.13.97.59 y 200.70.46.202"),
    ],
    "FND-2026-010": [
        ("nmap_200_top1000.txt", "scan_output", "nmap", "Top-1000 TCP sobre 200.70.46.202: sin puertos abiertos"),
        ("nmap_200_udp20.txt", "scan_output", "nmap", "Top-20 UDP sobre 200.70.46.202: todos open|filtered"),
        ("nmap_200_full.txt", "scan_output", "nmap", "Intento de escaneo completo fallido por sintaxis (-F con -p)"),
        ("nmap_top200_both.txt", "scan_output", "nmap", "Top-200 TCP: 200.70.46.202 con 200 puertos filtered"),
    ],
}


def build_manifest() -> dict:
    files = sorted(p for p in RAW_DIR.iterdir() if p.is_file())
    if not files:
        raise SystemExit(f"[ERROR] No hay archivos crudos en {RAW_DIR}")
    entries = {}
    for p in files:
        # Rutas relativas al directorio del manifiesto (evidence/ENG-2026-002/)
        entries[f"{RAW_DIR.name}/{p.name}"] = {
            "sha256": sha256_file(p),
            "size": p.stat().st_size,
        }
    return {
        "manifest_version": 1,
        "run_id": RUN_ID,
        "note": (
            "Evidencia cruda histórica del penetration-tester en Kali (/home/kali/pentest-e002), "
            "copiada al workspace el 2026-12-19 y verificada por SHA-256."
        ),
        "source_host": "kali@192.168.68.105:/home/kali/pentest-e002",
        "files": entries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Registrar evidencia cruda de Kali para ENG-2026-002.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    manifest = build_manifest()
    manifest_text = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"

    conn = connect_db(args.db, readonly=args.dry_run)
    summary = {"manifest_files": len(manifest["files"]), "evidence_rows": 0, "caption_updates": 0, "run_registered": False}
    try:
        eng = get_engagement(conn, "ENG-2026-002")
        eng_id = eng["id"]

        if args.dry_run:
            print(f"[DRY-RUN] manifiesto con {summary['manifest_files']} archivos; no se escribe nada.")
            return

        write_private(MANIFEST, manifest_text)
        manifest_sha = sha256_file(MANIFEST)
        manifest_rel = str(MANIFEST.resolve().relative_to(REPO_ROOT.resolve()))

        existing_run = conn.execute(
            "SELECT id, manifest_sha256 FROM evidence_runs WHERE run_id = ?", (RUN_ID,)
        ).fetchone()
        if not existing_run:
            conn.execute(
                """
                INSERT INTO evidence_runs (
                    run_id, engagement_id, authorization_id, target, tool, command,
                    exit_code, started_at, finished_at, manifest_path, manifest_sha256
                ) VALUES (?, ?, NULL, ?, ?, ?, NULL, ?, ?, ?, ?)
                """,
                (
                    RUN_ID,
                    eng_id,
                    "209.13.97.59, 200.70.46.202",
                    "nmap,nikto,gobuster,curl",
                    "Ejecuciones históricas 2026-12-16 en Kali (/home/kali/pentest-e002); copiadas y verificadas SHA-256 el 2026-12-19",
                    "2026-12-16T14:14:56Z",
                    "2026-12-16T19:29:52Z",
                    manifest_rel,
                    manifest_sha,
                ),
            )
            summary["run_registered"] = True
        elif existing_run["manifest_sha256"] != manifest_sha:
            conn.execute(
                "UPDATE evidence_runs SET manifest_path = ?, manifest_sha256 = ? WHERE id = ?",
                (manifest_rel, manifest_sha, existing_run["id"]),
            )

        for code, items in EVIDENCE_MAP.items():
            row = conn.execute(
                "SELECT id, asset_id FROM findings WHERE engagement_id = ? AND finding_code = ?",
                (eng_id, code),
            ).fetchone()
            if not row:
                raise SystemExit(f"[ERROR] No existe el hallazgo {code} en ENG-2026-002")
            asset = conn.execute("SELECT identifier FROM assets WHERE id = ?", (row["asset_id"],)).fetchone()
            for filename, ev_type, tool, caption in items:
                fpath = RAW_DIR / filename
                if not fpath.is_file():
                    raise SystemExit(f"[ERROR] Falta archivo crudo: {fpath}")
                rel = str(fpath.resolve().relative_to(REPO_ROOT.resolve()))
                dup = conn.execute(
                    "SELECT id FROM evidences WHERE finding_id = ? AND file_path = ?",
                    (row["id"], rel),
                ).fetchone()
                if dup:
                    continue
                conn.execute(
                    """
                    INSERT INTO evidences (
                        finding_id, file_path, evidence_type, sha256_hash, caption,
                        tool, target, collected_at, verified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, '2026-12-16', 1)
                    """,
                    (
                        row["id"],
                        rel,
                        ev_type,
                        sha256_file(fpath),
                        caption,
                        tool,
                        asset["identifier"],
                    ),
                )
                summary["evidence_rows"] += 1

        cur = conn.execute(
            """
            UPDATE evidences
            SET caption = replace(
                caption,
                'el crudo de Kali no era accesible en la migración',
                'crudo de Kali incorporado en evidence/ENG-2026-002/kali_pentest-e002 y registrado con SHA-256'
            )
            WHERE caption LIKE '%el crudo de Kali no era accesible en la migración%'
            """
        )
        summary["caption_updates"] = cur.rowcount

        conn.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, result, evidence_path)
            VALUES (?, 'database-engineer', ?, 1, 'ok', ?)
            """,
            (
                eng_id,
                f"[RAW-KALI] Evidencia cruda de Kali incorporada y verificada ({summary['manifest_files']} archivos, "
                f"{summary['evidence_rows']} vínculos nuevos, {summary['caption_updates']} captions actualizadas).",
                manifest_rel,
            ),
        )
        conn.commit()
        print("[OK] Registro de evidencia cruda completado.")
        print(summary)
        print(f"manifest_sha256={manifest_sha}")
    except Exception:
        if not args.dry_run:
            conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
