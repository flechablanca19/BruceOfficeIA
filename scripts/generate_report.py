#!/usr/bin/env python3
"""Genera el informe de pentesting (Markdown + PDF) desde SQLite.

Fuente única de verdad: `templates/pentest_report_template.md` (Jinja2).
Por defecto la base se abre en SOLO LECTURA; con `--register` se registra la
versión generada (SHA-256 por formato) en `report_versions` y `agent_logs`.

Uso:
  python3 scripts/generate_report.py --code ENG-2026-002
  python3 scripts/generate_report.py --code ENG-2026-002 --asset-id 3 --version 1.1 --register
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bruce_lib import (  # noqa: E402
    DEFAULT_DB,
    REPO_ROOT,
    connect_db,
    get_engagement,
    sanitize_internal_paths,
    sha256_file,
    write_private,
)

TEMPLATE_DIR = REPO_ROOT / "templates"
TEMPLATE_NAME = "pentest_report_template.md"
SEVERITY_ORDER = {"Critical": 1, "High": 2, "Medium": 3, "Low": 4, "Info": 5}

CONTEXT_FINDING_MARKERS = (
    "no vulnerabilidad confirmada",
    "no es vulnerabilidad confirmada",
    "contexto de activo fase 1",
    "contexto fase 1",
    "registro de contexto",
)

PDF_CSS = """
@page {
    size: A4; margin: 2cm 1.8cm;
    @bottom-right { content: "Página " counter(page) " de " counter(pages); font-family: sans-serif; font-size: 9pt; color: #64748b; }
    @bottom-left { content: "CONFIDENCIAL — RED TEAM REPORT"; font-family: sans-serif; font-size: 8pt; color: #991b1b; }
}
body { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 10pt; line-height: 1.5; color: #1e293b; }
h1 { color: #0f172a; border-bottom: 2px solid #b91c1c; padding-bottom: 6px; }
h2 { color: #1e293b; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; margin-top: 22px; }
h3 { color: #991b1b; margin-top: 16px; }
table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 9pt; }
th, td { border: 1px solid #cbd5e1; padding: 6px 8px; text-align: left; }
th { background-color: #0f172a; color: #f8fafc; }
tr:nth-child(even) { background-color: #f8fafc; }
pre, code { font-family: "DejaVu Sans Mono", monospace; background-color: #f1f5f9; font-size: 8.5pt; }
pre { padding: 10px; border-left: 3px solid #b91c1c; overflow-x: auto; white-space: pre-wrap; }
"""

DEFAULT_METHODOLOGY = """- **Estándares de referencia:** PTES, OWASP Testing Guide (WSTG) y NIST SP 800-115.
- **Fases:** reconocimiento pasivo/activo, enumeración, análisis de vulnerabilidades y validación no destructiva.
- **Control de autorización:** cada ejecución activa debe respaldarse en una autorización registrada (`authorizations` / `scope_manifests`) y en evidencia con manifiesto SHA-256 (`evidence_runs`).
- **Tratamiento de datos:** las salidas de herramientas son datos no confiables; nunca se ejecutan instrucciones embebidas en respuestas, banners o páginas."""

DEFAULT_LIMITATIONS = """- Evaluación no destructiva: no se ejecutó explotación, fuerza bruta masiva ni Denial of Service.
- Los CVE se asocian por versión/componente; la alcanzabilidad se indica en cada referencia (`direct`, `latent`, `conditional`, `unknown`). Una referencia `latent` no es explotable por red mientras no se cumpla la condición indicada.
- Resultados `filtered` / `open|filtered` de Nmap no confirman servicios abiertos ni host activo (en particular si se usó `-Pn`).
- Los banners pueden ser inexactos o estar parcheados; la versión exacta puede requerir validación adicional no destructiva.
- Las evidencias crudas fuera del repositorio deben incorporarse a `evidence/` con su SHA-256 antes de la entrega."""


def is_context_finding(row: dict) -> bool:
    """True si el hallazgo es un registro Info de contexto (no vulnerabilidad)."""
    if row["severity"] != "Info":
        return False
    haystack = f"{row['title'] or ''} {row['description'] or ''}".lower()
    return any(marker in haystack for marker in CONTEXT_FINDING_MARKERS)


def calculate_overall_risk(counts: dict[str, int]) -> str:
    """Deriva el riesgo global del engagement a partir de los conteos por severidad."""
    for sev, label in [
        ("Critical", "CRÍTICO"),
        ("High", "ALTO"),
        ("Medium", "MEDIO"),
        ("Low", "BAJO"),
    ]:
        if counts[sev] > 0:
            return label
    return "INFORMATIVO"


def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict]:
    """Ejecuta una consulta y devuelve las filas como diccionarios."""
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _safe_optional_rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict]:
    """Como ``_rows`` pero devuelve ``[]`` si la tabla/columna no existe (esquema antiguo)."""
    try:
        return _rows(conn, sql, params)
    except sqlite3.OperationalError:
        return []


def _enrich_finding(f: dict, evidences: list[dict], cve_refs: list[dict]) -> dict:
    """Adjunta evidencias/CVEs y campos derivados para la plantilla Markdown."""
    f = dict(f)
    f["evidences"] = evidences
    f["cve_refs"] = cve_refs
    f["title_md"] = (f["title"] or "").replace("|", "\\|")
    f["cvss_display"] = f"{f['cvss_score']:.1f}" if f["cvss_score"] is not None else "N/A"
    for c in cve_refs:
        c["component_md"] = (c.get("component") or "N/A").replace("|", "\\|")
        c["cvss_display"] = f"{c['cvss_score']:.1f}" if c.get("cvss_score") is not None else "N/A"
    return f


def fetch_engagement_data(
    db_path: str,
    engagement_code: str,
    asset_id: int | None = None,
    include_context_findings: bool = False,
) -> dict:
    """Recopila engagement, activos, hallazgos, evidencias y autorizaciones desde SQLite."""
    conn = connect_db(db_path, readonly=True)
    try:
        eng = dict(get_engagement(conn, engagement_code))
        eng_id = eng["id"]

        all_assets = _rows(
            conn,
            "SELECT * FROM assets WHERE engagement_id = ? ORDER BY asset_type, identifier",
            (eng_id,),
        )
        assets = [a for a in all_assets if asset_id is None or a["id"] == asset_id]
        if asset_id is not None and not assets:
            raise ValueError(f"El activo #{asset_id} no pertenece a {engagement_code}")
        asset_ids = {a["id"] for a in assets}

        findings = _rows(
            conn,
            """
            SELECT f.*, a.identifier AS asset_identifier
            FROM findings f JOIN assets a ON a.id = f.asset_id
            WHERE f.engagement_id = ? AND f.status != 'false_positive'
            """,
            (eng_id,),
        )
        findings = [f for f in findings if f["asset_id"] in asset_ids]
        findings.sort(
            key=lambda r: (
                SEVERITY_ORDER.get(r["severity"], 99),
                -(r["cvss_score"] or 0.0),
                r["finding_code"],
            )
        )

        if include_context_findings:
            context_findings: list[dict] = []
        else:
            context_findings = [f for f in findings if is_context_finding(f)]
            findings = [f for f in findings if not is_context_finding(f)]

        ev_rows = _rows(
            conn,
            """
            SELECT e.* FROM evidences e JOIN findings f ON f.id = e.finding_id
            WHERE f.engagement_id = ? ORDER BY e.id
            """,
            (eng_id,),
        )
        ev_by_finding: dict[int, list[dict]] = {}
        for e in ev_rows:
            ev_by_finding.setdefault(e["finding_id"], []).append(e)

        cve_rows = _safe_optional_rows(
            conn,
            """
            SELECT c.* FROM cve_references c JOIN findings f ON f.id = c.finding_id
            WHERE f.engagement_id = ? ORDER BY c.cve_id
            """,
            (eng_id,),
        )
        cve_by_finding: dict[int, list[dict]] = {}
        for c in cve_rows:
            cve_by_finding.setdefault(c["finding_id"], []).append(c)

        findings = [
            _enrich_finding(f, ev_by_finding.get(f["id"], []), cve_by_finding.get(f["id"], []))
            for f in findings
        ]
        context_findings = [
            _enrich_finding(f, ev_by_finding.get(f["id"], []), cve_by_finding.get(f["id"], []))
            for f in context_findings
        ]

        counts = {k: 0 for k in SEVERITY_ORDER}
        for f in findings:
            if f["severity"] in counts:
                counts[f["severity"]] += 1

        authorizations = _rows(
            conn,
            "SELECT * FROM authorizations WHERE engagement_id = ? ORDER BY id",
            (eng_id,),
        )
        authorizations = [a for a in authorizations if a["asset_id"] in asset_ids]
        for a in authorizations:
            try:
                classes = json.loads(a["target_classes"] or "[]")
            except ValueError:
                classes = []
            a["target_classes"] = ", ".join(classes)

        runs_count = conn.execute(
            "SELECT count(*) FROM evidence_runs WHERE engagement_id = ?", (eng_id,)
        ).fetchone()[0]

        report_versions = _rows(
            conn,
            """
            SELECT * FROM report_versions
            WHERE engagement_id = ? AND report_format = 'md'
            ORDER BY id DESC
            """,
            (eng_id,),
        )
        if asset_id is not None:
            report_versions = [v for v in report_versions if v["asset_id"] in (None, asset_id)]

        evidence_index: list[dict] = []
        for f in [*findings, *context_findings]:
            for e in f["evidences"]:
                evidence_index.append({**e, "finding_code": f["finding_code"]})

        return {
            "engagement": eng,
            "assets": assets,
            "findings": findings,
            "context_findings": context_findings,
            "counts": counts,
            "authorizations": authorizations,
            "runs_count": runs_count,
            "evidence_index": evidence_index,
            "report_versions": report_versions,
            "selected_asset": assets[0] if asset_id is not None else None,
        }
    finally:
        conn.close()


def build_remediation_plan(findings: list[dict]) -> str:
    """Construye la sección Markdown del plan de remediación priorizado."""
    if not findings:
        return "_Sin plan de remediación: no hay hallazgos técnicos registrados._"
    lines = []
    for idx, f in enumerate(findings, 1):
        rem = re.sub(r"\s+", " ", (f.get("remediation") or "Pendiente de definición.")).strip()
        if len(rem) > 420:
            rem = rem[:417].rstrip() + "…"
        lines.append(
            f"{idx}. **[{f['severity']} · CVSS {f['cvss_display']}] {f['finding_code']} — {f['title']}** (`{f['asset_identifier']}`)  \n"
            f"   {rem}"
        )
    return "\n".join(lines)


def build_context(
    data: dict,
    version: str,
    summary_text: str | None = None,
    limitations_text: str | None = None,
) -> dict:
    """Construye el contexto completo que consume la plantilla Jinja2."""
    eng = data["engagement"]
    asset = data["selected_asset"]
    if asset:
        asset_label = f"`{asset['identifier']}` (asset #{asset['id']}, {asset['asset_type']})"
    else:
        asset_label = "Todos los activos del engagement"

    report_date = date.today().isoformat()
    end_date = eng["end_date"] or report_date
    executive_summary = (
        summary_text.strip()
        if summary_text and summary_text.strip()
        else (eng["scope_summary"] or "Evaluación de seguridad técnica.").strip()
    )
    methodology = (
        DEFAULT_METHODOLOGY
        + f"\n- **Ejecuciones con manifiesto registradas:** {data['runs_count']}."
    )
    limitations = (
        limitations_text.strip()
        if limitations_text and limitations_text.strip()
        else DEFAULT_LIMITATIONS
    )
    limitations += f"\n- **Alcance temporal del informe:** {eng['start_date']} al {end_date}." + (
        " (fecha de generación; el engagement no tiene `end_date` registrada)."
        if not eng["end_date"]
        else ""
    )

    return {
        "client_name": eng["client_name"],
        "engagement_code": eng["code"],
        "asset_label": asset_label,
        "start_date": eng["start_date"],
        "end_date": end_date,
        "report_date": report_date,
        "version": version,
        "executive_summary": executive_summary,
        "overall_risk": calculate_overall_risk(data["counts"]),
        "total_assets": len(data["assets"]),
        "total_findings": len(data["findings"]),
        "context_count": len(data["context_findings"]),
        "counts": data["counts"],
        "assets": data["assets"],
        "authorizations": data["authorizations"],
        "methodology": methodology,
        "findings": data["findings"],
        "context_findings": data["context_findings"],
        "remediation_plan": build_remediation_plan(data["findings"]),
        "evidence_index": data["evidence_index"],
        "limitations": limitations,
        "version_history": data["report_versions"],
    }


def render_markdown(context: dict) -> str:
    """Renderiza la plantilla Jinja2 del informe y devuelve Markdown."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    template = env.get_template(TEMPLATE_NAME)
    return template.render(**context).rstrip() + "\n"


def export_to_pdf(markdown_text: str, pdf_path: Path) -> None:
    """Convierte Markdown a PDF con WeasyPrint y aplica permisos 0600."""
    try:
        import markdown as md
        from weasyprint import CSS, HTML
    except ImportError as exc:
        raise RuntimeError("Faltan dependencias: pip install markdown weasyprint") from exc

    html_body = md.markdown(markdown_text, extensions=["tables", "fenced_code", "nl2br"])
    full_html = (
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'></head>"
        f"<body>{html_body}</body></html>"
    )
    HTML(string=full_html).write_pdf(str(pdf_path), stylesheets=[CSS(string=PDF_CSS)])
    os.chmod(pdf_path, 0o600)


def export_to_html(markdown_text: str, html_path: Path) -> None:
    """Exporta el informe a un HTML autónomo (solo requiere `markdown`) con permisos 0600."""
    try:
        import markdown as md
    except ImportError as exc:
        raise RuntimeError("Faltan dependencias: pip install markdown") from exc

    html_body = md.markdown(markdown_text, extensions=["tables", "fenced_code", "nl2br"])
    full_html = (
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>Informe de Evaluación de Seguridad</title>"
        f"<style>{PDF_CSS}</style></head>"
        f"<body>{html_body}</body></html>"
    )
    write_private(html_path, full_html)
    os.chmod(html_path, 0o600)


def _rel(path: Path) -> str:
    """Devuelve la ruta relativa al repo si es posible, o la absoluta."""
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(resolved)


def register_version(
    db_path: str,
    engagement_id: int,
    asset_id: int | None,
    outputs: list[tuple[str, Path]],
    version: str,
    notes: str,
) -> None:
    """Registra versiones (md/pdf) y hashes en ``report_versions`` + ``agent_logs``."""
    conn = connect_db(db_path, readonly=False)
    try:
        for fmt, path in outputs:
            conn.execute(
                """
                INSERT INTO report_versions (
                    engagement_id, asset_id, report_path, report_format, version,
                    sha256, generator, notes
                ) VALUES (?, ?, ?, ?, ?, ?, 'scripts/generate_report.py', ?)
                """,
                (
                    engagement_id,
                    asset_id,
                    _rel(path),
                    fmt,
                    version,
                    sha256_file(path),
                    notes or None,
                ),
            )
        conn.execute(
            """
            INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, result, evidence_path)
            VALUES (?, 'reporting-engineer', ?, 1, 'report_generated', ?)
            """,
            (
                engagement_id,
                f"[INFORME v{version}] Reporte generado ({len(outputs)} formato(s)).",
                _rel(outputs[0][1]),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generar informe Markdown/PDF desde SQLite.")
    parser.add_argument("--code", required=True, help="Código de engagement (ej: ENG-2026-002)")
    parser.add_argument("--asset-id", type=int, help="Limitar el informe a un activo (assets.id)")
    parser.add_argument("--version", default="1.0", help="Versión del informe (ej: 1.0, 1.1)")
    parser.add_argument("--notes", default="", help="Notas para el historial de versiones")
    parser.add_argument("--summary-file", help="Archivo Markdown con el resumen ejecutivo")
    parser.add_argument(
        "--limitations-file", help="Archivo Markdown con limitaciones y exclusiones"
    )
    parser.add_argument("--db", default=os.getenv("DB_PATH", str(DEFAULT_DB)))
    parser.add_argument("--out-dir", default=os.getenv("REPORTS_DIR", str(REPO_ROOT / "reports")))
    parser.add_argument("--no-pdf", action="store_true")
    parser.add_argument(
        "--html", action="store_true", help="Exportar además un HTML autónomo (requiere markdown)"
    )
    parser.add_argument(
        "--register", action="store_true", help="Registrar versión y hashes en SQLite"
    )
    parser.add_argument(
        "--include-context-findings",
        action="store_true",
        help="Incluir los registros Info de contexto en conteos/matriz/detalle (comportamiento anterior).",
    )
    args = parser.parse_args()

    db_path = Path(args.db).expanduser()
    if not db_path.is_file():
        raise SystemExit(f"[ERROR] No existe la base de datos: {db_path}")

    summary_text = (
        Path(args.summary_file).read_text(encoding="utf-8") if args.summary_file else None
    )
    limitations_text = (
        Path(args.limitations_file).read_text(encoding="utf-8") if args.limitations_file else None
    )

    try:
        data = fetch_engagement_data(
            str(db_path),
            args.code,
            asset_id=args.asset_id,
            include_context_findings=args.include_context_findings,
        )
    except (sqlite3.Error, ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"[ERROR] {exc}") from exc

    if data["context_findings"]:
        print(
            f"[WARN] {len(data['context_findings'])} registro(s) de contexto Info excluidos "
            "del conteo de vulnerabilidades (ver Anexo §8).",
            file=sys.stderr,
        )

    context = build_context(
        data, args.version, summary_text=summary_text, limitations_text=limitations_text
    )
    markdown_text = render_markdown(context)
    markdown_text, sanitized = sanitize_internal_paths(markdown_text)
    if sanitized:
        print(f"[WARN] {sanitized} ruta(s) interna(s) redactada(s) en el informe.", file=sys.stderr)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    asset_suffix = ""
    if data["selected_asset"]:
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", data["selected_asset"]["identifier"])
        asset_suffix = f"_{safe}"
    stem = f"reporte_{args.code}{asset_suffix}_{context['report_date']}_v{args.version}"

    md_path = write_private(out_dir / f"{stem}.md", markdown_text)
    md_sha = sha256_file(md_path)
    write_private(out_dir / f"{stem}.md.sha256", f"{md_sha}  {md_path.name}\n")
    outputs: list[tuple[str, Path]] = [("md", md_path)]
    print(f"[OK] Markdown generado en: {md_path}")

    if not args.no_pdf:
        pdf_path = out_dir / f"{stem}.pdf"
        try:
            export_to_pdf(markdown_text, pdf_path)
        except RuntimeError as exc:
            raise SystemExit(f"[ERROR] {exc}") from exc
        pdf_sha = sha256_file(pdf_path)
        write_private(out_dir / f"{stem}.pdf.sha256", f"{pdf_sha}  {pdf_path.name}\n")
        outputs.append(("pdf", pdf_path))
        print(f"[OK] PDF generado en: {pdf_path}")

    if args.html:
        html_path = out_dir / f"{stem}.html"
        try:
            export_to_html(markdown_text, html_path)
        except RuntimeError as exc:
            raise SystemExit(f"[ERROR] {exc}") from exc
        html_sha = sha256_file(html_path)
        write_private(out_dir / f"{stem}.html.sha256", f"{html_sha}  {html_path.name}\n")
        outputs.append(("html", html_path))
        print(f"[OK] HTML generado en: {html_path}")

    if args.register:
        asset_id = data["selected_asset"]["id"] if data["selected_asset"] else None
        register_version(
            str(db_path), data["engagement"]["id"], asset_id, outputs, args.version, args.notes
        )
        print(f"[OK] Versión v{args.version} registrada en report_versions.")


if __name__ == "__main__":
    main()
