#!/usr/bin/env python3
"""Cálculo local de CVSS v3.1 base score (sin dependencias externas).

Implementa la fórmula oficial de FIRST para vectores `CVSS:3.1/...`.
Sirve para validar que `cvss_score` sea coherente con `cvss_vector`.
"""

from __future__ import annotations

import math

_AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}
_AC = {"L": 0.77, "H": 0.44}
_UI = {"N": 0.85, "R": 0.62}
_CIA = {"H": 0.56, "L": 0.22, "N": 0.0}
_PR_UNCHANGED = {"N": 0.85, "L": 0.62, "H": 0.27}
_PR_CHANGED = {"N": 0.85, "L": 0.68, "H": 0.5}


def cvss31_base_score(vector: str) -> float:
    """Devuelve el base score CVSS v3.1 redondeado hacia arriba a 1 decimal."""
    if not isinstance(vector, str) or not vector.startswith("CVSS:3.1/"):
        raise ValueError("Vector no es CVSS:3.1")
    parts: dict[str, str] = {}
    for token in vector.split("/")[1:]:
        if ":" not in token:
            raise ValueError(f"Token inválido en vector: {token}")
        k, v = token.split(":", 1)
        parts[k] = v.upper()
    try:
        av = _AV[parts["AV"]]
        ac = _AC[parts["AC"]]
        ui = _UI[parts["UI"]]
        scope = parts["S"]
        if scope not in ("U", "C"):
            raise ValueError("Scope inválido")
        c = _CIA[parts["C"]]
        i = _CIA[parts["I"]]
        a = _CIA[parts["A"]]
        pr = (_PR_CHANGED if scope == "C" else _PR_UNCHANGED)[parts["PR"]]
    except KeyError as exc:
        raise ValueError(f"Métrica faltante o inválida: {exc}") from exc

    iss = 1 - (1 - c) * (1 - i) * (1 - a)
    if scope == "C":
        impact = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15
    else:
        impact = 6.42 * iss

    exploitability = 8.22 * av * ac * pr * ui
    if impact <= 0:
        return 0.0
    if scope == "C":
        raw = min(1.08 * (impact + exploitability), 10.0)
    else:
        raw = min(impact + exploitability, 10.0)
    # Roundup oficial a un decimal.
    return math.ceil(round(raw * 10, 6)) / 10


def severity_from_score(score: float) -> str:
    """Clasifica una puntuación CVSS en Critical/High/Medium/Low/Info."""
    if score <= 0:
        return "Info"
    if score < 4.0:
        return "Low"
    if score < 7.0:
        return "Medium"
    if score < 9.0:
        return "High"
    return "Critical"
