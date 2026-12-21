"""Utilidades SVG para los diagramas de documentación de BruceOfficeV1.0."""

from __future__ import annotations

from html import escape

FONT = "Lato, 'DejaVu Sans', Arial, sans-serif"
MONO = "'DejaVu Sans Mono', 'DejaVu Sans', monospace"

INK = "#0F172A"
MUTED = "#475569"
FAINT = "#64748B"
LINE = "#CBD5E1"
SOFT = "#E2E8F0"
BG = "#F8FAFC"

COLORS = {
    "slate": "#64748B",
    "red": "#DC2626",
    "cyan": "#0891B2",
    "emerald": "#059669",
    "amber": "#D97706",
    "violet": "#7C3AED",
    "blue": "#2563EB",
    "orange": "#EA580C",
    "lime": "#65A30D",
    "indigo": "#4F46E5",
    "purple": "#9333EA",
    "pink": "#DB2777",
    "navy": "#0F172A",
}
TINTS = {
    "red": "#FEE2E2",
    "cyan": "#CFFAFE",
    "emerald": "#D1FAE5",
    "amber": "#FEF3C7",
    "violet": "#EDE9FE",
    "blue": "#DBEAFE",
    "orange": "#FFEDD5",
    "lime": "#ECFCCB",
    "indigo": "#E0E7FF",
    "purple": "#F3E8FF",
    "pink": "#FCE7F3",
    "slate": "#F1F5F9",
    "navy": "#E2E8F0",
}


def _marker_id(color: str) -> str:
    if color in COLORS:
        return color
    for name, hexv in COLORS.items():
        if hexv.lower() == color.lower():
            return name
    return "slate"


def _c(color: str) -> str:
    return COLORS.get(color, color)


def esc(text: object) -> str:
    return escape(str(text), quote=True)


def defs() -> str:
    markers = []
    for name, hexv in COLORS.items():
        markers.append(
            f'<marker id="arr-{name}" viewBox="0 0 10 10" refX="8.5" refY="5" '
            f'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0,0.5 L9,5 L0,9.5 z" fill="{hexv}"/></marker>'
        )
    return f"""
<defs>
  <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">
    <feDropShadow dx="0" dy="6" stdDeviation="10" flood-color="#0F172A" flood-opacity="0.08"/>
  </filter>
  <filter id="shadow-soft" x="-20%" y="-20%" width="140%" height="140%">
    <feDropShadow dx="0" dy="3" stdDeviation="5" flood-color="#0F172A" flood-opacity="0.06"/>
  </filter>
  <pattern id="dots" width="26" height="26" patternUnits="userSpaceOnUse">
    <circle cx="1.2" cy="1.2" r="1.2" fill="#E2E8F0"/>
  </pattern>
  <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
    <path d="M40 0 L0 0 0 40" fill="none" stroke="#FFFFFF" stroke-opacity="0.045" stroke-width="1"/>
  </pattern>
  <linearGradient id="hdr" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#070B14"/>
    <stop offset="0.65" stop-color="#0B1526"/>
    <stop offset="1" stop-color="#101D33"/>
  </linearGradient>
  <linearGradient id="accent" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#EF4444"/>
    <stop offset="0.5" stop-color="#F59E0B"/>
    <stop offset="1" stop-color="#06B6D4"/>
  </linearGradient>
  <linearGradient id="hero-bg" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="#050810"/>
    <stop offset="0.55" stop-color="#0B1526"/>
    <stop offset="1" stop-color="#13233D"/>
  </linearGradient>
  <radialGradient id="sweep" cx="0.5" cy="0.5" r="0.5">
    <stop offset="0" stop-color="#22D3EE" stop-opacity="0.45"/>
    <stop offset="1" stop-color="#22D3EE" stop-opacity="0"/>
  </radialGradient>
  {"".join(markers)}
</defs>
"""


def header(w: int, eyebrow: str, title: str, subtitle: str, tag: str) -> str:
    return f"""
<rect width="{w}" height="112" fill="url(#hdr)"/>
<rect width="{w}" height="112" fill="url(#grid)"/>
<rect x="0" y="0" width="5" height="112" fill="url(#accent)"/>
<text x="46" y="33" font-family="{FONT}" font-size="11.5" font-weight="800"
      letter-spacing="2.2" fill="#FCA5A5">{esc(eyebrow)}</text>
<text x="46" y="70" font-family="{FONT}" font-size="28" font-weight="900" fill="#F8FAFC">{esc(title)}</text>
<text x="46" y="94" font-family="{FONT}" font-size="13.5" font-weight="500" fill="#94A3B8">{esc(subtitle)}</text>
<text x="{w - 46}" y="56" text-anchor="end" font-family="{MONO}" font-size="11.5"
      fill="#94A3B8">{esc(tag)}</text>
<text x="{w - 46}" y="76" text-anchor="end" font-family="{FONT}" font-size="11" font-weight="700"
      letter-spacing="1.4" fill="#475569">BRUCEOFFICE V1.0</text>
<rect x="0" y="109" width="{w}" height="3" fill="url(#accent)"/>
"""


