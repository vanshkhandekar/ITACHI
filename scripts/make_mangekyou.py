#!/usr/bin/env python3
"""Generate ITACHI Mangekyou artwork from exact vector geometry.

Design (user-approved reference direction, original geometry):
flat crimson disc, one connected black three-blade pinwheel
(each blade an exact 120-degree rotation of the same Bezier blade,
tips at 0.94R), thin black inner ring behind the blades at 0.75R,
small red centre dot. No texture, no rim, no glow baked in.
Outputs SVG (source of truth) + PNG/WebP renders for dashboard,
sidebar/favicon, README and the Go floating-eye embed.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RED = (229, 9, 34)        # #E50922 flat crimson
RED_CSS = "#E50922"
BLACK = (5, 1, 3)

# One blade as a curved sickle: a spiral centreline from centre to tip
# (tip at top, base rotated 48 degrees, giving the pinwheel sweep),
# tapering to a point at the tip and widening through the middle.
def blade_points(n=72):
    left, right = [], []
    for i in range(n + 1):
        t = i / n
        r = 0.08 + 0.86 * t
        phi = math.radians(-90 + 48 * (1 - t) ** 1.25)
        half = math.radians(29 * (1 - t) ** 0.8 * min(1.0, t * 3 + 0.8))
        left.append((r * math.cos(phi - half), r * math.sin(phi - half)))
        right.append((r * math.cos(phi + half), r * math.sin(phi + half)))
    return left + right[::-1]


def rotate(pts, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return [(x*c - y*s, x*s + y*c) for x, y in pts]


def svg():
    def path(pts):
        d = "M " + " L ".join(f"{x*500+500:.1f} {y*500+500:.1f}" for x, y in pts) + " Z"
        return d
    blades = "".join(
        f'<path d="{path(rotate(blade_points(), d))}" fill="#050103"/>'
        for d in (0, 120, 240))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">
<circle cx="500" cy="500" r="500" fill="{RED_CSS}"/>
<circle cx="500" cy="500" r="375" fill="none" stroke="#050103" stroke-width="7"/>
{blades}
<circle cx="500" cy="500" r="115" fill="#050103"/>
<circle cx="500" cy="500" r="62" fill="{RED_CSS}"/>
</svg>
'''


def render(size):
    from PIL import Image, ImageDraw
    SS = 4  # supersample for clean edges
    S = size * SS
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    C = S / 2
    d.ellipse([0, 0, S, S], fill=RED + (255,))
    r = 0.75 * C
    d.ellipse([C-r, C-r, C+r, C+r], outline=BLACK + (255,), width=max(2, int(0.014*S)))
    for deg in (0, 120, 240):
        pts = [(C + x*C, C + y*C) for x, y in rotate(blade_points(), deg)]
        d.polygon(pts, fill=BLACK + (255,))
    r = 0.23 * C
    d.ellipse([C-r, C-r, C+r, C+r], fill=BLACK + (255,))
    r = 0.124 * C
    d.ellipse([C-r, C-r, C+r, C+r], fill=RED + (255,))
    return img.resize((size, size), Image.LANCZOS)


def main():
    assets = ROOT / "static" / "assets"
    (assets / "mangekyou.svg").write_text(svg())
    img = render(1024)
    img.save(assets / "mangekyou.png")
    img.save(assets / "mangekyou.webp", quality=92)
    img.save(ROOT / "companion-go" / "assets" / "mangekyou.png")
    render(512).save(ROOT / "packaging" / "desktop" / "itachi-512.png")
    print("mangekyou artwork regenerated: svg/png/webp/companion/icon")


if __name__ == "__main__":
    main()
