#!/usr/bin/env python3
"""Recolorea office.png a la paleta Cyberpunk 2077 (Night City)."""
import colorsys
import sys
from PIL import Image


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def cyber(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)

    # Grises / blancos: gradiente azul frío
    if s < 0.12:
        t = clamp((v - 0.2) / 0.8)
        return lerp((28, 34, 64), (232, 240, 255), t)

    # Azules / cian / piso y paredes
    if 0.50 <= h <= 0.72:
        if s >= 0.45 and v >= 0.85:
            return (0, 240, 255) if v >= 0.93 else (42, 127, 255)
        if s >= 0.40:
            t = clamp((v - 0.40) / 0.60)
            return lerp((10, 20, 45), (42, 127, 255), t)
        t = clamp((v - 0.30) / 0.65)
        return lerp((10, 12, 26), (46, 55, 104), t)

    # Verdes / lima
    if 0.25 <= h < 0.36:
        t = clamp((v - 0.40) / 0.55)
        return lerp((15, 40, 8), (168, 255, 62), t)
    if 0.36 <= h < 0.50:
        t = clamp((v - 0.40) / 0.55)
        return lerp((4, 40, 35), (0, 229, 160), t)

    # Amarillos / dorados / maderas
    if 0.04 <= h < 0.25:
        if s > 0.35:
            t = clamp((v - 0.55) / 0.45)
            return lerp((70, 45, 15), (252, 238, 10), t)
        return lerp((18, 14, 22), (120, 110, 90), v)

    # Rojos / magentas / granates
    if h < 0.04 or h >= 0.90:
        if s > 0.25:
            t = clamp((v - 0.20) / 0.70)
            return lerp((40, 8, 28), (255, 42, 109), t)
        return lerp((15, 10, 20), (90, 70, 85), v)

    # Violetas
    if 0.72 <= h < 0.90:
        t = clamp((v - 0.30) / 0.60)
        return lerp((25, 8, 45), (176, 38, 255), t)

    return (r, g, b)


def main(src, dst):
    im = Image.open(src).convert("RGBA")
    cache = {}
    out = Image.new("RGBA", im.size)
    src_px = im.load()
    dst_px = out.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = src_px[x, y]
            key = (r, g, b)
            if key not in cache:
                cache[key] = cyber(r, g, b)
            nr, ng, nb = cache[key]
            dst_px[x, y] = (nr, ng, nb, a)
    out.save(dst)
    print(f"OK: {src} -> {dst} ({w}x{h}, {len(cache)} colores)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