def footer(w: int, h: int, left: str, right: str) -> str:
    return f"""
<line x1="46" y1="{h - 34}" x2="{w - 46}" y2="{h - 34}" stroke="#E2E8F0" stroke-width="1"/>
<text x="46" y="{h - 14}" font-family="{MONO}" font-size="10.5" fill="#94A3B8">{esc(left)}</text>
<text x="{w - 46}" y="{h - 14}" text-anchor="end" font-family="{FONT}" font-size="10.5"
      font-weight="600" fill="#94A3B8">{esc(right)}</text>
"""


def doc(w: int, h: int, eyebrow: str, title: str, subtitle: str, tag: str, footer_left: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
{defs()}
<rect width="{w}" height="{h}" fill="{BG}"/>
<rect y="112" width="{w}" height="{h - 112}" fill="url(#dots)"/>
{header(w, eyebrow, title, subtitle, tag)}
"""


def panel(x: float, y: float, w: float, h: float, fill: str = "#FFFFFF", stroke: str = SOFT,
          rx: float = 14, shadow: bool = True, dash: str | None = None, sw: float = 1.2,
          opacity: float = 1.0) -> str:
    filt = ' filter="url(#shadow-soft)"' if shadow else ""
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{sw}" opacity="{opacity}"{dash_attr}{filt}/>')


def t(x: float, y: float, text: str, size: float = 14, weight: int = 500, fill: str = INK,
      anchor: str = "start", mono: bool = False, ls: float | None = None,
      italic: bool = False, opacity: float | None = None) -> str:
    fam = MONO if mono else FONT
    extra = ""
    if ls is not None:
        extra += f' letter-spacing="{ls}"'
    if italic:
        extra += ' font-style="italic"'
    if opacity is not None:
        extra += f' opacity="{opacity}"'
    return (f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{esc(text)}</text>')


def lines(x: float, y: float, items: list[str], size: float = 12.5, lh: float = 20,
          mono: bool = False, fill: str = MUTED, weight: int = 500) -> str:
    out = []
    for i, item in enumerate(items):
        out.append(t(x, y + i * lh, item, size=size, weight=weight, fill=fill, mono=mono))
    return "".join(out)


def chip_w(label: str, size: float = 11, padx: float = 10, mono: bool = False,
           weight: int = 700) -> float:
    factor = 0.61 if mono else 0.555
    return len(str(label)) * size * factor + 2 * padx + 2


def chip(x: float, y: float, label: str, fill: str = "#F1F5F9", color: str = INK,
         size: float = 11, padx: float = 10, h: float = 24, mono: bool = False,
         weight: int = 700, stroke: str | None = None) -> tuple[str, float]:
    w = chip_w(label, size, padx, mono, weight)
    strokestr = f' stroke="{stroke}" stroke-width="1"' if stroke else ""
    svg = (f'<rect x="{x}" y="{y}" width="{w:.1f}" height="{h}" rx="{h / 2:.1f}" fill="{fill}"{strokestr}/>'
           + t(x + padx, y + h / 2 + size * 0.35, label, size=size, weight=weight, fill=color,
               mono=mono))
    return svg, w


def tile(x: float, y: float, size: float, label: str, fill: str, color: str = "#FFFFFF",
         font_size: float | None = None, rx: float = 12) -> str:
    fs = font_size or size * 0.42
    return (f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{rx}" fill="{fill}"/>'
            + t(x + size / 2, y + size / 2 + fs * 0.35, label, size=fs, weight=900, fill=color,
                anchor="middle"))


def arrow(x1: float, y1: float, x2: float, y2: float, color: str = "slate", width: float = 2.2,
          dash: str | None = None, double: bool = False) -> str:
    mk = _marker_id(color)
    hexv = _c(color)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    start = f' marker-start="url(#arr-{mk})"' if double else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{hexv}" '
            f'stroke-width="{width}" stroke-linecap="round"{dash_attr} '
            f'marker-end="url(#arr-{mk})"{start}/>')


def poly(points: list[tuple[float, float]], color: str = "slate", width: float = 2.2,
         dash: str | None = None, arrow_end: bool = True, arrow_start: bool = False) -> str:
    mk = _marker_id(color)
    hexv = _c(color)
    d = "M" + " L".join(f"{x},{y}" for x, y in points)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    start = f' marker-start="url(#arr-{mk})"' if arrow_start else ""
    end = f' marker-end="url(#arr-{mk})"' if arrow_end else ""
    return (f'<path d="{d}" fill="none" stroke="{hexv}" stroke-width="{width}" '
            f'stroke-linejoin="round" stroke-linecap="round"{dash_attr}{start}{end}/>')


def section_label(x: float, y: float, text: str, color: str = "red") -> str:
    return t(x, y, text.upper(), size=11, weight=800, fill=_c(color), ls=1.8)


def num_badge(cx: float, cy: float, r: float, label: str, fill: str, color: str = "#FFFFFF",
              size: float | None = None) -> str:
    fs = size or r * 0.95
    return (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>'
            + t(cx, cy + fs * 0.35, label, size=fs, weight=900, fill=color, anchor="middle"))


def close_svg(w: int, h: int, left: str, right: str) -> str:
    return footer(w, h, left, right) + "</svg>\n"
