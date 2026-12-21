"""Regenera todos los SVG de documentación (banner y diagramas).

Uso: python3 docs/assets/generator/build.py
Los SVG son la fuente de verdad; los PNG @2x se obtienen con render_svg.sh.
"""

from __future__ import annotations

import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    for name in ("gen_core.py", "gen_agents_sec.py", "gen_data_flows.py"):
        runpy.run_path(str(HERE / name), run_name="__main__")


if __name__ == "__main__":
    main()
