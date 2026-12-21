"""Optimiza los PNG @2x de docs/assets con cuantización controlada.

Los diagramas son artefactos vectoriales con áreas planas: una paleta adaptativa
de 256 colores sin tramado reduce ~70 % el peso sin pérdida apreciable. Requiere
Pillow (`pip install pillow`, ya presente como dependencia de WeasyPrint).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent


def main() -> None:
    total_before = 0
    total_after = 0
    for png in sorted(ASSETS.rglob("*.png")):
        before = png.stat().st_size
        image = Image.open(png).convert("RGB")
        optimized = image.quantize(
            colors=256,
            method=Image.Quantize.MEDIANCUT,
            dither=Image.Dither.NONE,
        )
        optimized.save(png, format="PNG", optimize=True)
        after = png.stat().st_size
        total_before += before
        total_after += after
        print(f"{png.relative_to(ASSETS)}: {before // 1024} KB -> {after // 1024} KB")
    print(f"total: {total_before / 1_048_576:.2f} MB -> {total_after / 1_048_576:.2f} MB")


if __name__ == "__main__":
    main()
