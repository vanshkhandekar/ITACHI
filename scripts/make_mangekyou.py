#!/usr/bin/env python3
"""Generate ITACHI Mangekyou artwork from exact vector geometry.

Design (matched to the owner-supplied reference photo): flat bright-red
disc, ONE connected black three-blade pinwheel — long sharp sickle
blades whose tips reach 0.98R (near the disc edge), blades fat where
they merge at the centre and tapering over a long curve to a point,
each blade an exact 120-degree rotation, thin black inner ring at
0.72R passing behind the blades, small red centre dot sitting
directly in the black pinwheel mass (no separate black ring).
3D look (owner-approved geometry unchanged): radial iris shading
(light upper-left, deep edge), blade drop-shadow + bevel highlight,
glass gloss, inner rim shadow. Shape/proportions identical.
Outputs SVG (source of truth) + PNG/WebP renders for dashboard,
sidebar/favicon, README and the Go floating-eye embed.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RED = (245, 0, 15)        # #F5000F flat bright red (reference)
RED_CSS = "#F5000F"
BLACK = (5, 1, 3)
OFFSET = 5                # whole pinwheel rotated so top tip leans right, like reference


def blade_points(n=160, sweep=68, hmax=0.155, tip=0.98, asym=0.8,
                 peak=0.30, taper=1.15, base=0.85):
    """One sickle blade: spiral centreline from centre to a long sharp
    tip near the disc edge; absolute half-width fat at the merged base,
    widest at `peak`, then a long taper to a point at the tip."""
    centre = []
    for i in range(n + 1):
        t = i / n
        r = tip * t ** 0.9
        phi = math.radians(-90 + sweep * (1 - t) ** 1.25)
        centre.append((r * math.cos(phi), r * math.sin(phi), t))
    left, right = [], []
    for i, (x, y, t) in enumerate(centre):
        x0, y0, _ = centre[max(0, i - 1)]
        x1, y1, _ = centre[min(n, i + 1)]
        dx, dy = x1 - x0, y1 - y0
        m = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / m, dx / m
        if t < peak:
            h = hmax * (base + (1 - base) * (t / peak) ** 0.6)
        else:
            h = hmax * ((1 - t) / (1 - peak)) ** taper
        left.append((x + nx * h * asym, y + ny * h * asym))
        right.append((x - nx * h * (2 - asym), y - ny * h * (2 - asym)))
    return left + right[::-1]


def rotate(pts, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return [(x * c - y * s, x * s + y * c) for x, y in pts]


def svg():
    def path(pts):
        return "M " + " L ".join(f"{x*500+500:.1f} {y*500+500:.1f}" for x, y in pts) + " Z"
    blades = "".join(
        f'<path d="{path(rotate(blade_points(), OFFSET + d))}" fill="url(#blade)" filter="url(#bladeShadow)"/>'
        for d in (0, 120, 240))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">
<defs>
<radialGradient id="iris" cx="38%" cy="30%" r="78%">
<stop offset="0%" stop-color="#FF4030"/><stop offset="42%" stop-color="{RED_CSS}"/>
<stop offset="78%" stop-color="#D9000D"/><stop offset="100%" stop-color="#8F0009"/>
</radialGradient>
<linearGradient id="blade" x1="0" y1="0" x2="1" y2="1">
<stop offset="0%" stop-color="#33121B"/><stop offset="45%" stop-color="#0B0205"/>
<stop offset="100%" stop-color="#000000"/></linearGradient>
<radialGradient id="gloss" cx="50%" cy="50%" r="50%">
<stop offset="0%" stop-color="#FFFFFF" stop-opacity=".34"/>
<stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient>
<filter id="bladeShadow" x="-20%" y="-20%" width="140%" height="140%">
<feDropShadow dx="7" dy="12" stdDeviation="9" flood-color="#5C0007" flood-opacity=".65"/></filter>
<filter id="soft" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="26"/></filter>
<clipPath id="disc"><circle cx="500" cy="500" r="500"/></clipPath>
</defs>
<circle cx="500" cy="500" r="500" fill="url(#iris)"/>
<circle cx="500" cy="500" r="360" fill="none" stroke="#050103" stroke-width="9"/>
{blades}
<circle cx="500" cy="500" r="62" fill="url(#iris)"/>
<g clip-path="url(#disc)">
<circle cx="500" cy="500" r="492" fill="none" stroke="#4D0005" stroke-width="34" opacity=".5" filter="url(#soft)"/>
<ellipse cx="355" cy="245" rx="330" ry="185" fill="url(#gloss)" transform="rotate(-24 355 245)"/>
</g>
</svg>
'''


def render(size):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFilter
    SS = 4
    S = size * SS
    C = S / 2
    # radial iris shading: light upper-left, deep blood-red edge
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    dx, dy = (xx - 0.38 * S) / C, (yy - 0.30 * S) / C
    dist = np.sqrt(dx * dx + dy * dy) / 1.35
    t = np.clip(dist, 0, 1)
    stops = np.array([[255, 64, 48], [245, 0, 15], [217, 0, 13], [143, 0, 9]], np.float32)
    pos = np.array([0.0, 0.42, 0.78, 1.0], np.float32)
    rgb = np.stack([np.interp(t, pos, stops[:, i]) for i in range(3)], -1)
    disc = ((xx - C) ** 2 + (yy - C) ** 2) <= C * C
    arr = np.zeros((S, S, 4), np.uint8)
    arr[..., :3] = rgb.astype(np.uint8)
    arr[..., 3] = np.where(disc, 255, 0)
    img = Image.fromarray(arr, "RGBA")
    d = ImageDraw.Draw(img)
    r = 0.72 * C
    d.ellipse([C - r, C - r, C + r, C + r], outline=BLACK + (255,),
              width=max(2, int(0.009 * S)))
    blade_pts = [[(C + x * C, C + y * C)
                  for x, y in rotate(blade_points(), OFFSET + deg)]
                 for deg in (0, 120, 240)]
    # blade drop shadow (depth, geometry unchanged)
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    off = 0.014 * S
    for pts in blade_pts:
        sd.polygon([(x + off * 0.6, y + off) for x, y in pts], fill=(92, 0, 7, 170))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(0.010 * S)))
    d = ImageDraw.Draw(img)
    for pts in blade_pts:  # bevel highlight then black blade
        d.polygon([(x - off * 0.25, y - off * 0.35) for x, y in pts],
                  fill=(120, 28, 40, 255))
    for pts in blade_pts:
        d.polygon(pts, fill=BLACK + (255,))
    r = 0.124 * C
    d.ellipse([C - r, C - r, C + r, C + r], fill=RED + (255,))
    # inner rim shadow + glass gloss, clipped to disc
    rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(rim).ellipse([0, 0, S, S], outline=(77, 0, 5, 150),
                                width=int(0.035 * S))
    img.alpha_composite(rim.filter(ImageFilter.GaussianBlur(0.018 * S)))
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse([0.06 * S, 0.02 * S, 0.72 * S, 0.40 * S],
                                  fill=(255, 255, 255, 36))
    gloss = gloss.rotate(18, resample=Image.BICUBIC, center=(0.39 * S, 0.21 * S))
    gloss = gloss.filter(ImageFilter.GaussianBlur(0.045 * S))
    mask = Image.fromarray(np.where(disc, 255, 0).astype(np.uint8))
    img.paste(Image.alpha_composite(img, gloss), (0, 0), mask)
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
