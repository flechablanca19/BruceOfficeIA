#!/usr/bin/env python3
"""Genera el informe OSINT (Markdown + PDF) desde `osint_sources` / `osint_findings`.

Plantilla: `templates/osint_report_template.md` (Jinja2).
Solo lectura por defecto; `--register` registra la versión en `report_versions`.

Uso:
  python3 scripts/generate_osint_report.py --code ENG-2026-002 --asset-id 3 --register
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
from generate_report import export_to_pdf  # noqa: E402

TEMPLATE_DIR = REPO_ROOT / "templates"
TEMPLATE_NAME = "osint_report_template.md"

DEFAULT_RECOMMENDATIONS = """- Re-consultar las fuentes antes de cualquier decisión: los datos de terceros caducan.
- No tratar puertos/CPE/CVE de inventarios pasivos de ASN o rango como servicios verificados del activo.
- Validar cualquier exposición con una fase activa autorizada y no destructiva (`scripts/authorize.py` + `scripts/run_evidence.py`).
- Mantener la separación entre `osint_findings` (no verificados) y `findings` (verificados con evidencia)."""


def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict]:
    """Ejecuta una consulta y devuelve las filas como diccionarios."""
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def _rel(path: Path) -> str:
    """Devuelve la ruta relativa al repo si es posible, o la absoluta."""
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(resolved)


def fetch_data(db_path: str, code: str, asset_id: int | None) -> dict:
    """Recopila fuentes, afirmaciones OSINT, autorizaciones y versiones desde SQLite."""
    conn = connect_db(db_path, readonly=True)
    try:
        eng = dict(get_engagement(conn, code))
        assets = _rows(
            conn,
            "SELECT * FROM assets WHERE engagement_id = ? ORDER BY id",
            (eng["id"],),
        )
        selected = [a for a in assets if asset_id is None or a["id"] == asset_id]
        if asset_id is not None and not selected:
            raise ValueError(f"El activo #{asset_id} no pertenece a {code}")
        asset_ids = {a["id"] for a in selected}

        sources = _rows(
            conn,
            """
            SELECT s.*, a.identifier AS asset_identifier
            FROM osint_sources s LEFT JOIN assets a ON a.id = s.asset_id
            WHERE s.engagement_id = ?
            ORDER BY s.id
            """,
            (eng["id"],),
        )
        sources = [s for s in sources if asset_id is None or s["asset_id"] == asset_id]

        findings = _rows(
            conn,
            """
            SELECT f.*, s.source_name FROM osint_findings f
            JOIN osint_sources s ON s.id = f.source_id
            WHERE f.engagement_id = ? ORDER BY f.id
            """,
            (eng["id"],),
        )
        findings = [f for f in findings if asset_id is None or f["asset_id"] == asset_id]

        auths = _rows(
            conn,
            "SELECT * FROM authorizations WHERE engagement_id = ? ORDER BY id",
            (eng["id"],),
        )
        auths = [a for a in auths if a["asset_id"] in asset_ids]
        for a in auths:
            try:
                a["target_classes"] = ", ".join(json.loads(a["target_classes"] or "[]"))
            except ValueError:
                a["target_classes"] = ""

        versions = _rows(
            conn,
            "SELECT * FROM report_versions WHERE engagement_id = ? AND report_format = 'md' ORDER BY id DESC",
            (eng["id"],),
        )
        versions = [
            v
            for v in versions
            if Path(v["report_path"]).name.startswith("osint_")
            and (asset_id is None or v["asset_id"] in (None, asset_id))
        ]
        return {
            "engagement": eng,
            "assets": selected,
            "sources": sources,
            "findings": findings,
            "authorizations": auths,
            "versions": versions,
        }
    finally:
        conn.close()


def render_markdown(context: dict) -> str:
    """Renderiza la plantilla Jinja2 del informe OSINT y devuelve Markdown."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=False,
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
    )
    return env.get_template(TEMPLATE_NAME).render(**context).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generar informe OSINT desde SQLite.")
    parser.add_argument("--code", required=True)
    parser.add_argument("--asset-id", type=int)
    parser.add_argument("--version", default="1.0")
    parser.add_argument("--notes", default="")
    parser.add_argument("--summary-file")
    parser.add_argument("--recommendations-file")
    parser.add_argument("--db", default=os.getenv("DB_PATH", str(DEFAULT_DB)))
    parser.add_argument("--out-dir", default=os.getenv("REPORTS_DIR", str(REPO_ROOT / "reports")))
    parser.add_argument("--no-pdf", action="store_true")
    parser.add_argument("--register", action="store_true")
    args = parser.parse_args()

    if not Path(args.db).is_file():
        raise SystemExit(f"[ERROR] No existe la base de datos: {args.db}")
    try:
        data = fetch_data(args.db, args.code, args.asset_id)
    except (sqlite3.Error, ValueError, FileNotFoundError) as exc:
        raise SystemExit(f"[ERROR] {exc}") from exc

    if not data["sources"] and not data["findings"]:
        print("[WARN] No hay fuentes OSINT registradas para este alcance.", file=sys.stderr)

    selected = data["assets"][0] if args.asset_id is not None else None
    asset_identifier = selected["identifier"] if selected else "Todos los activos"
    asset_id_value = selected["id"] if selected else None
    generated_at = date.today().isoformat()

    summary_text = (
        Path(args.summary_file).read_text(encoding="utf-8").strip()
        if args.summary_file
        else (
            f"Recolección pasiva de inteligencia de fuentes abiertas sobre `{asset_identifier}`. "
            "Los datos provienen exclusivamente de servicios de terceros y se presentan con su procedencia, "
            "fecha de consulta y confianza. Ninguna afirmación OSINT se considera servicio verificado del activo."
        )
    )
    recommendations = (
        Path(args.recommendations_file).read_text(encoding="utf-8").strip()
        if args.recommendations_file
        else DEFAULT_RECOMMENDATIONS
    )

    if data["authorizations"]:
        auth_lines = "\n".join(
            f"- `{a['auth_code']}` — Objetivo `{a['target']}` · Clases `{a['target_classes']}` · "
            f"Vigencia {a['valid_from']} → {a['valid_until']} · Estado **{a['status']}** · Ref: {a['approval_ref']}"
            for a in data["authorizations"]
        )
    else:
        auth_lines = (
            "- Sin autorizaciones registradas para este alcance; solo aplica recolección pasiva."
        )
    scope_block = (
        f"- **Engagement:** `{data['engagement']['code']}`\n"
        f"- **Activo:** `{asset_identifier}`\n"
        "- **Naturaleza:** OSINT pasivo; no se contactó al objetivo.\n"
        "- **Autorizaciones registradas:**\n"
        f"{auth_lines}"
    )

    context = {
        "engagement_code": data["engagement"]["code"],
        "asset_identifier": asset_identifier,
        "asset_id": asset_id_value if asset_id_value is not None else "todos",
        "generated_at": generated_at,
        "version": args.version,
        "executive_summary": summary_text,
        "scope_block": scope_block,
        "recommendations": recommendations,
        "sources": data["sources"],
        "findings": data["findings"],
        "total_sources": len(data["sources"]),
        "total_findings": len(data["findings"]),
        "passive_sources": len([s for s in data["sources"] if s["source_type"] == "passive"]),
        "active_sources": len([s for s in data["sources"] if s["source_type"] == "active"]),
        "version_history": data["versions"],
    }
    markdown_text = render_markdown(context)
    markdown_text, sanitized = sanitize_internal_paths(markdown_text)
    if sanitized:
        print(
            f"[WARN] {sanitized} ruta(s) interna(s) redactada(s) en el informe OSINT.",
            file=sys.stderr,
        )

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = ""
    if selected:
        suffix = "_" + re.sub(r"[^A-Za-z0-9._-]+", "_", selected["identifier"])
    stem = f"osint_{args.code}{suffix}_{generated_at}_v{args.version}"

    md_path = write_private(out_dir / f"{stem}.md", markdown_text)
    md_sha = sha256_file(md_path)
    write_private(out_dir / f"{stem}.md.sha256", f"{md_sha}  {md_path.name}\n")
    outputs: list[tuple[str, Path]] = [("md", md_path)]
    print(f"[OK] Markdown OSINT generado en: {md_path}")

    if not args.no_pdf:
        pdf_path = out_dir / f"{stem}.pdf"
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        export_to_pdf(markdown_text, pdf_path)
        pdf_sha = sha256_file(pdf_path)
        write_private(out_dir / f"{stem}.pdf.sha256", f"{pdf_sha}  {pdf_path.name}\n")
        outputs.append(("pdf", pdf_path))
        print(f"[OK] PDF OSINT generado en: {pdf_path}")

    if args.register:
        conn = connect_db(args.db, readonly=False)
        try:
            for fmt, path in outputs:
                conn.execute(
                    """
                    INSERT INTO report_versions (
                        engagement_id, asset_id, report_path, report_format, version,
                        sha256, generator, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, 'scripts/generate_osint_report.py', ?)
                    """,
                    (
                        data["engagement"]["id"],
                        asset_id_value,
                        _rel(path),
                        fmt,
                        args.version,
                        sha256_file(path),
                        args.notes or None,
                    ),
                )
            conn.execute(
                """
                INSERT INTO agent_logs (engagement_id, agent_name, action_summary, approved_by_user, result, evidence_path)
                VALUES (?, 'reporting-engineer', ?, 1, 'osint_report_generated', ?)
                """,
                (
                    data["engagement"]["id"],
                    f"[INFORME-OSINT v{args.version}] Informe OSINT generado ({len(outputs)} formato(s)).",
                    _rel(outputs[0][1]),
                ),
            )
            conn.commit()
        finally:
            conn.close()
        print(f"[OK] Versión v{args.version} registrada en report_versions.")


if __name__ == "__main__":
    main()
