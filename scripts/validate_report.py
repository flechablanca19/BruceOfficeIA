#!/usr/bin/env python3
"""Validador pre-entrega de informes Markdown.

Comprueba:
  - Secciones obligatorias (§1 a §9) presentes.
  - Sin placeholders Jinja sin resolver (`{{`, `{%`).
  - Sin patrones de secretos.
  - Sin rutas internas de estaciones de trabajo (`/home/kali`, `/home/soporte`, `/root/...`).
  - Coherencia entre `cvss_score` declarado y `cvss_vector` (CVSS v3.1 calculado localmente).
  - Si se pasa `--db [--code]`: códigos de hallazgo y CVE referenciados existen en SQLite
    (`findings` / `cve_references`).

Uso:
  python3 scripts/validate_report.py --file reports/reporte_....md [--code ENG-2026-002] [--db db/redteam.db]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import DEFAULT_DB, connect_db, emit_json, find_secret_hits  # noqa: E402
from cvss_util import cvss31_base_score  # noqa: E402

REQUIRED_SECTIONS = [
    ("§1 Resumen Ejecutivo", r"^## 1\. Resumen Ejecutivo"),
    ("§2 Alcance y Metodología", r"^## 2\. Alcance"),
    ("§3 Matriz de Hallazgos", r"^## 3\. Matriz Resumen de Hallazgos"),
    ("§4 Detalle Técnico", r"^## 4\. Detalle Técnico de Hallazgos"),
    ("§5 Plan de Remediación", r"^## 5\. Plan de Remediación Priorizado"),
    ("§6 Índice de Evidencias", r"^## 6\. Índice de Evidencias"),
    ("§7 Limitaciones y Exclusiones", r"^## 7\. Limitaciones y Exclusiones"),
    ("§8 Anexo de contexto", r"^## 8\. Anexo"),
    ("§9 Historial de Versiones", r"^## 9\. Historial de Versiones"),
]

INTERNAL_PATH_PATTERNS = [
    ("home_kali", re.compile(r"/home/kali\b")),
    ("home_soporte", re.compile(r"/home/soporte\b")),
    ("root_home", re.compile(r"(?<![\w/])/root/")),
    ("mcp_kali_etc", re.compile(r"/etc/mcp-kali\b")),
    ("windows_user_path", re.compile(r"C:\\Users\\")),
]

UNRESOLVED_TEMPLATE = re.compile(r"(\{\{|\{%|\}\})")
CVSS_PAIR_RE = re.compile(r"CVSS[^:\n]*:\*\*\s*([0-9]+(?:\.[0-9]+)?)\s*\(`(CVSS:3\.1/[^`]+)`\)")
CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,}\b")
FINDING_CODE_RE = re.compile(r"\bFND-[A-Z0-9-]+\b")
SEVERITY_SUMMARY_PATTERNS = {
    "Critical": re.compile(r"\|\s*\*\*Cr[íi]tica[^|]*\|\s*(\d+)\s*\|", re.IGNORECASE),
    "High": re.compile(r"\|\s*\*\*Alta[^|]*\|\s*(\d+)\s*\|", re.IGNORECASE),
    "Medium": re.compile(r"\|\s*\*\*Media[^|]*\|\s*(\d+)\s*\|", re.IGNORECASE),
    "Low": re.compile(r"\|\s*\*\*Baja[^|]*\|\s*(\d+)\s*\|", re.IGNORECASE),
    "Info": re.compile(r"\|\s*\*\*Informativa[^|]*\|\s*(\d+)\s*\|", re.IGNORECASE),
}
MATRIX_SEVERITY_RE = re.compile(r"\|\s*\*\*(Critical|High|Medium|Low|Info)\*\*\s*\|")
TOTAL_FINDINGS_RE = re.compile(r"Total de Hallazgos:\*\*\s*(\d+)")


def _check_severity_consistency(
    text: str, errors: list[str]
) -> tuple[dict[str, int], dict[str, int]]:
    """Cruza la tabla de severidades de §1 con la matriz de §3 y el total declarado."""
    summary_block = re.search(
        r"^## 1\. Resumen Ejecutivo(.*?)(?=^## )", text, flags=re.MULTILINE | re.DOTALL
    )
    matrix_block = re.search(
        r"^## 3\. Matriz Resumen de Hallazgos(.*?)(?=^## )", text, flags=re.MULTILINE | re.DOTALL
    )
    summary_counts: dict[str, int] = {}
    matrix_counts = {sev: 0 for sev in SEVERITY_SUMMARY_PATTERNS}
    if summary_block:
        for sev, pattern in SEVERITY_SUMMARY_PATTERNS.items():
            match = pattern.search(summary_block.group(1))
            if match:
                summary_counts[sev] = int(match.group(1))
    if matrix_block:
        for sev in MATRIX_SEVERITY_RE.findall(matrix_block.group(1)):
            matrix_counts[sev] = matrix_counts.get(sev, 0) + 1

    if summary_counts and matrix_block:
        for sev, declared in summary_counts.items():
            computed = matrix_counts.get(sev, 0)
            if declared != computed:
                errors.append(
                    f"Conteo de severidad incoherente ({sev}): §1 declara {declared} vs "
                    f"{computed} fila(s) en la matriz §3."
                )
        total_match = TOTAL_FINDINGS_RE.search(summary_block.group(1) if summary_block else "")
        if total_match:
            declared_total = int(total_match.group(1))
            matrix_total = sum(matrix_counts.values())
            if declared_total != matrix_total:
                errors.append(
                    f"Total de hallazgos incoherente: §1 declara {declared_total} vs "
                    f"{matrix_total} fila(s) en la matriz §3."
                )
    return summary_counts, matrix_counts


def validate(
    file_path: Path,
    db_path: str | None = None,
    engagement_code: str | None = None,
    strict: bool = False,
) -> dict:
    """Valida un informe Markdown y devuelve ``{ok, errors, warnings, ...}``."""
    errors: list[str] = []
    warnings: list[str] = []
    text = file_path.read_text(encoding="utf-8", errors="replace")

    for label, required_pattern in REQUIRED_SECTIONS:
        if not re.search(required_pattern, text, flags=re.MULTILINE):
            errors.append(f"Falta sección obligatoria: {label}")

    if UNRESOLVED_TEMPLATE.search(text):
        errors.append("Hay marcadores de plantilla sin resolver ({{ }}, {% }).")

    secret_hits = find_secret_hits(text)
    for secret_name, _preview in secret_hits:
        errors.append(f"Posible secreto detectado en el informe: {secret_name}")

    for path_name, path_pattern in INTERNAL_PATH_PATTERNS:
        if path_pattern.search(text):
            errors.append(f"Ruta interna de estación de trabajo detectada ({path_name}).")

    cvss_checked = 0
    for score_str, vector in CVSS_PAIR_RE.findall(text):
        cvss_checked += 1
        declared = float(score_str)
        try:
            computed = cvss31_base_score(vector)
        except ValueError as exc:
            errors.append(f"Vector CVSS inválido '{vector}': {exc}")
            continue
        if abs(declared - computed) > 0.05:
            errors.append(
                f"CVSS incoherente: declarado {declared:.1f} vs calculado {computed:.1f} para {vector}"
            )

    if "Sin archivos adjuntos." in text:
        warnings.append("Hay hallazgos sin evidencias adjuntas ('Sin archivos adjuntos.').")

    summary_counts, matrix_counts = _check_severity_consistency(text, errors)
    if not summary_counts:
        warnings.append(
            "No se detectó la tabla de severidades de §1 (no se cruzó con la matriz §3)."
        )

    cves = sorted(set(CVE_RE.findall(text)))
    finding_codes = sorted(set(FINDING_CODE_RE.findall(text)))

    if db_path:
        try:
            conn = connect_db(db_path, readonly=True)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"No se pudo abrir la BD para validar referencias: {exc}")
            conn = None
        if conn is not None:
            try:
                eng_id = None
                if engagement_code:
                    row = conn.execute(
                        "SELECT id FROM engagements WHERE code = ?", (engagement_code,)
                    ).fetchone()
                    if not row:
                        errors.append(f"El engagement '{engagement_code}' no existe en la BD.")
                    else:
                        eng_id = row["id"]

                for code in finding_codes:
                    if eng_id is not None:
                        row = conn.execute(
                            "SELECT 1 FROM findings WHERE finding_code = ? AND engagement_id = ?",
                            (code, eng_id),
                        ).fetchone()
                    else:
                        row = conn.execute(
                            "SELECT 1 FROM findings WHERE finding_code = ?", (code,)
                        ).fetchone()
                    if not row:
                        errors.append(
                            f"Código de hallazgo referenciado no existe en SQLite: {code}"
                        )

                cve_rows = conn.execute(
                    "SELECT cve_id, verified_source, finding_id FROM cve_references"
                ).fetchall()
                known = {r["cve_id"]: r for r in cve_rows}
                for cve in cves:
                    if cve not in known:
                        msg = f"CVE referenciado sin registro verificado en cve_references: {cve}"
                        (errors if strict else warnings).append(msg)
                    elif known[cve]["verified_source"] not in ("NVD", "CVE.org", "vendor", "mitre"):
                        errors.append(f"CVE con fuente de verificación no válida: {cve}")
            finally:
                conn.close()

    return {
        "file": str(file_path),
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "cvss_pairs_checked": cvss_checked,
        "cves_referenced": cves,
        "findings_referenced": finding_codes,
        "severity_counts_summary": summary_counts,
        "severity_counts_matrix": matrix_counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Validador pre-entrega de informes.")
    parser.add_argument("--file", required=True)
    parser.add_argument("--db", default=None, help=f"Ruta BD (ej: {DEFAULT_DB})")
    parser.add_argument("--code", help="Código de engagement para validar referencias")
    parser.add_argument(
        "--strict", action="store_true", help="Convertir advertencias de CVE en errores"
    )
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--compact", action="store_true", help="JSON compacto en una línea (menos tokens)"
    )
    args = parser.parse_args()

    path = Path(args.file)
    if not path.is_file():
        raise SystemExit(f"[ERROR] No existe el archivo: {path}")

    result = validate(path, args.db, args.code, args.strict)
    if args.json:
        emit_json(result, compact=args.compact or None)
    else:
        for err in result["errors"]:
            print(f"[ERROR] {err}")
        for warn in result["warnings"]:
            print(f"[WARN] {warn}")
        if result["ok"]:
            print(
                f"[OK] Informe válido: {result['cvss_pairs_checked']} vector(es) CVSS verificados, "
                f"{len(result['cves_referenced'])} CVE referenciado(s)."
            )
        else:
            print(f"[FAIL] {len(result['errors'])} error(es) bloqueantes.")
    raise SystemExit(0 if result["ok"] else 1)


if __name__ == "__main__":
    main()
