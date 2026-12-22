"""Genera banner, system-overview y workflow-phases."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diagram_lib import *  # noqa: F403

OUT = Path(__file__).resolve().parent.parent
OUT.mkdir(parents=True, exist_ok=True)


def banner() -> str:
    w, h = 1600, 420
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
         defs(),
         f'<rect width="{w}" height="{h}" fill="url(#hero-bg)"/>',
         f'<rect width="{w}" height="{h}" fill="url(#grid)"/>']
    # halo + radar
    cx, cy = 1322, 206
    s.append(f'<circle cx="{cx}" cy="{cy}" r="190" fill="#22D3EE" opacity="0.05"/>')
    for r, op, dash in [(132, 0.55, None), (98, 0.35, "4 7"), (64, 0.75, None)]:
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        s.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#38BDF8" '
                 f'stroke-opacity="{op}" stroke-width="1.4"{dash_attr}/>')
    s.append(f'<line x1="{cx - 150}" y1="{cy}" x2="{cx + 150}" y2="{cy}" stroke="#38BDF8" stroke-opacity="0.25"/>')
    s.append(f'<line x1="{cx}" y1="{cy - 150}" x2="{cx}" y2="{cy + 150}" stroke="#38BDF8" stroke-opacity="0.25"/>')
    # sweep wedge
    import math
    ang = 35
    r = 132
    x1 = cx + r * math.cos(math.radians(-ang))
    y1 = cy + r * math.sin(math.radians(-ang))
    x2 = cx + r * math.cos(math.radians(ang))
    y2 = cy + r * math.sin(math.radians(ang))
    s.append(f'<path d="M{cx},{cy} L{x1:.1f},{y1:.1f} A{r},{r} 0 0 1 {x2:.1f},{y2:.1f} Z" '
             f'fill="url(#sweep)" opacity="0.9"/>')
    for bx, by, col in [(1244, 152, "#EF4444"), (1392, 252, "#22D3EE"), (1362, 136, "#F59E0B")]:
        s.append(f'<circle cx="{bx}" cy="{by}" r="5" fill="{col}"/>'
                 f'<circle cx="{bx}" cy="{by}" r="10" fill="none" stroke="{col}" stroke-opacity="0.45"/>')
    # shield
    s.append(f'<path d="M{cx} 116 L{cx + 58} 140 V198 C{cx + 58} 240 {cx + 32} 267 {cx} 284 '
             f'C{cx - 32} 267 {cx - 58} 240 {cx - 58} 198 V140 Z" fill="#0B1220" '
             f'stroke="#EF4444" stroke-width="2.6"/>')
    s.append(t(cx, 216, "B", size=62, weight=900, fill="#F8FAFC", anchor="middle"))
    s.append(t(cx, 246, "V1.0", size=12, weight=800, fill="#22D3EE", anchor="middle", ls=2.4))
    # corner stat cards
    stats = [
        (1052, 44, "9 AGENTES", "#8B5CF6"),
        (1432, 44, "12 TABLAS", "#06B6D4"),
        (1052, 340, "5 FASES", "#34D399"),
        (1432, 340, "78% COBERTURA", "#F59E0B"),
    ]
    for x, y, label, col in stats:
        cw = chip_w(label, 10, 11) + 14
        s.append(panel(x, y, cw, 30, fill="#0B1526", stroke="#24344D", rx=15, shadow=False, sw=1))
        s.append(f'<circle cx="{x + 13}" cy="{y + 15}" r="3.5" fill="{col}"/>')
        s.append(t(x + 23, y + 19, label, size=10, weight=800, fill="#E2E8F0", ls=0.8))
    # left copy
    s.append('<rect x="72" y="70" width="42" height="3" rx="1.5" fill="#EF4444"/>')
    s.append(t(126, 77, "RED TEAM OPERATIONS PLATFORM", size=12.5, weight=800, fill="#22D3EE", ls=3.2))
    s.append(f'<text x="72" y="176" font-family="{FONT}" font-size="78" font-weight="900" fill="#F8FAFC">'
             f'BruceOffice<tspan fill="#EF4444"> V1.0</tspan></text>')
    s.append(t(74, 226, "Ciclo ofensivo trazable de extremo a extremo.", size=24, weight=600, fill="#E2E8F0"))
    s.append(t(74, 260, "Autorización HITL  ·  evidencia con integridad SHA-256  ·  SQLite v2  ·  informes reproducibles",
               size=15, weight=500, fill="#94A3B8"))
    chips = [
        ("DENY-BY-DEFAULT", "#EF4444"),
        ("HUMAN-IN-THE-LOOP", "#F59E0B"),
        ("SHA-256 CHAIN OF CUSTODY", "#22D3EE"),
        ("SQLITE SCHEMA v2", "#A78BFA"),
        ("62 TESTS · 78% COVERAGE", "#34D399"),
    ]
    x = 74
    for label, col in chips:
        cw = chip_w(label, 10.5, 12) + 12
        s.append(panel(x, 296, cw, 32, fill="#0E1A2D", stroke="#263850", rx=16, shadow=False, sw=1))
        s.append(f'<circle cx="{x + 14}" cy="312" r="3.5" fill="{col}"/>')
        s.append(t(x + 25, 316, label, size=10.5, weight=800, fill="#E2E8F0", ls=0.5))
        x += cw + 10
    s.append(t(74, 384, "DOCUMENTACIÓN PROFESIONAL  ·  MIT LICENSE  ·  2026", size=10.5, weight=700,
               fill="#64748B", ls=1.8))
    s.append("</svg>\n")
    return "".join(s)


def system_overview() -> str:
    w, h = 1600, 880
    s = [doc(w, h, "ARQUITECTURA · VISIÓN GENERAL", "Sistema completo, de la aprobación al informe",
             "Interfaces, orquestación de agentes, plano de control, integraciones externas y capa de datos.",
             "DIAGRAMA · SYS-OVERVIEW", "docs/assets/diagrams/system-overview.svg")]

    # ---------- Band 1 ----------
    s.append(panel(46, 140, 1508, 170))
    s.append(section_label(68, 168, "01 · Interfaz y orquestación", "red"))
    y = 186
    hc = 106
    cards = [
        (68, 228, "OP", "red", "Operador", "aprobación explícita", "HITL", TINTS["red"], COLORS["red"]),
        (340, 250, "UI", "blue", "OpenWebUI", "navegador · 127.0.0.1:8090", None, None, None),
        (636, 258, "JS", "emerald", "Bridge Node.js", "API OpenAI-compatible · :5050", None, None, None),
        (940, 250, "OC", "violet", "OpenCode Runtime", "agente operations-director", None, None, None),
    ]
    for x, cw, mono, col, title, sub, _c1, _c2, _c3 in cards:
        s.append(panel(x, y, cw, hc, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
        s.append(tile(x + 16, y + 18, 42, mono, COLORS[col], font_size=15))
        s.append(t(x + 70, y + 38, title, size=16, weight=800))
        s.append(t(x + 70, y + 60, sub, size=11.5, weight=500, fill=MUTED))
        if mono == "OP":
            s.append(chip(x + 70, y + 70, "aprobación registrada", TINTS["red"], COLORS["red"], size=9.5, h=20, padx=8)[0])
        elif mono == "UI":
            s.append(t(x + 16, y + 88, "chat + historial de sesión", size=10.5, fill=FAINT))
        elif mono == "JS":
            s.append(t(x + 16, y + 88, "/health · /v1/models · /v1/chat/completions", size=9.6, fill=FAINT, mono=True))
        elif mono == "OC":
            s.append(t(x + 16, y + 88, "sesiones + MCP kali-linux", size=10.5, fill=FAINT))
    # arrows band1
    for x1, x2 in [(296, 338), (590, 634), (894, 938)]:
        s.append(arrow(x1, y + hc / 2, x2, y + hc / 2, "slate"))
    # agents card
    ax, aw = 1216, 316
    s.append(panel(ax, y, aw, hc, fill="#F8FAFC", stroke="#DDD6FE", rx=14, shadow=True))
    s.append(tile(ax + 16, y + 18, 42, "12", COLORS["violet"], font_size=19))
    s.append(t(ax + 70, y + 38, "Equipo de especialistas", size=16, weight=800))
    s.append(t(ax + 70, y + 60, "delegación por especialidad", size=11.5, fill=MUTED))
    mini = [("SYS", "orange"), ("SEC", "red"), ("PT", "orange"), ("DB", "cyan"),
            ("DEV", "blue"), ("OSINT", "lime"), ("RPT", "purple"), ("PROMPT", "indigo")]
    mx, my = ax + 16, y + 72
    for label, col in mini:
        svg, cw = chip(mx, my, label, TINTS[col], COLORS[col], size=9, padx=6, h=19, weight=800)
        s.append(svg)
        mx += cw + 5
    s.append(arrow(1190, y + hc / 2, 1214, y + hc / 2, "violet"))
    s.append(t(ax + 16, y + 102, "12 especialistas · operations-director delega", size=9.5, fill=FAINT, italic=True))

    # ---------- Band 2 ----------
    s.append(arrow(800, 310, 800, 340, "slate"))
    s.append(arrow(450, 310, 450, 340, "red"))
    s.append(arrow(1320, 310, 1320, 340, "cyan"))
    s.append(panel(46, 342, 980, 236))
    s.append(section_label(68, 370, "02 · Plano de control — scripts/", "cyan"))
    groups = [
        (66, 384, "A", "red", "Alcance & HITL", "check_scope.py · authorize.py · close_engagement.py",
         "deny-by-default · manifiesto SHA-256"),
        (543, 384, "B", "cyan", "Evidencia", "run_evidence.py · verify_evidence.py",
         "gate de autorización · sellado SHA-256"),
        (66, 486, "C", "violet", "Análisis & OSINT", "parse_tools.py · import_nmap.py · cvss_util.py · osint_collect.py",
         "normalización · CVSS v3.1 · procedencia"),
        (543, 486, "D", "emerald", "Informes", "generate_report.py · validate_report.py · prune_reports.py",
         "Jinja2 → Markdown/PDF · validación pre-entrega"),
    ]
    for gx, gy, letter, col, title, scripts, sub in groups:
        s.append(panel(gx, gy, 463, 88, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=False))
        s.append(tile(gx + 14, gy + 14, 34, letter, COLORS[col], font_size=15, rx=9))
        s.append(t(gx + 58, gy + 28, title, size=14.5, weight=800))
        s.append(t(gx + 58, gy + 48, scripts, size=9.8, fill=INK, mono=True))
        s.append(t(gx + 58, gy + 68, sub, size=10.2, fill=FAINT))
    s.append(t(68, 566, "Lectura/dry-run por defecto · mutaciones solo con --apply / --register · exit codes 0 · 2 · 3 · 4",
               size=9.8, fill=FAINT, italic=True))

    # external panel
    s.append(panel(1050, 342, 504, 236))
    s.append(section_label(1072, 370, "Integraciones externas", "amber"))
    ext = [
        (1072, 384, "K", "red", "MCP kali-linux · SSH", "nmap · nikto · curl · gobuster", "solo con AUTH vigente", TINTS["red"], COLORS["red"]),
        (1072, 486, "O", "cyan", "Fuentes OSINT pasivas", "RDAP · RIPEstat · Shodan InternetDB · PTR · crt.sh", "sin tráfico al objetivo", TINTS["cyan"], COLORS["cyan"]),
    ]
    for ex, ey, letter, col, title, tools, badge, tint, ccol in ext:
        s.append(panel(ex, ey, 460, 88, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=False))
        s.append(tile(ex + 14, ey + 14, 34, letter, COLORS[col], font_size=15, rx=9))
        s.append(t(ex + 58, ey + 28, title, size=14.5, weight=800))
        s.append(t(ex + 58, ey + 48, tools, size=9.8, fill=INK, mono=True))
        s.append(t(ex + 58, ey + 68, badge, size=10.2, weight=700, fill=ccol))
    s.append(arrow(1026, 428, 1070, 428, "red"))
    s.append(arrow(1026, 530, 1070, 530, "cyan"))

    # ---------- Band 3 ----------
    s.append(arrow(280, 578, 280, 604, "red"))
    s.append(arrow(800, 578, 800, 604, "emerald"))
    s.append(panel(46, 606, 1508, 190))
    s.append(section_label(68, 634, "03 · Datos y trazabilidad local", "violet"))
    data_cards = [
        (66, "DB", "violet", "SQLite · db/redteam.db", ["12 tablas · FK ON · esquema v2", "authorizations · scope_manifests", "evidence_runs · osint_* · report_versions"]),
        (437, "EV", "cyan", "Evidencia · evidence/<ENG>/", ["runs/RUN-.../ · manifest.json", "stdout · stderr · meta · SHA-256", "OSINT crudo + hash de procedencia"]),
        (808, "RP", "emerald", "Informes · reports/", ["Markdown / PDF + sidecar .sha256", "report_versions con hash", "retención: última versión"]),
        (1179, "BK", "amber", "Respaldo · backups/", ["GPG / Age opcional", "config/ local ignorada por git", "secretos fuera del repositorio"]),
    ]
    for dx, mono, col, title, body in data_cards:
        s.append(panel(dx, 648, 353, 130, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=False))
        s.append(tile(dx + 14, 662, 36, mono, COLORS[col], font_size=12, rx=9))
        s.append(t(dx + 60, 678, title, size=13.5, weight=800))
        s.append(lines(dx + 16, 714, body, size=10.2, lh=17, fill=MUTED, mono=False))
    s.append(lines(68, 814, ["Flujo: Operador → OpenWebUI → Bridge → OpenCode → agentes → scripts → SQLite / evidencia / informes."], size=10.5, fill=FAINT))
    s.append(t(1554, 814, "Control transversal: toda acción activa exige autorización AUTH-... vigente", size=10.5,
               weight=700, fill=COLORS["red"], anchor="end"))
    s.append(close_svg(w, h, "docs/assets/diagrams/system-overview.svg", "BruceOfficeV1.0 · Arquitectura"))
    return "".join(s)


def workflow_phases() -> str:
    w, h = 1600, 860
    s = [doc(w, h, "OPERACIONES · CICLO COMPLETO", "De la autorización al cierre: 5 fases trazables",
             "Cada fase tiene herramientas dedicadas, salidas persistidas y un gate de control verificable.",
             "DIAGRAMA · WORKFLOW", "docs/assets/diagrams/workflow-phases.svg")]
    phases = [
        ("red", "00", "Alcance y\nautorización",
         "El Operador aprueba y el objetivo debe existir en assets. Sin esto, nada se ejecuta.",
         ["check_scope.py", "authorize.py"],
         ["assets", "authorizations", "scope_manifests"],
         "GATE · exit 0 / 2"),
        ("cyan", "01", "OSINT\npasivo",
         "Inteligencia de fuentes abiertas sin enviar tráfico al objetivo; procedencia y hash crudos.",
         ["osint_collect.py", "generate_osint_report.py"],
         ["osint_sources", "osint_findings (verified=0)"],
         "PASIVO · dry-run"),
        ("amber", "02", "Ejecución\ncontrolada",
         "Gate de autorización vigente + activo + herramienta; cada comando queda sellado.",
         ["run_evidence.py"],
         ["evidence_runs", "manifest.json", "findings"],
         "AUTH · exit 4 = DENY"),
        ("violet", "03", "Análisis y\nregistro",
         "Normaliza salidas, recalcula CVSS v3.1 y verifica cada CVE antes de registrarlo.",
         ["parse_tools.py", "import_nmap.py", "cvss_util.py", "verify_evidence.py"],
         ["findings", "evidences", "cve_references", "agent_logs"],
         "SHA-256 verificado"),
        ("emerald", "04", "Informes\ny cierre",
         "Render Jinja2 desde SQLite, validación pre-entrega y cierre formal del engagement.",
         ["generate_report.py", "validate_report.py", "close_engagement.py"],
         ["report_versions", "reports/*.md|pdf", "sidecar .sha256"],
         "CIERRE · revoca AUTH"),
    ]
    x0, cw, gap, y, ch = 46, 280, 27, 160, 448
    for i, (col, num, title, desc, tools, outputs, pill) in enumerate(phases):
        x = x0 + i * (cw + gap)
        s.append(panel(x, y, cw, ch, fill="#FFFFFF", stroke=SOFT, rx=16, shadow=True))
        s.append(f'<rect x="{x + 18}" y="{y + 18}" width="34" height="5" rx="2.5" fill="{COLORS[col]}"/>')
        s.append(t(x + cw - 16, y + 74, num, size=58, weight=900, fill="#EEF2F7", anchor="end"))
        s.append(t(x + 18, y + 50, f"FASE {int(num)}", size=10.5, weight=800, fill=COLORS[col], ls=1.8))
        title_lines = title.split("\n")
        s.append(t(x + 18, y + 88, title_lines[0], size=19, weight=900))
        s.append(t(x + 18, y + 112, title_lines[1], size=19, weight=900))
        # wrap description ~40 chars
        desc_lines = [
            "El Operador aprueba y el objetivo debe",
            "existir en assets. Sin esto, nada se ejecuta.",
        ] if i == 0 else None
        words = desc.split()
        wrap, cur = [], ""
        for word in words:
            if len(cur) + len(word) + 1 > 38:
                wrap.append(cur)
                cur = word
            else:
                cur = (cur + " " + word).strip()
        if cur:
            wrap.append(cur)
        s.append(lines(x + 18, y + 138, wrap[:3], size=11.5, lh=17, fill=MUTED))
        s.append(f'<line x1="{x + 18}" y1="{y + 196}" x2="{x + cw - 18}" y2="{y + 196}" stroke="#EEF2F7" stroke-width="1.5"/>')
        s.append(t(x + 18, y + 218, "HERRAMIENTAS", size=9.5, weight=800, fill=FAINT, ls=1.3))
        s.append(lines(x + 18, y + 238, tools, size=10.2, lh=18, mono=True, fill=INK))
        s.append(t(x + 18, y + 322, "SALIDAS", size=9.5, weight=800, fill=FAINT, ls=1.3))
        s.append(lines(x + 18, y + 342, outputs, size=10.4, lh=18, fill=MUTED))
        # pill bottom
        pc = TINTS[col]
        s.append(panel(x + 18, y + ch - 46, cw - 36, 28, fill=pc, stroke=pc, rx=14, shadow=False))
        s.append(t(x + cw / 2, y + ch - 28, pill, size=10.2, weight=800, fill=COLORS[col], anchor="middle", ls=0.5))
        if i < 4:
            s.append(arrow(x + cw + 3, y + 210, x + cw + gap - 3, y + 210, "slate", width=2.4))

    # bottom controls
    s.append(panel(46, 630, 1508, 172))
    s.append(section_label(68, 658, "Controles transversales · no negociables", "red"))
    controls = [
        ("red", "!", "Deny-by-default", ["Objetivo ∈ assets", "check_scope.py · authorize.py"]),
        ("amber", "H", "Human-in-the-loop", ["approval_ref verificable", "vigencia ≤ 72 h · manifiesto"]),
        ("cyan", "#", "Integridad SHA-256", ["evidencias · manifiestos · informes", "verify_evidence.py"]),
        ("emerald", "R", "Lectura por defecto", ["dry-run / solo lectura", "--apply o --register para mutar"]),
    ]
    ctrl_w = 353
    for i, (col, letter, title, body) in enumerate(controls):
        cx = 66 + i * (ctrl_w + 16)
        s.append(panel(cx, 672, ctrl_w, 112, fill="#FFFFFF", stroke=SOFT, rx=12, shadow=False))
        s.append(tile(cx + 14, 686, 34, letter, COLORS[col], font_size=16, rx=9))
        s.append(t(cx + 60, 706, title, size=14.5, weight=800))
        s.append(lines(cx + 60, 730, body, size=10.8, lh=18, fill=MUTED))
    s.append(close_svg(w, h, "docs/assets/diagrams/workflow-phases.svg", "BruceOfficeV1.0 · Operaciones"))
    return "".join(s)


if __name__ == "__main__":
    files = {
        "banner.svg": banner(),
        "diagrams/system-overview.svg": system_overview(),
        "diagrams/workflow-phases.svg": workflow_phases(),
    }
    for rel, content in files.items():
        p = OUT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        print("wrote", p, len(content))
