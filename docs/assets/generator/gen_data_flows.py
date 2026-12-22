"""Genera data-model, reporting-pipeline, quality-pipeline y bridge-architecture."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diagram_lib import *  # noqa: F403

OUT = Path(__file__).resolve().parent.parent / "diagrams"

KINDS = {
    "PK": ("#FEF3C7", "#B45309"),
    "FK": ("#DBEAFE", "#2563EB"),
    "UQ": ("#EDE9FE", "#7C3AED"),
    "IDX": ("#CCFBF1", "#0F766E"),
}


def vlabel(x: float, y: float, text: str, size: float = 8.2, color: str = FAINT) -> str:
    return (f'<text x="{x}" y="{y}" transform="rotate(-90 {x} {y})" font-family="{MONO}" '
            f'font-size="{size}" font-weight="700" fill="{color}" text-anchor="middle">{esc(text)}</text>')


def er_table(s: list[str], x: float, y: float, w: float, name: str, accent: str,
             rows: list[tuple[str, str, str]]) -> float:
    h = 36 + len(rows) * 22 + 8
    s.append(panel(x, y, w, h, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=True))
    s.append(f'<rect x="{x}" y="{y}" width="{w}" height="36" rx="12" fill="{accent}"/>')
    s.append(f'<rect x="{x}" y="{y + 18}" width="{w}" height="18" fill="{accent}"/>')
    s.append(t(x + 14, y + 24, name, size=13, weight=800, fill="#FFFFFF", mono=True))
    s.append(t(x + w - 12, y + 23, f"{len(rows)} cols", size=8.5, weight=700, fill="#FFFFFF",
               anchor="end", opacity=0.7))
    for i, (kind, col, typ) in enumerate(rows):
        ry = y + 36 + i * 22
        if i > 0:
            s.append(f'<line x1="{x + 10}" y1="{ry}" x2="{x + w - 10}" y2="{ry}" stroke="#F1F5F9" stroke-width="1"/>')
        if kind:
            kf, kc = KINDS[kind]
            s.append(f'<rect x="{x + 12}" y="{ry + 3}" width="28" height="16" rx="5" fill="{kf}"/>')
            s.append(t(x + 26, ry + 15, kind, size=7.6, weight=800, fill=kc, anchor="middle"))
        s.append(t(x + 48, ry + 15, col, size=9.6, weight=600 if kind else 500, fill=INK, mono=True))
        s.append(t(x + w - 12, ry + 15, typ, size=8.2, weight=500, fill="#94A3B8", anchor="end", mono=True))
    return y + h


def data_model() -> str:
    w, h = 1800, 1320
    s = [doc(w, h, "DATOS · ESQUEMA SQLITE v2", "Modelo relacional: 12 tablas, integridad y trazabilidad",
             "Esquema v2 en db/schema.sql · PRAGMA foreign_keys = ON en cada conexión · migraciones aditivas e idempotentes.",
             "DIAGRAMA · DATA-MODEL", "docs/assets/diagrams/data-model.svg")]
    cx = [50, 464, 912, 1360]
    cw = [366, 400, 400, 390]
    top = 150
    gap = 40

    # Column 1
    y = top
    eng_bot = er_table(s, cx[0], y, cw[0], "engagements", "#1E293B", [
        ("PK", "id", "INTEGER"), ("UQ", "code", "TEXT"), ("", "client_name", "TEXT"),
        ("", "scope_summary", "TEXT"), ("", "start_date", "TEXT"), ("", "end_date", "TEXT"),
        ("", "status", "TEXT"), ("", "created_at", "TEXT"),
    ])
    y = eng_bot + gap
    rv_top = y
    rv_bot = er_table(s, cx[0], y, cw[0], "report_versions", "#059669", [
        ("PK", "id", "INTEGER"), ("FK", "engagement_id", "INTEGER"), ("FK", "asset_id", "INTEGER"),
        ("", "report_path", "TEXT"), ("", "report_format", "TEXT"), ("", "version", "TEXT"),
        ("", "sha256", "TEXT"), ("", "generated_at", "TEXT"), ("", "generator", "TEXT"),
    ])
    y = rv_bot + gap
    al_top = y
    al_bot = er_table(s, cx[0], y, cw[0], "agent_logs", "#475569", [
        ("PK", "id", "INTEGER"), ("FK", "engagement_id", "INTEGER"), ("", "agent_name", "TEXT"),
        ("", "action_summary", "TEXT"), ("", "approved_by_user", "INTEGER"),
        ("", "authorization_id", "INTEGER"), ("", "target", "TEXT"), ("", "command", "TEXT"),
        ("", "result", "TEXT"), ("", "created_at", "TEXT"),
    ])

    # Column 2
    y = top
    assets_bot = er_table(s, cx[1], y, cw[1], "assets", "#2563EB", [
        ("PK", "id", "INTEGER"), ("FK", "engagement_id", "INTEGER"), ("", "identifier", "TEXT"),
        ("", "asset_type", "TEXT"), ("", "os_or_stack", "TEXT"), ("", "notes", "TEXT"),
        ("", "created_at", "TEXT"),
    ])
    y = assets_bot + gap
    auth_top = y
    auth_bot = er_table(s, cx[1], y, cw[1], "authorizations", "#DC2626", [
        ("PK", "id", "INTEGER"), ("UQ", "auth_code", "TEXT"), ("FK", "engagement_id", "INTEGER"),
        ("FK", "asset_id", "INTEGER"), ("", "target", "TEXT"), ("", "target_classes", "TEXT"),
        ("", "allowed_tools", "TEXT"), ("", "scope_summary", "TEXT"), ("", "approval_ref", "TEXT"),
        ("", "valid_from / valid_until", "TEXT"), ("", "body_sha256", "TEXT"), ("", "status", "TEXT"),
    ])
    y = auth_bot + gap
    sm_top = y
    sm_bot = er_table(s, cx[1], y, cw[1], "scope_manifests", "#D97706", [
        ("PK", "id", "INTEGER"), ("FK", "authorization_id", "INTEGER"),
        ("FK", "engagement_id", "INTEGER"), ("", "manifest_json", "TEXT"),
        ("", "manifest_sha256", "TEXT"), ("", "created_at", "TEXT"),
    ])
    y = sm_bot + gap
    er_top = y
    er_bot = er_table(s, cx[1], y, cw[1], "evidence_runs", "#0891B2", [
        ("PK", "id", "INTEGER"), ("UQ", "run_id", "TEXT"), ("FK", "engagement_id", "INTEGER"),
        ("FK", "authorization_id", "INTEGER"), ("", "target", "TEXT"), ("", "tool", "TEXT"),
        ("", "command", "TEXT"), ("", "exit_code", "INTEGER"),
        ("", "started_at / finished_at", "TEXT"), ("", "manifest_path", "TEXT"),
        ("", "manifest_sha256", "TEXT"),
    ])

    # Column 3
    y = top
    fnd_bot = er_table(s, cx[2], y, cw[2], "findings", "#7C3AED", [
        ("PK", "id", "INTEGER"), ("FK", "engagement_id", "INTEGER"), ("FK", "asset_id", "INTEGER"),
        ("UQ", "finding_code", "TEXT"), ("", "title", "TEXT"), ("", "severity", "TEXT"),
        ("", "cvss_score / cvss_vector", "TEXT"), ("", "cwe_id", "TEXT"), ("", "status", "TEXT"),
        ("", "verified_by / verified_at", "TEXT"),
    ])
    y = fnd_bot + gap
    ev_top = y
    ev_bot = er_table(s, cx[2], y, cw[2], "evidences", "#8B5CF6", [
        ("PK", "id", "INTEGER"), ("FK", "finding_id", "INTEGER"), ("", "file_path", "TEXT"),
        ("", "evidence_type", "TEXT"), ("", "sha256_hash", "TEXT"), ("", "tool / target", "TEXT"),
        ("", "collected_at", "TEXT"), ("", "verified", "INTEGER"),
    ])
    y = ev_bot + gap
    cve_top = y
    cve_bot = er_table(s, cx[2], y, cw[2], "cve_references", "#DB2777", [
        ("PK", "id", "INTEGER"), ("FK", "finding_id", "INTEGER"), ("", "cve_id", "TEXT"),
        ("", "component", "TEXT"), ("", "verified_source", "TEXT"), ("", "cvss_score", "REAL"),
        ("", "reachability", "TEXT"), ("UQ", "UNIQUE (finding_id, cve_id)", ""),
    ])

    # Column 4
    y = top
    os_bot = er_table(s, cx[3], y, cw[3], "osint_sources", "#0891B2", [
        ("PK", "id", "INTEGER"), ("FK", "engagement_id", "INTEGER"), ("FK", "asset_id", "INTEGER"),
        ("", "source_name", "TEXT"), ("", "source_url", "TEXT"), ("", "query", "TEXT"),
        ("", "source_type", "TEXT"), ("", "retrieved_at", "TEXT"), ("", "raw_file_path", "TEXT"),
        ("", "raw_sha256", "TEXT"), ("", "confidence", "TEXT"),
    ])
    y = os_bot + gap
    of_top = y
    of_bot = er_table(s, cx[3], y, cw[3], "osint_findings", "#0D9488", [
        ("PK", "id", "INTEGER"), ("FK", "source_id", "INTEGER"), ("FK", "engagement_id", "INTEGER"),
        ("FK", "asset_id", "INTEGER"), ("", "category", "TEXT"), ("", "claim", "TEXT"),
        ("", "value", "TEXT"), ("", "confidence", "TEXT"), ("", "verified", "INTEGER"),
    ])

    # ---- Connectors ----
    def lab(x, y, text, anchor="start"):
        s.append(t(x, y, text, size=8.2, weight=800, fill=FAINT, anchor=anchor, mono=True))

    # engagements -> assets
    s.append(arrow(cx[0] + cw[0], 230, cx[1] - 2, 230, "slate"))
    lab(cx[0] + cw[0] + 6, 222, "1"); lab(cx[1] - 14, 222, "N")
    # engagements -> authorizations
    s.append(poly([(cx[0] + cw[0], 330), (438, 330), (438, 470), (cx[1] - 2, 470)], "slate"))
    lab(422, 322, "1", "end"); lab(444, 462, "N")
    # engagements -> report_versions
    s.append(arrow(233, eng_bot, 233, rv_top - 2, "slate"))
    lab(240, eng_bot + 16, "1"); lab(240, rv_top - 6, "N")
    # authorizations -> scope_manifests
    s.append(arrow(664, auth_bot, 664, sm_top - 2, "slate"))
    lab(672, auth_bot + 16, "1"); lab(672, sm_top - 6, "N")
    # assets -> authorizations
    s.append(arrow(664, assets_bot, 664, auth_top - 2, "slate"))
    lab(672, assets_bot + 16, "1"); lab(672, auth_top - 6, "N")
    # assets -> findings
    s.append(arrow(cx[1] + cw[1], 250, cx[2] - 2, 250, "slate"))
    lab(cx[1] + cw[1] + 6, 242, "1"); lab(cx[2] - 14, 242, "N")
    # engagements -> findings + osint_sources (trunk)
    trunk_y = 128
    s.append(poly([(300, top), (300, trunk_y), (1555, trunk_y)], "slate", arrow_end=False))
    s.append(arrow(1112, trunk_y, 1112, top - 2, "slate"))
    s.append(arrow(1555, trunk_y, 1555, top - 2, "slate"))
    lab(308, top - 8, "1"); lab(1120, 142, "N"); lab(1563, 142, "N")
    # engagements -> evidence_runs (lane 448)
    s.append(poly([(cx[0] + cw[0], 310), (448, 310), (448, 1118), (cx[1] - 2, 1118)], "slate"))
    lab(424, 302, "1", "end"); lab(454, 1110, "N", "end")
    # engagements -> agent_logs (dashed left lane)
    s.append(poly([(cx[0], 320), (28, 320), (28, 820), (cx[0] - 2, 820)], "slate", dash="6 6"))
    vlabel(20, 600, "0..N · SET NULL", 7.8)
    # authorizations -> evidence_runs (dashed lane 888)
    s.append(poly([(cx[1] + cw[1], 620), (888, 620), (888, 1160), (cx[1] + cw[1] + 2, 1160)],
                  "slate", dash="6 6"))
    lab(872, 612, "1", "end")
    vlabel(902, 900, "0..N · SET NULL", 7.8)
    # findings -> evidences
    s.append(arrow(1112, fnd_bot, 1112, ev_top - 2, "slate"))
    lab(1120, fnd_bot + 16, "1"); lab(1120, ev_top - 6, "N")
    # findings -> cve_references (lane 1336)
    s.append(poly([(cx[2] + cw[2], 380), (1336, 380), (1336, 820), (cx[2] + cw[2] + 2, 820)], "slate"))
    lab(1320, 372, "1", "end"); lab(1342, 812, "N")
    # osint_sources -> osint_findings
    s.append(arrow(1555, os_bot, 1555, of_top - 2, "slate"))
    lab(1563, os_bot + 16, "1"); lab(1563, of_top - 6, "N")

    # ---- Info cards ----
    # Legend col 1
    lx, ly, lw, lh = cx[0], al_bot + 48, cw[0], 246
    s.append(panel(lx, ly, lw, lh, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=False))
    s.append(section_label(lx + 16, ly + 26, "Convenciones", "slate"))
    kx = lx + 16
    for kind in ("PK", "FK", "UQ"):
        kf, kc = KINDS[kind]
        s.append(f'<rect x="{kx}" y="{ly + 38}" width="28" height="16" rx="5" fill="{kf}"/>')
        s.append(t(kx + 14, ly + 50, kind, size=7.6, weight=800, fill=kc, anchor="middle"))
        kx += 36
    s.append(t(kx + 4, ly + 50, "clave primaria · foránea · único", size=9.4, fill=MUTED))
    legend_lines = [
        "Línea continua: relación 1:N con FK obligatoria.",
        "Línea discontinua: FK opcional ON DELETE SET NULL.",
        "CASCADE al borrar engagement: assets, authorizations,",
        "  findings, cve_references, osint_*, report_versions,",
        "  evidence_runs y scope_manifests.",
        "CASCADE al borrar finding: evidences y cve_references.",
        "FK opcionales (SET NULL) sin línea para evitar cruces:",
        "  assets → osint_sources / osint_findings / report_versions.",
        "agent_logs.authorization_id es referencia lógica sin FK.",
    ]
    s.append(lines(lx + 16, ly + 78, legend_lines, size=9.3, lh=16.2, fill=MUTED))

    # Integrity card col 3
    ix, iy, iw, ih = cx[2], cve_bot + 40, cw[2], 214
    s.append(panel(ix, iy, iw, ih, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=False))
    s.append(section_label(ix + 16, iy + 26, "Integridad y migraciones", "violet"))
    s.append(lines(ix + 16, iy + 54, [
        "• db/schema.sql es la fuente de verdad (esquema v2).",
        "• Cambios aditivos e idempotentes con migrate_db.py;",
        "  revisar siempre con --dry-run antes de aplicar.",
        "• Índices clave: assets(engagement_id, identifier) único;",
        "  findings(engagement_id / asset_id); evidences(finding_id);",
        "  authorizations(engagement_id, status); report_versions.",
        "• Fechas ISO-8601 UTC · secretos y rutas internas redactados",
        "  antes de persistir (bruce_lib.redact_secrets).",
        "• Repositorio local db/redteam.db ignorado por git (*.db).",
    ], size=9.5, lh=16.8, fill=MUTED))

    # OSINT trust card col 4
    ox, oy, ow, oh = cx[3], of_bot + 40, cw[3], 170
    s.append(panel(ox, oy, ow, oh, fill="#F0FDFA", stroke="#99F6E4", rx=12, shadow=False))
    s.append(section_label(ox + 16, oy + 26, "Frontera de confianza · OSINT", "cyan"))
    s.append(lines(ox + 16, oy + 54, [
        "osint_findings.verified = 0 por defecto:",
        "afirmaciones de terceros con nivel de confidence.",
        "findings: solo hallazgos verificados con evidencia.",
        "Nunca se mezclan en conteos, matriz ni detalle.",
    ], size=9.8, lh=19, fill=MUTED))
    s.append(t(ox + 16, oy + 146, "Ver docs/DATABASE.md §3.10–3.11", size=9.2, fill=FAINT, italic=True))

    s.append(close_svg(w, h, "docs/assets/diagrams/data-model.svg", "BruceOfficeV1.0 · Base de datos"))
    return "".join(s)


def reporting_pipeline() -> str:
    w, h = 1600, 780
    s = [doc(w, h, "INFORMES · PIPELINE", "Del dato en SQLite al entregable validado",
             "Render reproducible con Jinja2, exportación opcional a PDF, validación pre-entrega y registro de hashes.",
             "DIAGRAMA · REPORTING", "docs/assets/diagrams/reporting-pipeline.svg")]
    s.append(section_label(46, 148, "Generación y validación", "emerald"))
    y, ch = 164, 174
    top = [
        (46, 220, "DB", "cyan", "SQLite · solo lectura", ["findings verificados", "evidences + SHA-256", "cve_references", "assets · authorizations"]),
        (302, 268, "GEN", "emerald", "generate_report.py", ["Jinja2 → Markdown", "WeasyPrint → PDF (opcional)", "redacta rutas internas", "escribe sidecar .sha256"]),
        (606, 252, "MD", "blue", "reports/", ["reporte_<ENG>_<fecha>_vX.md", "reporte_*.pdf (opcional)", "sidecar .sha256", "permisos 0600"]),
        (894, 268, "VAL", "violet", "validate_report.py", ["secciones §1–§9", "CVSS v3.1 recalculado", "CVE / finding ↔ SQLite", "secretos · rutas internas"]),
        (1198, 310, "OK", "emerald", "Informe validado", ["apto para entrega", "hash en report_versions", "reproducible desde SQLite", "CVSS coherente con el vector"]),
    ]
    for x, cw, mono, col, title, body in top:
        s.append(panel(x, y, cw, ch, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
        s.append(tile(x + 14, y + 14, 38, mono, COLORS[col], font_size=10.5 if len(mono) > 2 else 14, rx=10))
        s.append(t(x + 62, y + 34, title, size=14, weight=800))
        s.append(lines(x + 16, y + 78, body, size=10.1, lh=19, fill=MUTED))
        if mono == "GEN":
            svg, _ = chip(x + 16, y + ch - 34, "--register → report_versions", TINTS["emerald"], COLORS["emerald"], size=9.2, h=22)
            s.append(svg)
        elif mono == "VAL":
            svg, _ = chip(x + 16, y + ch - 34, "exit 0 = válido", TINTS["violet"], COLORS["violet"], size=9.2, h=22)
            s.append(svg)
        elif mono == "OK":
            svg, _ = chip(x + 16, y + ch - 34, "sin secretos", TINTS["emerald"], COLORS["emerald"], size=9.2, h=22)
            s.append(svg)
    for x1, x2 in [(266, 300), (570, 604), (858, 892), (1162, 1196)]:
        s.append(arrow(x1, y + ch / 2, x2, y + ch / 2, "slate"))
    s.append(arrow(1028, y + ch, 1028, 376, "violet"))

    # OSINT panel
    s.append(panel(46, 378, 742, 166, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 404, "Vía OSINT · separada", "cyan"))
    os_boxes = [
        (66, 214, "SRC", "osint_sources", ["+ osint_findings", "verified = 0"]),
        (310, 232, "OS", "generate_osint_report.py", ["Markdown / PDF", "--register → hash"]),
        (572, 196, "RP", "Informe OSINT", ["procedencia + confidence", "no mezcla con findings"]),
    ]
    for bx, bw, mono, title, body in os_boxes:
        by = 420
        s.append(panel(bx, by, bw, 104, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(tile(bx + 10, by + 10, 28, mono, COLORS["cyan"] if mono != "RP" else COLORS["emerald"],
                      font_size=8.6 if len(mono) > 2 else 10.5, rx=7))
        s.append(t(bx + 46, by + 28, title, size=10.2 if len(title) > 18 else 12, weight=800,
                   mono=len(title) > 18))
        s.append(lines(bx + 12, by + 60, body, size=9.4, lh=16, fill=MUTED))
    s.append(arrow(280, 472, 308, 472, "cyan"))
    s.append(arrow(542, 472, 570, 472, "cyan"))

    # Checklist panel
    s.append(panel(812, 378, 742, 166, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(834, 404, "Checklist de validación", "violet"))
    checks = [
        "Secciones obligatorias §1–§9 presentes",
        "CVSS declarado == puntuación del vector v3.1",
        "CVE y findings referenciados existen en SQLite",
        "Sin secretos ni rutas internas en el texto",
    ]
    for i, item in enumerate(checks):
        col_idx, row_idx = i % 2, i // 2
        x = 834 + col_idx * 352
        yy = 430 + row_idx * 44
        s.append(num_badge(x + 11, yy + 9, 10, "✓", COLORS["emerald"], size=11))
        s.append(t(x + 30, yy + 13, item, size=10.4, weight=600, fill=INK))
    s.append(t(834, 526, "Cualquier fallo → exit ≠ 0 y el informe no se entrega. Validación con --strict para CI.",
               size=9.8, fill=FAINT, italic=True))

    # Bottom retention strip
    s.append(panel(46, 566, 1508, 126, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 594, "Retención y verificación continua", "amber"))
    steps = [
        ("emerald", "DB", "report_versions", "Una versión vigente por informe lógico; hash y metadatos."),
        ("amber", "PR", "prune_reports.py", "Dry-run por defecto; --apply elimina obsoletos y registra en agent_logs."),
        ("cyan", "OK", "verify_evidence.py", "Revalida hashes de informes y sidecars después de la poda."),
    ]
    bw = 480
    for i, (col, mono, title, body) in enumerate(steps):
        x = 66 + i * (bw + 14)
        s.append(panel(x, 606, bw, 70, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(tile(x + 12, 620, 32, mono, COLORS[col], font_size=9.6, rx=8))
        s.append(t(x + 54, 634, title, size=12, weight=800, mono=True))
        s.append(t(x + 54, 655, body, size=9.4, fill=MUTED))
        if i < 2:
            s.append(arrow(x + bw + 1, 641, x + bw + 12, 641, "slate", width=1.8))
    s.append(close_svg(w, h, "docs/assets/diagrams/reporting-pipeline.svg", "BruceOfficeV1.0 · Informes"))
    return "".join(s)


def quality_pipeline() -> str:
    w, h = 1600, 790
    s = [doc(w, h, "CALIDAD · CI/CD", "Calidad verificable en local y en cada Pull Request",
             "pre-commit + scripts/quality.sh + GitHub Actions: pruebas, cobertura, secretos, bridge, lint y cadena de suministro.",
             "DIAGRAMA · QUALITY", "docs/assets/diagrams/quality-pipeline.svg")]
    y, ch = 160, 164
    # developer
    s.append(panel(46, y, 196, ch, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
    s.append(tile(62, y + 14, 36, "DV", COLORS["blue"], font_size=11, rx=9))
    s.append(t(108, y + 34, "Desarrollador", size=13.5, weight=800))
    s.append(lines(62, y + 78, ["rama descriptiva", "cambios atómicos", "Conventional Commits", "tests + docs"], size=10, lh=18, fill=MUTED))
    # pre-commit
    s.append(panel(274, y, 312, ch, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
    s.append(tile(290, y + 14, 36, "PC", COLORS["amber"], font_size=11, rx=9))
    s.append(t(336, y + 34, "pre-commit (local)", size=13.5, weight=800))
    s.append(lines(290, y + 78, ["ruff check · black --check", "mypy scripts", "secret_scan.sh", "node --test bridge (si aplica)"], size=10, lh=18, fill=MUTED))
    s.append(t(290, y + ch - 14, ".pre-commit-config.yaml", size=9.2, fill=FAINT, mono=True))
    # quality.sh
    s.append(panel(616, y, 366, ch, fill="#FFFFFF", stroke="#A7F3D0", rx=14, shadow=True))
    s.append(tile(632, y + 14, 36, "Q", COLORS["emerald"], font_size=15, rx=9))
    s.append(t(678, y + 34, "scripts/quality.sh", size=14, weight=800, mono=True))
    s.append(lines(632, y + 76, ["py_compile · unittest + coverage", "secret_scan · node --check/test", "ruff · black --check · mypy", "exit ≠ 0 detiene el flujo"], size=10, lh=18, fill=MUTED))
    svg, _ = chip(632, y + ch - 34, "--require-lint", TINTS["emerald"], COLORS["emerald"], size=9.2, h=22)
    s.append(svg)
    # CI dark
    s.append(panel(1012, y, 496, ch, fill="#0B1220", stroke="#24344D", rx=14, shadow=True))
    s.append(tile(1028, y + 14, 36, "CI", COLORS["cyan"], font_size=11, rx=9))
    s.append(t(1074, y + 34, "GitHub Actions · CI", size=14, weight=800, fill="#F8FAFC"))
    s.append(lines(1028, y + 74, [
        "matrix Python 3.11 y 3.13 → quality.sh",
        "audit job: pip-audit requirements.txt",
        "CodeQL: python + javascript-typescript",
        "Dependabot semanal: pip · npm · actions",
    ], size=9.8, lh=18, fill="#CBD5E1"))
    svg, _ = chip(1028, y + ch - 34, "permissions: contents: read", "#111C2E", "#94A3B8", size=9, h=22, stroke="#334155")
    s.append(svg)
    for x1, x2 in [(242, 272), (586, 614), (982, 1010)]:
        s.append(arrow(x1, y + ch / 2, x2, y + ch / 2, "slate"))

    # stages panel
    s.append(arrow(800, y + ch, 800, 374, "slate"))
    s.append(panel(46, 376, 1508, 168, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 404, "Etapas de quality.sh · ejecución local", "emerald"))
    stages = [
        ("blue", "PY", "Sintaxis", ["py_compile", "scripts/*.py · tests/*.py"]),
        ("emerald", "TS", "Pruebas + cobertura", ["unittest · 62 tests", "coverage ≥ 75% (actual 78%)"]),
        ("red", "SC", "Secretos", ["secret_scan.sh", "0 coincidencias · 68 archivos"]),
        ("amber", "JS", "Bridge", ["node --check · node --test", "8 tests · auth · CORS · SSE"]),
        ("violet", "LN", "Lint estricto", ["ruff · black --check · mypy", "16 archivos · 0 issues"]),
    ]
    sw, sgap = 276, 22
    for i, (col, mono, title, body) in enumerate(stages):
        x = 66 + i * (sw + sgap)
        s.append(panel(x, 420, sw, 104, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(tile(x + 12, 432, 32, mono, COLORS[col], font_size=10, rx=8))
        s.append(t(x + 54, 446, title, size=12, weight=800))
        s.append(lines(x + 12, 480, body, size=9.5, lh=17, fill=MUTED))
        if i < 4:
            s.append(arrow(x + sw + 2, 472, x + sw + sgap - 2, 472, "slate", width=1.8))

    # metrics panel
    s.append(panel(46, 558, 1508, 174, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 586, "Métricas verificadas y gates", "cyan"))
    metrics = [
        ("62", "tests Python", "unittest · stdlib", COLORS["emerald"]),
        ("8", "tests del bridge", "node:test · Node ≥ 20", COLORS["amber"]),
        ("78%", "cobertura", "umbral mínimo 75%", COLORS["cyan"]),
        ("0", "vulnerabilidades", "pip-audit · requirements.txt", COLORS["violet"]),
        ("0", "secretos detectados", "secret_scan · 68 archivos", COLORS["red"]),
    ]
    mw = 276
    for i, (num, label, sub, col) in enumerate(metrics):
        x = 66 + i * (mw + 22)
        s.append(panel(x, 600, mw, 78, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(t(x + 14, 640, num, size=25, weight=900, fill=col))
        s.append(t(x + 86, 630, label, size=11.2, weight=800))
        s.append(t(x + 86, 648, sub, size=8.8, fill=FAINT))
        if i < 4:
            s.append(arrow(x + mw + 2, 639, x + mw + 20, 639, "slate", width=1.6))
    s.append(t(68, 710, "Gate de merge: quality.sh --require-lint en Python 3.11 y 3.13 + pip-audit deben pasar. "
                        "Tag anotado v1.0.0 sobre la rama master.", size=10, fill=FAINT))
    s.append(close_svg(w, h, "docs/assets/diagrams/quality-pipeline.svg", "BruceOfficeV1.0 · Calidad"))
    return "".join(s)


def bridge_architecture() -> str:
    w, h = 1600, 790
    s = [doc(w, h, "PUENTE · OPENWEBUI ↔ OPENCODE", "Bridge OpenAI-compatible con sesiones persistentes",
             "Traduce el chat de OpenWebUI a sesiones del agente operations-director en OpenCode y conserva el contexto por conversación.",
             "DIAGRAMA · BRIDGE", "docs/assets/diagrams/bridge-architecture.svg")]
    s.append(section_label(46, 148, "Ruta de una petición", "amber"))
    y, ch = 162, 178
    cards = [
        (46, 196, "OP", "red", "Navegador", ["Operador", "LAN local", "UI de chat"]),
        (282, 246, "UI", "blue", "OpenWebUI", ["contenedor · red host", "UI en 127.0.0.1:8090", "OpenAI API → :5050/v1"]),
        (586, 320, "JS", "emerald", "Bridge Node.js · pm2", ["/health · /v1/models", "/v1/chat/completions", "stream SSE y no-stream", "timeout 600 s · reintentos"]),
        (956, 286, "OC", "violet", "OpenCode runtime", ["agente operations-director", "modelo configurable", "API HTTP 127.0.0.1:<puerto>", "sesión OpenCode por chat"]),
        (1292, 262, "K", "red", "Kali Linux · SSH", ["MCP kali-linux (stdio)", "MCP API 127.0.0.1:5000", "nmap · nikto · curl"]),
    ]
    for x, cw, mono, col, title, body in cards:
        s.append(panel(x, y, cw, ch, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
        s.append(tile(x + 14, y + 14, 38, mono, COLORS[col], font_size=11 if len(mono) > 1 else 15, rx=10))
        s.append(t(x + 62, y + 34, title, size=12.8, weight=800))
        s.append(lines(x + 16, y + 78, body, size=9.8, lh=18.5, fill=MUTED))
    for x1, x2 in [(242, 280), (528, 584), (906, 954), (1242, 1290)]:
        s.append(arrow(x1, y + 80, x2, y + 80, "slate"))
    s.append(chip(600, y + ch - 34, "Bearer + CORS", TINTS["amber"], COLORS["amber"], size=9, h=22)[0])
    s.append(chip(970, y + ch - 34, "Basic auth", TINTS["violet"], COLORS["violet"], size=9, h=22)[0])

    # left controls
    s.append(panel(46, 376, 742, 220, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 404, "Controles de seguridad del bridge", "red"))
    ctrls = [
        ("red", "AU", "Autenticación", "Bearer API key en /v1/*; /health abierto para sondeo."),
        ("blue", "CO", "CORS", "Solo orígenes permitidos (BRIDGE_CORS_ORIGINS)."),
        ("amber", "SE", "Sesiones", "Mapa chat → sesión en JSON 0600; se recorta y no guarda secretos."),
        ("violet", "ER", "Errores", "Formato OpenAI-compatible; sin filtrar credenciales ni rutas."),
    ]
    for i, (col, mono, title, body) in enumerate(ctrls):
        col_idx, row_idx = i % 2, i // 2
        x = 66 + col_idx * 366
        yy = 420 + row_idx * 82
        s.append(panel(x, yy, 346, 68, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(tile(x + 10, yy + 10, 30, mono, COLORS[col], font_size=9.6, rx=8))
        s.append(t(x + 48, yy + 26, title, size=11.5, weight=800))
        words = body.split()
        wrap, cur = [], ""
        for wd in words:
            if len(cur) + len(wd) + 1 > 46:
                wrap.append(cur); cur = wd
            else:
                cur = (cur + " " + wd).strip()
        if cur:
            wrap.append(cur)
        s.append(lines(x + 48, yy + 43, wrap[:2], size=8.8, lh=13, fill=MUTED))

    # right conversation flow
    s.append(panel(812, 376, 742, 220, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(834, 404, "Flujo de una conversación", "cyan"))
    steps = [
        ("1", "POST /v1/chat/completions", "valida API key, CORS y payload; extrae el último mensaje de usuario."),
        ("2", "conversationKey", "X-OpenWebUI-Chat-Id · cabecera · usuario → clave estable del chat."),
        ("3", "loadSessions → OpenCode", "crea o reutiliza sesión; envía /api/session/{id}/prompt."),
        ("4", "waitSession → fetchAnswer", "espera y recupera la respuesta; entrega JSON o chunks SSE."),
    ]
    for i, (num, title, body) in enumerate(steps):
        yy = 420 + i * 42
        s.append(num_badge(846, yy + 12, 11, num, COLORS["cyan"], size=10.5))
        s.append(t(868, yy + 9, title, size=10.4, weight=800, mono=True))
        s.append(t(868, yy + 26, body, size=9.2, fill=MUTED))

    # bottom ops strip
    s.append(panel(46, 612, 1508, 106, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 638, "Variables y operación", "emerald"))
    ops = [
        ("BRIDGE_API_KEY · BRIDGE_HOST / BRIDGE_PORT · BRIDGE_CORS_ORIGINS", "autenticación, bind y orígenes"),
        ("OPENCODE_AGENT · OPENCODE_MODEL_PROVIDER / MODEL_ID · OPENCODE_DIRECTORY", "agente, modelo y directorio de trabajo"),
        ("WAIT_TIMEOUT_MS · ANSWER_RETRIES · SESSIONS_FILE", "espera, reintentos y mapa de sesiones 0600"),
    ]
    for i, (var, desc) in enumerate(ops):
        yy = 658 + i * 20
        s.append(t(68, yy, var, size=8.9, weight=700, fill=INK, mono=True))
        s.append(t(960, yy, desc, size=9.2, fill=MUTED))
    s.append(t(1554, 742, "pruebas: node --test bridge/test/bridge.test.mjs (8 tests) · npm test", size=9.5,
               weight=700, fill=COLORS["emerald"], anchor="end", mono=True))
    s.append(close_svg(w, h, "docs/assets/diagrams/bridge-architecture.svg", "BruceOfficeV1.0 · Bridge"))
    return "".join(s)


if __name__ == "__main__":
    files = {
        "data-model.svg": data_model(),
        "reporting-pipeline.svg": reporting_pipeline(),
        "quality-pipeline.svg": quality_pipeline(),
        "bridge-architecture.svg": bridge_architecture(),
    }
    for rel, content in files.items():
        p = OUT / rel
        p.write_text(content, encoding="utf-8")
        print("wrote", p, len(content))
