#!/usr/bin/env python3
"""Registra en SQLite los hallazgos verificados de ENG-2026-002 (209.13.97.59)
y el resultado de contexto de 200.70.46.202, con evidencias (informes locales
con SHA-256) y referencias CVE verificadas.

Idempotente: si el código de hallazgo ya existe, no lo duplica; solo completa
evidencias/referencias faltantes.

Uso: python3 scripts/register_eng002.py [--db db/redteam.db] [--dry-run]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    REPO_ROOT,
    connect_db,
    get_engagement,
    iso_utc,
    sha256_file,
)

REPORT_DIR = "reports/pentest-ENG-2026-002"
REPORT_209_BASE = f"{REPORT_DIR}/209.13.97.59_pentest.md"
REPORT_209_AMP = f"{REPORT_DIR}/209.13.97.59_pentest_ampliado.md"
REPORT_209_SEC = f"{REPORT_DIR}/209.13.97.59_sec_review.md"
REPORT_200_BASE = f"{REPORT_DIR}/200.70.46.202_pentest.md"
REPORT_200_AMP = f"{REPORT_DIR}/200.70.46.202_pentest_ampliado.md"
REPORT_200_SEC = f"{REPORT_DIR}/200.70.46.202_sec_review.md"

CVES_209 = [
    ("CVE-2014-0160", "OpenSSL 1.0.1f (6060/7070)", 7.5, "latent", "Heartbleed; no explotable sin TLS expuesto."),
    ("CVE-2014-0224", "OpenSSL 1.0.1f / 0.9.8k", 7.4, "latent", "Inyección ChangeCipherSpec; requiere TLS."),
    ("CVE-2009-3555", "OpenSSL 0.9.8k (80)", 9.8, "latent", "Renegociación TLS insegura; requiere TLS."),
    ("CVE-2016-2107", "OpenSSL 1.0.1f", 5.9, "latent", "Padding oracle AES-NI; requiere TLS."),
    ("CVE-2002-0656", "OpenSSL 0.9.5a (8080+)", 7.5, "latent", "Buffer overflow SSL2/SSL3; requiere TLS."),
    ("CVE-2002-0082", "mod_ssl 2.8.1 (8080+)", 7.5, "latent", "Buffer overflow en caché de sesión; requiere TLS."),
    ("CVE-2011-3192", "Apache 2.2.11 (80) y 1.3.19 (8080+)", 7.8, "direct", "DoS por Range header; alcanzable sobre HTTP. No ejecutado."),
    ("CVE-2002-0392", "Apache 1.3.19 (8080+)", 7.5, "direct", "Codificación chunked; DoS / posible RCE histórico. No ejecutado."),
    ("CVE-2017-9788", "Apache 2.2.11 / 2.4.7", 9.1, "conditional", "mod_auth_digest; requiere Digest auth en uso."),
    ("CVE-2017-15715", "Apache 2.4.7 (6060/7070)", 8.1, "conditional", "Bypass de <FilesMatch>; depende de configuración."),
    ("CVE-2015-3183", "Apache 2.4.7 (6060/7070)", 5.0, "conditional", "HTTP request smuggling; condiciones específicas."),
    ("CVE-2014-0231", "Apache 2.4.7 (6060/7070)", 5.0, "conditional", "mod_cgid sin timeout; requiere mod_cgid."),
    ("CVE-2015-0231", "PHP 5.5.9 / 5.3.5", 7.5, "conditional", "Use-after-free en unserialize(); requiere entrada no confiable."),
    ("CVE-2015-4024", "PHP 5.5.9 / 5.3.5", 5.0, "conditional", "Complejidad algorítmica en multipart; DoS condicional."),
]

FINDINGS = [
    {
        "code": "FND-2026-003",
        "asset": 3,
        "title": "Pila web fuera de soporte (EOL) con CVEs conocidos",
        "severity": "High",
        "cvss_score": 7.3,
        "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:L/A:L",
        "cwe_id": "CWE-1104",
        "status": "verified",
        "description": (
            "El activo expone tres pilas web antiguas y fuera de soporte: Apache 2.2.11 (Unix) + OpenSSL 0.9.8k + "
            "PHP 5.2.9 en 80/tcp; Apache 2.4.7 + OpenSSL 1.0.1f + PHP 5.5.9 en 6060/7070; y Oracle HTTP Server sobre "
            "Apache 1.3.19 (Win32) + OpenSSL 0.9.5a + PHP 5.3.5 en 8080/8082/8083/8086. Los CVE de OpenSSL son "
            "latentes porque los puertos web observados sirven HTTP en claro (sin handshake TLS). Las referencias CVE "
            "verificadas y su alcanzabilidad se detallan en cve_references."
        ),
        "poc": (
            "Banners HTTP obtenidos en reconocimiento no destructivo: puerto 80 -> Apache/2.2.11 OpenSSL/0.9.8k "
            "PHP/5.2.9; puertos 6060/7070 -> Apache/2.4.7 OpenSSL/1.0.1f PHP/5.5.9; puertos 8080+ -> Oracle HTTP "
            "Server Apache/1.3.19 PHP/5.3.5. Sin explotación ejecutada."
        ),
        "impact": (
            "Compromiso del activo o de la red interna si se explota una vulnerabilidad aplicable (RCE, DoS o fuga de "
            "información). Riesgo alto por antigüedad y exposición a Internet; la alcanzabilidad concreta consta por CVE."
        ),
        "remediation": (
            "Migrar a versiones soportadas (Apache 2.4.x, PHP 8.x, OpenSSL 3.x); mientras tanto aislar el host en "
            "VLAN/DMZ restringida, limitar tráfico saliente y monitorear. Si se habilita TLS, hacerlo solo tras "
            "actualizar los binarios."
        ),
        "cve_ids": ",".join(c[0] for c in CVES_209),
        "evidences": [REPORT_209_BASE, REPORT_209_AMP, REPORT_209_SEC],
        "cves": CVES_209,
    },
    {
        "code": "FND-2026-004",
        "asset": 3,
        "title": "Listado de directorios en /prueba/ con exposición de información sensible (panel Monitoreo VPN)",
        "severity": "High",
        "cvss_score": 7.5,
        "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N",
        "cwe_id": "CWE-548",
        "status": "verified",
        "description": (
            "`GET /prueba/` en 80/tcp devuelve HTTP 200 con listado de directorios habilitado. Expone dos archivos "
            "(gemini-code-*.html y .js) de un panel 'Monitoreo VPN - Provincia de Rio Negro' con nombres de nodos y "
            "coordenadas GPS. El acceso es anónimo. No se reproduce el contenido sensible en el informe."
        ),
        "poc": "curl a /prueba/ -> HTTP 200, 'Index of /prueba' con los dos archivos listados. Contenido sensible no reproducido.",
        "impact": (
            "Divulgación de información operativa sensible (topología, nodos, ubicación geográfica) que facilita "
            "ingeniería social y ataques dirigidos."
        ),
        "remediation": (
            "Deshabilitar el listado de directorios (Options -Indexes), retirar /prueba/ y los archivos expuestos, "
            "rotar cualquier secreto o credencial que hayan podido contener y revisar otras interfaces del panel."
        ),
        "evidences": [REPORT_209_AMP, REPORT_209_BASE],
    },
    {
        "code": "FND-2026-005",
        "asset": 3,
        "title": "Fuga de direccionamiento interno (10.1.1.155) en redirecciones de los puertos 8080/8082/8083/8086",
        "severity": "Medium",
        "cvss_score": 5.3,
        "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N",
        "cwe_id": "CWE-200",
        "status": "verified",
        "description": (
            "Las redirecciones 301/302 de 8080/8082/8083/8086 apuntan a `http://10.1.1.155:8080/...`, revelando una "
            "IP interna del rango 10.1.1.0/24 y rutas como /pls/portal30/, /WEB-INF/, /demo/, /doc/, /manual/, "
            "/webapp/ y /_pages. No se siguió la redirección hacia la IP interna por quedar fuera de alcance."
        ),
        "poc": "curl -I a rutas de 8080 -> 301 Location: http://10.1.1.155:8080/... (sin seguir la redirección).",
        "impact": "Revela direccionamiento interno y posible topología NAT, facilitando reconocimiento de red interna (no se accedió a ella).",
        "remediation": "Corregir la configuración de proxy/virtual host para no emitir redirecciones a IP interna y normalizar cabeceras Location.",
        "evidences": [REPORT_209_AMP, REPORT_209_SEC],
    },
    {
        "code": "FND-2026-006",
        "asset": 3,
        "title": "Método TRACE habilitado (Cross-Site Tracing / XST)",
        "severity": "Medium",
        "cvss_score": 5.3,
        "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N",
        "cwe_id": "CWE-693",
        "status": "verified",
        "description": "TRACE / devuelve HTTP 200; OPTIONS 200; PUT/DELETE 405. El método TRACE habilitado puede facilitar Cross-Site Tracing y fuga de cabeceras.",
        "poc": "curl -X TRACE http://209.13.97.59/ -> HTTP 200 OK.",
        "impact": "Riesgo de XST y fuga de información de cabeceras, habitualmente combinado con otras debilidades.",
        "remediation": "Deshabilitar TRACE (TraceEnable Off) y limitar los métodos HTTP permitidos.",
        "evidences": [REPORT_209_BASE, REPORT_209_SEC],
    },
    {
        "code": "FND-2026-007",
        "asset": 3,
        "title": "Interfaces de administración expuestas y protegidas (XAMPP, phpMyAdmin, server-info/status, webalizer)",
        "severity": "Medium",
        "cvss_score": 5.3,
        "cvss_vector": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N",
        "cwe_id": "CWE-284",
        "status": "verified",
        "description": (
            "En 6060/7070 la ruta /xampp/ responde 401 (Basic auth); la prueba de credenciales por defecto "
            "xampp:xampp devolvió 401 sin éxito. En 80 existen /phpmyadmin, /phpMyAdmin, /server-info, "
            "/server-status, /webalizer, /licenses, /security y /cgi-bin/ que responden 403. No se realizó fuerza bruta."
        ),
        "poc": "curl -I http://209.13.97.59:6060/xampp/ -> 401; credenciales xampp:xampp -> 401. gobuster sobre 80: rutas administrativas 403.",
        "impact": "Mayor superficie de ataque y exposición de software de administración; un fallo de credenciales o de parcheo podría dar acceso administrativo.",
        "remediation": (
            "Restringir estas rutas a localhost o red de gestión, eliminar componentes innecesarios, revisar "
            "credenciales por defecto y endurecer la autenticación."
        ),
        "evidences": [REPORT_209_BASE, REPORT_209_SEC],
    },
    {
        "code": "FND-2026-008",
        "asset": 3,
        "title": "Fuga de inodo y metadatos por cabecera ETag (CVE-2003-1418)",
        "severity": "Low",
        "cvss_score": 3.7,
        "cvss_vector": "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:L/I:N/A:N",
        "cwe_id": "CWE-200",
        "status": "verified",
        "description": (
            "La cabecera ETag de Apache 2.2.11 incluye inodo, tamaño y mtime (p. ej. \"205202b-544-63ff2c40bb100\"), "
            "exponiendo metadatos del sistema de archivos. Nikto lo reporta como CVE-2003-1418."
        ),
        "poc": "curl -I http://209.13.97.59/ -> cabecera ETag con inodo y metadatos.",
        "impact": "Divulgación menor de metadatos del sistema de archivos.",
        "remediation": "Configurar FileETag None (o solo mtime/size) o actualizar Apache.",
        "cve_ids": "CVE-2003-1418",
        "evidences": [REPORT_209_SEC, REPORT_209_BASE],
        "cves": [("CVE-2003-1418", "Apache 2.2.11 (80) - cabecera ETag", None, "direct", "Fuga de inodo/metadatos vía ETag.")],
    },
    {
        "code": "FND-2026-009",
        "asset": 3,
        "title": "CONTEXTO (NO vulnerabilidad confirmada): puertos 2000/3000/5060 abiertos sin servicio identificado",
        "severity": "Info",
        "cvss_score": None,
        "cvss_vector": None,
        "cwe_id": None,
        "status": "open",
        "description": (
            "Los puertos TCP 2000, 3000 y 5060 aceptan conexión pero no devolvieron banner legible en pruebas simples. "
            "Las etiquetas de Nmap (cisco-sccp?, ppp?, sip?) no están confirmadas. No vulnerabilidad confirmada."
        ),
        "poc": "nmap -sT -sV y lectura de banner sin respuesta legible en 2000/3000/5060; sin validación de protocolo.",
        "impact": "Incertidumbre de superficie; requiere validación adicional autorizada.",
        "remediation": "Identificar el servicio antes de evaluar; si no es necesario, cerrar o filtrar.",
        "evidences": [REPORT_209_BASE, REPORT_209_AMP],
    },
    {
        "code": "FND-2026-010",
        "asset": 4,
        "title": "CONTEXTO (NO vulnerabilidad confirmada): 200.70.46.202 sin superficie verificable — TCP 1-65535 filtrado",
        "severity": "Info",
        "cvss_score": None,
        "cvss_vector": None,
        "cwe_id": None,
        "status": "open",
        "description": (
            "Todos los puertos TCP 1-65535 aparecen filtered (0 abiertos); ICMP Echo 100% packet loss; UDP top-20 "
            "open|filtered sin respuesta. El 'Host is up' de Nmap con -Pn no es evidencia de host activo. PTR pasivo "
            "host202.advance.com.ar. Resultado no concluyente: sin servicios ni CVEs aplicables. "
            "No vulnerabilidad confirmada."
        ),
        "poc": "ping -c 2 -W 2 -> 100% loss; nmap -sT -Pn (top-200, top-1000, -p-) -> 0 abiertos; nmap -sU -Pn --top-ports 20 -> open|filtered. Sin banners.",
        "impact": "Sin impacto técnico demostrado; activo no concluyente.",
        "remediation": (
            "Confirmar con el cliente si la IP está activa y pertenece a su inventario. Si está activa, mantener "
            "filtrado y revisar ACL; revalidar en otra ventana/red autorizada."
        ),
        "evidences": [REPORT_200_AMP, REPORT_200_SEC, REPORT_200_BASE],
    },
]

REPORT_VERSION_FILES = [
    ("reports/pentest-ENG-2026-002/209.13.97.59_pentest.md", 3, "md"),
    ("reports/pentest-ENG-2026-002/209.13.97.59_pentest.pdf", 3, "pdf"),
    ("reports/pentest-ENG-2026-002/209.13.97.59_pentest_ampliado.md", 3, "md"),
    ("reports/pentest-ENG-2026-002/209.13.97.59_pentest_ampliado.pdf", 3, "pdf"),
    ("reports/pentest-ENG-2026-002/209.13.97.59_sec_review.md", 3, "md"),
    ("reports/pentest-ENG-2026-002/209.13.97.59_sec_review.pdf", 3, "pdf"),
    ("reports/pentest-ENG-2026-002/200.70.46.202_pentest.md", 4, "md"),
    ("reports/pentest-ENG-2026-002/200.70.46.202_pentest.pdf", 4, "pdf"),
    ("reports/pentest-ENG-2026-002/200.70.46.202_pentest_ampliado.md", 4, "md"),
    ("reports/pentest-ENG-2026-002/200.70.46.202_pentest_ampliado.pdf", 4, "pdf"),
    ("reports/pentest-ENG-2026-002/200.70.46.202_sec_review.md", 4, "md"),
    ("reports/pentest-ENG-2026-002/200.70.46.202_sec_review.pdf", 4, "pdf"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Registrar hallazgos de ENG-2026-002 en SQLite.")
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    db_path = Path(args.db).expanduser()
    if not db_path.is_file():
        raise SystemExit(f"[ERROR] No existe la base de datos: {db_path}")

    conn = connect_db(db_path, readonly=False)
    summary = {"findings_created": 0, "findings_existing": 0, "evidences_created": 0, "cves_created": 0, "report_versions_created": 0}
    try:
        eng = get_engagement(conn, "ENG-2026-002")
        eng_id = eng["id"]

        for asset_id, expected_ident in ((3, "209.13.97.59"), (4, "200.70.46.202")):
            row = conn.execute(
                "SELECT identifier FROM assets WHERE id = ? AND engagement_id = ?", (asset_id, eng_id)
            ).fetchone()
            if not row or row["identifier"] != expected_ident:
                raise SystemExit(f"[ERROR] asset #{asset_id} no es {expected_ident} en {eng['code']}")

        for spec in FINDINGS:
            existing = conn.execute(
                "SELECT id FROM findings WHERE finding_code = ?", (spec["code"],)
            ).fetchone()
            if existing:
                finding_id = existing["id"]
                summary["findings_existing"] += 1
            else:
                cur = conn.execute(
                    """
                    INSERT INTO findings (
                        engagement_id, asset_id, finding_code, title, severity, cvss_score, cvss_vector,
                        cwe_id, description, poc, impact, remediation, status, discovered_by, cve_ids,
                        verified_by, verified_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'penetration-tester', ?, 'penetration-tester+security-engineer', ?)
                    """,
                    (
                        eng_id,
                        spec["asset"],
                        spec["code"],
                        spec["title"],
                        spec["severity"],
                        spec["cvss_score"],
                        spec["cvss_vector"],
                        spec["cwe_id"],
                        spec["description"],
                        spec["poc"],
                        spec["impact"],
                        spec["remediation"],
                        spec["status"],
                        spec.get("cve_ids"),
                        "2026-12-16",
                    ),
                )
                finding_id = cur.lastrowid
                summary["findings_created"] += 1

            # Evidencias (idempotente por finding + file_path)
            for rel in spec.get("evidences", []):
                fpath = REPO_ROOT / rel
                if not fpath.is_file():
                    raise SystemExit(f"[ERROR] Evidencia local inexistente: {fpath}")
                sha = sha256_file(fpath)
                dup = conn.execute(
                    "SELECT id FROM evidences WHERE finding_id = ? AND file_path = ?",
                    (finding_id, rel),
                ).fetchone()
                if not dup:
                    conn.execute(
                        """
                        INSERT INTO evidences (
                            finding_id, file_path, evidence_type, sha256_hash, caption,
                            tool, target, collected_at, verified
                        ) VALUES (?, ?, 'other', ?, ?, ?, ?, '2026-12-16', 1)
                        """,
                        (
                            finding_id,
                            rel,
                            sha,
                            "Informe técnico del pentest (evidencia documental; el crudo de Kali no era accesible en la migración).",
                            "nmap,nikto,gobuster,curl",
                            "209.13.97.59" if spec["asset"] == 3 else "200.70.46.202",
                        ),
                    )
                    summary["evidences_created"] += 1

            # Referencias CVE
            for cve_id, component, score, reachability, notes in spec.get("cves", []):
                dup = conn.execute(
                    "SELECT id FROM cve_references WHERE finding_id = ? AND cve_id = ?",
                    (finding_id, cve_id),
                ).fetchone()
                if not dup:
                    conn.execute(
                        """
                        INSERT INTO cve_references (
                            finding_id, cve_id, component, verified_source, verified_at,
                            cvss_score, reachability, notes
                        ) VALUES (?, ?, ?, 'NVD', '2026-12-16', ?, ?, ?)
                        """,
                        (finding_id, cve_id, component, score, reachability, notes),
                    )
                    summary["cves_created"] += 1

        # Registrar los informes manuales existentes como versiones (trazabilidad)
        for rel, asset_id, fmt in REPORT_VERSION_FILES:
            fpath = REPO_ROOT / rel
            if not fpath.is_file():
                continue
            sha = sha256_file(fpath)
            dup = conn.execute(
                "SELECT id FROM report_versions WHERE report_path = ? AND sha256 = ?",
                (rel, sha),
            ).fetchone()
            if not dup:
                conn.execute(
                    """
                    INSERT INTO report_versions (
                        engagement_id, asset_id, report_path, report_format, version, sha256, generator, notes
                    ) VALUES (?, ?, ?, ?, '1.0', ?, 'manual', ?)
                    """,
                    (
                        eng_id,
                        asset_id,
                        rel,
                        fmt,
                        sha,
                        "Informe manual 2026-12-16 (previo a la migración v2; CVEs corregidos y verificados en NVD/CVE.org).",
                    ),
                )
                summary["report_versions_created"] += 1

        if args.dry_run:
            conn.rollback()
            print("[DRY-RUN] Se habría aplicado:")
        else:
            conn.execute(
                """
                INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, result)
                VALUES (?, 'database-engineer', ?, 1, ?)
                """,
                (
                    eng_id,
                    f"[REGISTRO-ENG-2026-002 {iso_utc()}] Hallazgos {summary['findings_created']} nuevos, "
                    f"{summary['evidences_created']} evidencias, {summary['cves_created']} refs CVE, "
                    f"{summary['report_versions_created']} versiones de informe.",
                    "ok" if not args.dry_run else "dry_run",
                ),
            )
            conn.commit()
            print("[OK] Registro completado.")
        print(summary)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
