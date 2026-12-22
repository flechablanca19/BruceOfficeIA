"""Genera agent-team, authorization-gate, evidence-integrity y osint-flow."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from diagram_lib import *  # noqa: F403

OUT = Path(__file__).resolve().parent.parent / "diagrams"


def agent_team() -> str:
    w, h = 1600, 1080
    s = [doc(w, h, "EQUIPO · ORQUESTACIÓN", "13 agentes, un único interlocutor con el Operador",
             "operations-director planifica, delega por especialidad y consolida resultados; cada especialista declara herramientas mínimas.",
             "DIAGRAMA · AGENTS", "docs/assets/diagrams/agent-team.svg")]
    # Operator
    s.append(panel(620, 136, 360, 64, fill="#FFFFFF", stroke="#FECACA", rx=14, shadow=True))
    s.append(tile(634, 146, 42, "OP", COLORS["red"], font_size=15))
    s.append(t(688, 160, "Operador (humano)", size=14.5, weight=800))
    s.append(t(688, 179, "objetivo · aprobación explícita · HITL", size=10.5, fill=MUTED))
    s.append(t(966, 166, "HITL", size=10.5, weight=800, fill=COLORS["red"], anchor="end", ls=1.2))
    s.append(arrow(800, 202, 800, 222, "red", double=True))
    # operations-director
    s.append(panel(460, 226, 680, 152, fill="#FFFFFF", stroke="#DDD6FE", rx=16, shadow=True))
    s.append(f'<rect x="460" y="226" width="6" height="152" rx="3" fill="{COLORS["violet"]}"/>')
    s.append(tile(482, 244, 46, "OD", COLORS["violet"], font_size=16))
    s.append(t(542, 264, "operations-director", size=19, weight=900, mono=True))
    s.append(t(542, 286, "Administrador General y Orquestador Red Team", size=12, fill=MUTED))
    s.append(t(542, 316, "Analiza · planifica · delega · consolida · único canal con el Operador",
               size=10.8, fill=FAINT))
    chips = [("agent-delegation", TINTS["violet"], COLORS["violet"]),
             ("file-read / file-write", TINTS["slate"], MUTED),
             ("sqlite-query", TINTS["cyan"], COLORS["cyan"])]
    cx = 482
    for label, fill, col in chips:
        svg, cw = chip(cx, 338, label, fill, col, size=9.5, padx=9, h=22)
        s.append(svg)
        cx += cw + 8
    # delegation bus
    s.append(poly([(800, 378), (800, 414)], "violet", arrow_end=False))
    s.append(f'<line x1="221" y1="414" x2="1379" y2="414" stroke="{COLORS["violet"]}" stroke-width="2.2"/>')
    for cxn in (221, 607, 993, 1379):
        s.append(arrow(cxn, 414, cxn, 436, "violet"))
    s.append(t(1554, 408, "delega según especialidad", size=10, fill=COLORS["violet"], weight=700,
               anchor="end"))
    agents = [
        ("systems-engineer", "SYS", "orange", "Ingeniero en Sistemas e Infraestructura",
         "Linux/Windows · redes · Docker", "servicios en segundo plano · SSH",
         ["shell-exec", "file-read", "file-write"]),
        ("security-engineer", "SEC", "red", "Ingeniero en Ciberseguridad y Arquitectura",
         "Análisis de riesgos · hardening", "OWASP · NIST · CIS · ISO 27001",
         ["file-read", "file-write"]),
        ("penetration-tester", "PT", "orange", "Ingeniero Pentester (Operaciones Ofensivas)",
         "Reconocimiento · enumeración · validación", "acción activa vía MCP Kali",
         ["kali-mcp", "file-read", "file-write"]),
        ("database-engineer", "DB", "cyan", "Ingeniero en Bases de Datos",
         "Esquema SQLite · integridad referencial", "consultas de activos, hallazgos y evidencias",
         ["sqlite-query", "file-read", "file-write"]),
        ("development-engineer", "DEV", "blue", "Ingeniero en Desarrollo y Automatización",
         "Python · Bash · Go", "parsers de herramientas y automatización",
         ["shell-exec", "file-read", "file-write"]),
        ("social-engineering-specialist", "OSINT", "lime", "Ingeniero en Ingeniería Social y OSINT",
         "OSINT pasivo · superficie de exposición", "campañas controladas de concienciación",
         ["file-read", "file-write"]),
        ("reporting-engineer", "RPT", "purple", "Ingeniero en Reportes de Ciberseguridad",
         "Informes ejecutivos y técnicos", "métricas CVSS · Markdown / PDF / HTML",
         ["file-read", "file-write", "sqlite-query"]),
        ("prompt-engineer", "PRM", "indigo", "Ingeniero en Prompts y Optimización de Agentes",
         "Auditoría de system prompts", "plantillas y flujos de razonamiento",
         ["file-read", "file-write"]),
        ("forensic-engineer", "FOR", "slate", "Ingeniero en Informática Forense (DFIR)",
         "Evidencia digital · cadena de custodia", "timeline · artefactos · SHA-256",
         ["shell-exec", "file-read", "sha256"]),
        ("ir-engineer", "IR", "red", "Ingeniero en Respuesta a Incidentes",
         "Triage · contención · erradicación", "recuperación · lecciones aprendidas",
         ["shell-exec", "file-read", "file-write"]),
        ("cloud-engineer", "CLD", "cyan", "Ingeniero en Cloud (AWS/Azure/GCP)",
         "Arquitectura cloud · IAM · redes", "IaC · CSPM · hardening",
         ["shell-exec", "file-read", "file-write"]),
        ("malware-analyst", "MAL", "amber", "Analista de Malware",
         "Análisis aislado · IOCs · YARA/Sigma", "MITRE ATT&CK · TTPs",
         ["yara", "sandbox", "file-read"]),
    ]
    cw, gap = 350, 36
    for i, (name, mono, col, role, l1, l2, tools) in enumerate(agents):
        row, colidx = divmod(i, 4)
        x = 46 + colidx * (cw + gap)
        y = 438 + row * 198
        s.append(panel(x, y, cw, 168, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
        s.append(f'<rect x="{x}" y="{y}" width="{cw}" height="4" rx="2" fill="{COLORS[col]}"/>')
        s.append(tile(x + 16, y + 16, 38, mono, COLORS[col], font_size=10.5 if len(mono) > 3 else 12.5, rx=10))
        s.append(t(x + 66, y + 34, name, size=14.5, weight=800, mono=True))
        s.append(t(x + 66, y + 53, role, size=10.4, fill=MUTED))
        s.append(t(x + 16, y + 84, "ÁMBITO", size=8.8, weight=800, fill=FAINT, ls=1.3))
        s.append(t(x + 16, y + 102, l1, size=10.6, fill=INK))
        s.append(t(x + 16, y + 119, l2, size=10.2, fill=FAINT))
        tx = x + 16
        for tool in tools:
            svg, tw = chip(tx, y + 134, tool, "#F8FAFC", MUTED, size=8.6, padx=7, h=20, mono=True, stroke=SOFT)
            s.append(svg)
            tx += tw + 5
        badges = {
            "penetration-tester": ("AUTH", "red"),
            "social-engineering-specialist": ("PASIVO", "lime"),
            "forensic-engineer": ("EVIDENCIA", "amber"),
            "ir-engineer": ("HITL", "red"),
            "cloud-engineer": ("AUTH", "red"),
            "malware-analyst": ("AISLADO", "purple"),
        }
        if name in badges:
            badge, bkey = badges[name]
            svg, bw = chip(x + cw - 16 - chip_w(badge, 8.6, 7), y + 16, badge, TINTS[bkey], COLORS[bkey], size=8.6, padx=7, h=20)
            s.append(svg)
    s.append(t(46, h - 62, "Mínimo privilegio: cada agente declara solo las herramientas que necesita. "
                        "Reglas comunes: HITL · alcance estricto · secretos fuera del repo · trazabilidad en SQLite.",
               size=10.5, fill=FAINT))
    s.append(close_svg(w, h, "docs/assets/diagrams/agent-team.svg", "BruceOfficeV1.0 · Agentes"))
    return "".join(s)


def authorization_gate() -> str:
    w, h = 1600, 850
    s = [doc(w, h, "SEGURIDAD · HITL", "Autorización explícita y gate deny-by-default",
             "Sin aprobación registrada, autorización vigente y objetivo en alcance, run_evidence.py deniega con exit code 4.",
             "DIAGRAMA · AUTH-GATE", "docs/assets/diagrams/authorization-gate.svg")]
    s.append(section_label(46, 148, "Flujo de autorización y ejecución", "red"))
    y, ch = 166, 92
    cards = [
        (46, 230, "OP", "red", "Aprobación explícita", ["Operador · approval_ref", "vigencia ≤ 72 h"]),
        (304, 242, "AU", "red", "authorize.py", ["valida target ∈ assets", "emite AUTH-... + manifiesto"]),
        (576, 258, "JS", "violet", "Autorización + manifiesto", ["body_sha256 · manifest_sha256", "scope_manifests"]),
        (864, 232, "RN", "amber", "run_evidence.py", ["gate + ejecución + sellado", "exit 4 = [DENY]"]),
    ]
    for x, cw, mono, col, title, body in cards:
        s.append(panel(x, y, cw, ch, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
        s.append(tile(x + 14, y + 14, 36, mono, COLORS[col], font_size=11.5, rx=9))
        s.append(t(x + 60, y + 32, title, size=13.8, weight=800))
        s.append(lines(x + 16, y + 68, body, size=10.2, lh=16, fill=MUTED))
    for x1, x2 in [(278, 302), (548, 574), (836, 862)]:
        s.append(arrow(x1, y + ch / 2, x2, y + ch / 2, "slate"))
    s.append(arrow(1098, y + ch / 2, 1112, y + ch / 2, "slate"))
    # diamond
    cx, cy = 1200, y + ch / 2
    s.append(f'<path d="M{cx} {cy - 56} L{cx + 86} {cy} L{cx} {cy + 56} L{cx - 86} {cy} Z" '
             f'fill="#FFF7ED" stroke="{COLORS["amber"]}" stroke-width="2"/>')
    s.append(t(cx, cy - 4, "¿Gate OK?", size=13, weight=900, fill=INK, anchor="middle"))
    s.append(t(cx, cy + 16, "4 criterios", size=9.2, fill=COLORS["amber"], anchor="middle", weight=700))
    # outcomes
    s.append(panel(1320, 158, 234, 52, fill=TINTS["emerald"], stroke="#A7F3D0", rx=12, shadow=False))
    s.append(t(1336, 180, "ALLOW → ejecuta", size=12.5, weight=800, fill=COLORS["emerald"]))
    s.append(t(1336, 198, "sella salida + manifiesto", size=9.6, fill=MUTED))
    s.append(panel(1320, 220, 234, 52, fill=TINTS["red"], stroke="#FECACA", rx=12, shadow=False))
    s.append(t(1336, 242, "DENY → exit 4", size=12.5, weight=800, fill=COLORS["red"]))
    s.append(t(1336, 260, "sin ejecutar · motivo en stderr", size=9.6, fill=MUTED))
    s.append(poly([(1288, cy), (1304, cy), (1304, 184), (1318, 184)], "emerald"))
    s.append(poly([(1288, cy), (1304, cy), (1304, 246), (1318, 246)], "red"))

    # criteria panel
    s.append(panel(46, 292, 1508, 136, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 320, "Criterios del gate · todos obligatorios", "amber"))
    crit = [
        ("red", "1", "Existencia y estado", ["AUTH-... existe", "status = active"]),
        ("amber", "2", "Vigencia", ["valid_from ≤ ahora < valid_until", "máximo 72 h desde authorize.py"]),
        ("cyan", "3", "Alcance", ["mismo engagement · target = AUTH", "target ∈ activo autorizado y en assets"]),
        ("violet", "4", "Herramienta", ["tool ∈ allowed_tools", "si la lista está definida"]),
    ]
    cwid = 353
    for i, (col, num, title, body) in enumerate(crit):
        x = 66 + i * (cwid + 16)
        s.append(panel(x, 336, cwid, 78, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(num_badge(x + 26, 375, 14, num, COLORS[col], size=12))
        s.append(t(x + 50, 360, title, size=12.5, weight=800))
        s.append(lines(x + 50, 381, body, size=9.8, lh=15, fill=MUTED))
    # lifecycle panel
    s.append(panel(46, 452, 742, 336, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 480, "Ciclo de vida de la autorización", "emerald"))
    s.append(panel(80, 550, 126, 54, fill="#F8FAFC", stroke=SOFT, rx=12, shadow=False))
    s.append(t(143, 573, "authorize.py", size=11.2, weight=800, anchor="middle", mono=True))
    s.append(t(143, 591, "emite", size=9.5, fill=FAINT, anchor="middle"))
    s.append(arrow(208, 577, 248, 577, "emerald"))
    s.append(panel(250, 544, 160, 66, fill=TINTS["emerald"], stroke="#6EE7B7", rx=33, shadow=False, sw=1.6))
    s.append(t(330, 573, "ACTIVE", size=15, weight=900, fill=COLORS["emerald"], anchor="middle", ls=0.8))
    s.append(t(330, 592, "uso permitido", size=9.5, fill=MUTED, anchor="middle"))
    s.append(poly([(410, 566), (474, 566), (474, 520), (538, 520)], "amber"))
    s.append(panel(540, 492, 198, 56, fill=TINTS["amber"], stroke="#FCD34D", rx=12, shadow=False))
    s.append(t(554, 514, "EXPIRED", size=12, weight=900, fill=COLORS["amber"]))
    s.append(t(554, 532, "valid_until vencido o cierre", size=9.5, fill=MUTED))
    s.append(poly([(410, 600), (474, 600), (474, 654), (538, 654)], "red"))
    s.append(panel(540, 626, 198, 56, fill=TINTS["red"], stroke="#FCA5A5", rx=12, shadow=False))
    s.append(t(554, 648, "REVOKED", size=12, weight=900, fill=COLORS["red"]))
    s.append(t(554, 666, "revocación manual · terminal", size=9.5, fill=MUTED))
    s.append(t(480, 548, "vencimiento", size=8.6, fill=COLORS["amber"], weight=700))
    s.append(t(480, 624, "--revoke", size=8.6, fill=COLORS["red"], weight=700))
    s.append(lines(68, 716, [
        "run_evidence.py marca expired automáticamente al detectar vencimiento (denegando la ejecución).",
        "close_engagement.py --apply pasa a expired/revoked las autorizaciones activas del engagement.",
    ], size=10.2, lh=18, fill=MUTED))
    # validity window panel
    s.append(panel(812, 452, 742, 336, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(834, 480, "Ventana de vigencia", "cyan"))
    # timeline
    tx0, tx1, ty = 860, 1508, 620
    s.append(f'<rect x="{tx0}" y="{ty}" width="{tx1 - tx0}" height="30" rx="8" fill="#F1F5F9"/>')
    s.append(f'<rect x="962" y="{ty}" width="382" height="30" fill="{TINTS["emerald"]}"/>')
    s.append(f'<rect x="1344" y="{ty}" width="164" height="30" rx="8" fill="{TINTS["red"]}"/>')
    s.append(f'<rect x="{tx0}" y="{ty}" width="102" height="30" rx="8" fill="{TINTS["amber"]}"/>')
    s.append(f'<rect x="{tx0}" y="{ty}" width="{tx1 - tx0}" height="30" rx="8" fill="none" stroke="{SOFT}"/>')
    for xv, label, sub, col in [(962, "valid_from", "inicio", COLORS["amber"]),
                                (1344, "valid_until", "fin ≤ 72 h", COLORS["red"])]:
        s.append(f'<line x1="{xv}" y1="{ty - 8}" x2="{xv}" y2="{ty + 38}" stroke="{col}" stroke-width="2"/>')
        s.append(t(xv, 588, label, size=10.5, weight=800, fill=col, anchor="middle", mono=True))
        s.append(t(xv, 676, sub, size=9.5, fill=FAINT, anchor="middle"))
    s.append(t(860, 588, "antes", size=9.5, fill=COLORS["amber"], weight=800, anchor="start"))
    s.append(t(1426, 676, "expirada", size=9.5, fill=COLORS["red"], weight=800, anchor="middle"))
    s.append(t(1252, 639, "USO PERMITIDO", size=10, weight=900, fill=COLORS["emerald"], anchor="middle", ls=1.2))
    # now marker
    nowx = 1170
    s.append(f'<line x1="{nowx}" y1="{ty - 16}" x2="{nowx}" y2="{ty + 46}" stroke="{INK}" stroke-width="2" stroke-dasharray="4 4"/>')
    s.append(f'<path d="M{nowx} {ty - 22} l8 8 l-8 8 l-8 -8 Z" fill="{INK}"/>')
    s.append(t(nowx, 558, "ahora", size=10.5, weight=800, fill=INK, anchor="middle"))
    # duration bracket
    s.append(f'<path d="M962 530 v-10 h382 v10" fill="none" stroke="{COLORS["cyan"]}" stroke-width="1.8"/>')
    s.append(panel(1080, 504, 146, 22, fill="#ECFEFF", stroke="#A5F3FC", rx=11, shadow=False))
    s.append(t(1153, 519, "≤ 72 horas", size=9.8, weight=800, fill=COLORS["cyan"], anchor="middle"))
    s.append(lines(834, 722, [
        "Fuera de la ventana no hay actividad posible: el gate compara contra la hora UTC actual.",
        "La revocación es terminal; para continuar se emite una autorización nueva con nueva referencia.",
    ], size=10.2, lh=18, fill=MUTED))
    s.append(close_svg(w, h, "docs/assets/diagrams/authorization-gate.svg", "BruceOfficeV1.0 · Seguridad"))
    return "".join(s)


def evidence_integrity() -> str:
    w, h = 1600, 780
    s = [doc(w, h, "TRAZABILIDAD · CHAIN OF CUSTODY", "Integridad de evidencia de extremo a extremo",
             "Cada ejecución produce artefactos sellados con SHA-256; verify_evidence.py recalcula y compara contra SQLite.",
             "DIAGRAMA · EVIDENCE", "docs/assets/diagrams/evidence-integrity.svg")]
    s.append(section_label(46, 148, "Ejecución y registro", "amber"))
    y, ch = 166, 96
    cards = [
        (46, 220, "RN", "amber", "run_evidence.py", ["gate OK → ejecuta comando", "timeout · captura salida"]),
        (300, 316, "DIR", "cyan", "RUN-.../ (0600)", ["stdout.txt · stderr.txt", "meta.json · manifest.json"]),
        (650, 238, "#", "cyan", "Sellado SHA-256", ["hash por archivo", "manifest_sha256 canónico"]),
        (922, 294, "DB", "violet", "evidence_runs + agent_logs", ["run_id · exit_code · tool", "manifest_path · manifest_sha256"]),
        (1250, 258, "FD", "emerald", "findings + evidences", ["file_path relativo", "sha256_hash · verified"]),
    ]
    for x, cw, mono, col, title, body in cards:
        s.append(panel(x, y, cw, ch, fill="#FFFFFF", stroke=SOFT, rx=14, shadow=True))
        s.append(tile(x + 14, y + 14, 36, mono, COLORS[col], font_size=10.5 if len(mono) > 2 else 14, rx=9))
        s.append(t(x + 60, y + 32, title, size=13.6, weight=800))
        s.append(lines(x + 16, y + 68, body, size=10.2, lh=16, fill=MUTED))
    for x1, x2 in [(266, 298), (616, 648), (888, 920), (1216, 1248)]:
        s.append(arrow(x1, y + ch / 2, x2, y + ch / 2, "slate"))
    # verification panel
    s.append(arrow(1070, 262, 1070, 290, "violet"))
    s.append(panel(46, 294, 1508, 250, fill="#FFFFFF", stroke="#A5F3FC", rx=16))
    s.append(section_label(68, 324, "Verificación independiente · verify_evidence.py", "cyan"))
    s.append(t(1532, 324, "solo lectura por defecto · --mark-verified actualiza evidences.verified",
               size=10, fill=FAINT, anchor="end"))
    checks = [
        ("cyan", "EV", "Evidencias", [
            "sha256(archivo) == evidences.sha256_hash",
            "archivo existente · ruta relativa preferida",
            "sin hash en BD → error de integridad",
        ]),
        ("violet", "MF", "Manifiestos", [
            "sha256(manifest.json) == evidence_runs.manifest_sha256",
            "cada archivo de files[] coincide con su hash",
            "manifiesto inexistente o inválido → error",
        ]),
        ("emerald", "RP", "Informes y versiones", [
            "sha256(reporte) == report_versions.sha256",
            "sidecar .sha256 y referencias en SQLite",
            "verificación por engagement con --code",
        ]),
    ]
    for i, (col, mono, title, body) in enumerate(checks):
        x = 68 + i * 486
        s.append(panel(x, 342, 466, 124, fill="#F8FAFC", stroke=SOFT, rx=12, shadow=False))
        s.append(tile(x + 14, 356, 34, mono, COLORS[col], font_size=10.5, rx=9))
        s.append(t(x + 58, 376, title, size=14, weight=800))
        s.append(lines(x + 58, 400, body, size=9.9, lh=17, fill=MUTED))
    s.append(t(68, 500, "Salida JSON: evidences[] · runs[] · reports[] con estado por elemento. Cualquier discrepancia se reporta; "
                        "el verificador nunca corrige hashes automáticamente.",
               size=10.2, fill=FAINT))
    s.append(t(68, 522, "Recomendado antes de cerrar el engagement y tras prune_reports.py --apply.",
               size=10.2, fill=FAINT, italic=True))
    # outcomes
    s.append(poly([(360, 544), (360, 558)], "emerald"))
    s.append(poly([(1240, 544), (1240, 558)], "red"))
    s.append(panel(46, 560, 742, 132, fill="#F0FDF4", stroke="#A7F3D0", rx=14, shadow=False))
    s.append(tile(64, 576, 38, "OK", COLORS["emerald"], font_size=12, rx=10))
    s.append(t(114, 594, "Integridad verificada", size=14.5, weight=900, fill=COLORS["emerald"]))
    s.append(lines(114, 616, ["0 errores · todos los hashes coinciden con SQLite y los manifiestos.",
                             "Continuar con validate_report.py y la entrega."], size=10.6, lh=18, fill=MUTED))
    s.append(panel(812, 560, 742, 132, fill="#FEF2F2", stroke="#FECACA", rx=14, shadow=False))
    s.append(tile(830, 576, 38, "!!", COLORS["red"], font_size=13, rx=10))
    s.append(t(880, 594, "Manipulación o pérdida detectada", size=14.5, weight=900, fill=COLORS["red"]))
    s.append(lines(880, 616, ["Hash no coincide · archivo ausente · manifiesto inválido.",
                             "Bloquear entrega · investigar · restaurar desde respaldo verificado."],
                   size=10.6, lh=18, fill=MUTED))
    s.append(close_svg(w, h, "docs/assets/diagrams/evidence-integrity.svg", "BruceOfficeV1.0 · Evidencia"))
    return "".join(s)


def osint_flow() -> str:
    w, h = 1600, 760
    s = [doc(w, h, "OPERACIONES · FASE 1", "OSINT pasivo con procedencia y separación de confianza",
             "Consultas a fuentes de terceros sin tráfico al objetivo; cada dato crudo se sella y cada afirmación queda como no verificada.",
             "DIAGRAMA · OSINT", "docs/assets/diagrams/osint-flow.svg")]
    # sources
    s.append(panel(46, 150, 360, 410, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(section_label(68, 178, "Fuentes de terceros", "cyan"))
    sources = [
        ("RD", "RDAP", "asignación IP / dominio"),
        ("RI", "RIPEstat", "ASN · rango · anuncios BGP"),
        ("SI", "Shodan InternetDB", "puertos y servicios pasivos"),
        ("PTR", "Reverse DNS", "registros PTR"),
        ("CRT", "crt.sh", "certificados (solo dominios)"),
    ]
    for i, (mono, name, sub) in enumerate(sources):
        y = 192 + i * 66
        s.append(panel(66, y, 320, 56, fill="#F8FAFC", stroke=SOFT, rx=10, shadow=False))
        s.append(tile(76, y + 12, 32, mono, COLORS["cyan"], font_size=9.5 if len(mono) > 2 else 11.5, rx=8))
        s.append(t(120, y + 24, name, size=12.5, weight=800))
        s.append(t(120, y + 42, sub, size=9.8, fill=MUTED))
    s.append(chip(68, 532, "sin tráfico al objetivo", TINTS["cyan"], COLORS["cyan"], size=9.6, h=22)[0])
    # engine
    s.append(arrow(406, 355, 446, 355, "cyan"))
    s.append(panel(450, 190, 360, 330, fill="#FFFFFF", stroke="#A5F3FC", rx=16, shadow=True))
    s.append(tile(468, 208, 46, "OS", COLORS["cyan"], font_size=16))
    s.append(t(528, 228, "osint_collect.py", size=16, weight=900, mono=True))
    s.append(t(528, 248, "colector pasivo · JSON + SHA-256", size=10.5, fill=MUTED))
    s.append(lines(468, 292, [
        "• HTTP GET con User-Agent y timeout",
        "• colectores tolerantes a fallos",
        "• --sources rdap,ripestat,...",
        "• --dry-run: sin escribir ni consultar",
        "• registra fuente, URL, query y hashes",
        "• guarda respuesta cruda en evidence/",
    ], size=10.6, lh=22, fill=MUTED))
    s.append(panel(468, 448, 324, 54, fill="#F0FDF4", stroke="#A7F3D0", rx=10, shadow=False))
    s.append(t(484, 470, "Trazabilidad", size=11, weight=800, fill=COLORS["emerald"]))
    s.append(t(484, 487, "origen + fecha + hash · reproducible", size=9.8, fill=MUTED))
    # storage cards
    s.append(panel(862, 176, 300, 150, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(tile(878, 192, 34, "EV", COLORS["cyan"], font_size=11, rx=9))
    s.append(t(922, 211, "evidence/<ENG>/osint/", size=11.8, weight=800, mono=True))
    s.append(lines(878, 240, ["respuesta cruda por consulta", "raw_sha256 de procedencia", "JSON íntegro y auditable"], size=10, lh=17, fill=MUTED))
    s.append(panel(862, 356, 300, 154, fill="#FFFFFF", stroke=SOFT, rx=14))
    s.append(tile(878, 372, 34, "SRC", COLORS["violet"], font_size=9.5, rx=9))
    s.append(t(922, 391, "osint_sources", size=12.5, weight=800, mono=True))
    s.append(lines(878, 420, ["source_name · source_url · query", "source_type = passive", "retrieved_at · confidence", "raw_file_path · raw_sha256"], size=9.8, lh=17, fill=MUTED))
    s.append(poly([(810, 280), (836, 280), (836, 251), (860, 251)], "cyan"))
    s.append(arrow(810, 430, 860, 430, "cyan"))
    # osint_findings
    s.append(panel(1228, 356, 324, 154, fill="#FFFFFF", stroke="#DDD6FE", rx=14))
    s.append(tile(1244, 372, 34, "OF", COLORS["violet"], font_size=11, rx=9))
    s.append(t(1288, 391, "osint_findings", size=12.5, weight=800, mono=True))
    s.append(lines(1244, 420, ["category · claim · value", "confidence low / medium / high", "verified = 0 (afirmación de terceros)", "nunca se mezcla con findings"], size=9.8, lh=17, fill=MUTED))
    s.append(arrow(1164, 432, 1226, 432, "violet"))
    # bottom
    s.append(panel(46, 580, 930, 120, fill="#FEF2F2", stroke="#FECACA", rx=14, shadow=False))
    s.append(tile(64, 596, 36, "≠", COLORS["red"], font_size=17, rx=9))
    s.append(t(114, 616, "Frontera de confianza: OSINT ≠ hallazgo verificado", size=14, weight=900, fill=COLORS["red"]))
    s.append(lines(114, 640, [
        "osint_findings (verified=0) son afirmaciones de terceros; findings exige evidencia propia y validación.",
        "Promoción a hallazgo: validación activa con autorización AUTH vigente + evidencia sellada SHA-256.",
    ], size=10.4, lh=18, fill=MUTED))
    s.append(panel(998, 580, 556, 120, fill="#FFFFFF", stroke="#A7F3D0", rx=14, shadow=False))
    s.append(tile(1016, 596, 36, "RP", COLORS["emerald"], font_size=11, rx=9))
    s.append(t(1064, 616, "generate_osint_report.py", size=12.5, weight=800, mono=True))
    s.append(lines(1064, 640, [
        "Jinja2 → informe OSINT Markdown/PDF",
        "--register → report_versions + hash · fuentes y confidence",
    ], size=10.2, lh=18, fill=MUTED))
    s.append(poly([(1390, 510), (1390, 578)], "emerald"))
    s.append(close_svg(w, h, "docs/assets/diagrams/osint-flow.svg", "BruceOfficeV1.0 · OSINT"))
    return "".join(s)


if __name__ == "__main__":
    files = {
        "agent-team.svg": agent_team(),
        "authorization-gate.svg": authorization_gate(),
        "evidence-integrity.svg": evidence_integrity(),
        "osint-flow.svg": osint_flow(),
    }
    for rel, content in files.items():
        p = OUT / rel
        p.write_text(content, encoding="utf-8")
        print("wrote", p, len(content))
