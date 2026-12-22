#!/usr/bin/env python3
"""
Inicializa db/redteam.db usando db/schema.sql e inserta datos de prueba.
Uso: python3 scripts/init_db.py --seed
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sqlite3
from pathlib import Path


def init_database(db_path: Path, schema_path: Path, seed: bool = False) -> None:
    """Crea la BD aplicando ``schema.sql`` y, opcionalmente, datos de ejemplo."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if not schema_path.exists():
        raise FileNotFoundError(f"No se encontró el esquema SQL en: {schema_path}")

    schema_sql = schema_path.read_text(encoding="utf-8")

    with sqlite3.connect(db_path) as conn:
        conn.executescript(schema_sql)
        print(f"[OK] Esquema aplicado en: {db_path}")

        if seed:
            insert_seed_data(conn)
            print("[OK] Datos de prueba insertados (ENG-2026-001).")


def insert_seed_data(conn: sqlite3.Connection) -> None:
    """Inserta un engagement de ejemplo con activos, hallazgos y evidencia."""
    cur = conn.cursor()

    # 1. Proyecto de ejemplo
    cur.execute(
        """
        INSERT OR IGNORE INTO engagements (code, client_name, scope_summary, start_date, end_date, status)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "ENG-2026-001",
            "Laboratorio Interno Red Team",
            "Auditoría de seguridad externa e interna sobre infraestructura de pruebas autorizada.",
            "2026-12-01",
            "2026-12-11",
            "reporting",
        ),
    )
    eng_id = cur.execute("SELECT id FROM engagements WHERE code = 'ENG-2026-001'").fetchone()[0]

    # 2. Activos
    assets_data = [
        (
            eng_id,
            "192.168.56.101",
            "host",
            "Ubuntu 24.04 / OpenSSH / Apache 2.4",
            "Servidor web de laboratorio",
        ),
        (eng_id, "https://app.lab.local", "webapp", "PHP 8.2 / MariaDB", "Portal administrativo"),
    ]
    for a in assets_data:
        cur.execute(
            """
            INSERT INTO assets (engagement_id, identifier, asset_type, os_or_stack, notes)
            SELECT ?, ?, ?, ?, ?
            WHERE NOT EXISTS (
                SELECT 1 FROM assets WHERE engagement_id = ? AND identifier = ?
            )
            """,
            (*a, eng_id, a[1]),
        )

    asset_web_id = cur.execute(
        "SELECT id FROM assets WHERE engagement_id = ? AND identifier = 'https://app.lab.local'",
        (eng_id,),
    ).fetchone()[0]
    asset_host_id = cur.execute(
        "SELECT id FROM assets WHERE engagement_id = ? AND identifier = '192.168.56.101'",
        (eng_id,),
    ).fetchone()[0]

    # 3. Hallazgos
    findings_data = [
        (
            eng_id,
            asset_web_id,
            "FND-001",
            "Inyección SQL en parámetro de autenticación",
            "Critical",
            9.8,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",
            "CWE-89",
            "El parámetro `username` en `/login.php` concatena la entrada del usuario directamente en la consulta SQL sin sentencias preparadas.",
            "curl -s -X POST https://app.lab.local/login.php -d \"username=admin' OR '1'='1'-- -&password=x\"",
            "Acceso administrativo total a la aplicación y potencial lectura de la base de datos.",
            "Implementar consultas parametrizadas (PDO/Prepared Statements) y validación estricta de entrada.",
            "verified",
            "penetration-tester",
        ),
        (
            eng_id,
            asset_host_id,
            "FND-002",
            "Cabeceras de seguridad HTTP faltantes",
            "Medium",
            5.3,
            "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N",
            "CWE-693",
            "El servidor Apache no envía cabeceras `Content-Security-Policy`, `X-Frame-Options` ni `Strict-Transport-Security`.",
            "curl -I https://app.lab.local",
            "Incrementa la superficie de exposición ante ataques de clickjacking y XSS reflejado.",
            "Configurar cabeceras de seguridad en el VirtualHost de Apache o proxy inverso.",
            "open",
            "security-engineer",
        ),
    ]

    for f in findings_data:
        cur.execute(
            """
            INSERT OR IGNORE INTO findings (
                engagement_id, asset_id, finding_code, title, severity, cvss_score,
                cvss_vector, cwe_id, description, poc, impact, remediation, status, discovered_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            f,
        )

    fnd1_id = cur.execute("SELECT id FROM findings WHERE finding_code = 'FND-001'").fetchone()[0]

    # 4. Evidencia de prueba
    sample_hash = hashlib.sha256(b"demo-evidence-fnd-001").hexdigest()
    cur.execute(
        """
        INSERT INTO evidences (finding_id, file_path, evidence_type, sha256_hash, caption)
        SELECT ?, ?, ?, ?, ?
        WHERE NOT EXISTS (
            SELECT 1 FROM evidences WHERE finding_id = ? AND file_path = ?
        )
        """,
        (
            fnd1_id,
            "evidence/ENG-2026-001/scans/sqli_poc.txt",
            "log",
            sample_hash,
            "Salida de validación de bypass de autenticación",
            fnd1_id,
            "evidence/ENG-2026-001/scans/sqli_poc.txt",
        ),
    )

    # 5. Log de agente
    cur.execute(
        """
        INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user)
        VALUES (?, ?, ?, ?)
        """,
        (eng_id, "operations-director", "Inicialización de base de datos con datos de prueba.", 1),
    )
    conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Inicializar base de datos SQLite de Red Team.")
    parser.add_argument(
        "--db", default=os.getenv("DB_PATH", "./db/redteam.db"), help="Ruta de la BD"
    )
    parser.add_argument("--schema", default="./db/schema.sql", help="Ruta del archivo schema.sql")
    parser.add_argument("--seed", action="store_true", help="Insertar datos de prueba")
    args = parser.parse_args()

    init_database(Path(args.db), Path(args.schema), seed=args.seed)


if __name__ == "__main__":
    main()
