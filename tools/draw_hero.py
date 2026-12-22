"""Draw the hero and his shield at the arena's native resolution and store them in sprites.json.

The hero is built from shaded shapes (lit from the top left) with selective outlines, in 5-tone
colour ramps. The four gear slots get their ramps from the gear tier in the game (sprites.js
paintGear); the colours stored here are Bronze, the starting tier.

    python tools/draw_hero.py               # rewrite the "hero" section of sprites.json
    python tools/draw_hero.py preview.png   # also render the poses, scaled up (needs pillow)
"""
import json
import math
import sys
from pathlib import Path

SPRITES = Path(__file__).resolve().parent.parent / "gamify" / "static" / "sprites.json"

W, H = 48, 54
LIGHT = (-0.55, -0.65, 0.53)
_l = math.sqrt(sum(c * c for c in LIGHT)); LIGHT = tuple(c / _l for c in LIGHT)

# Ramps: 0 outline, 1 deep, 2 dark, 3 light, 4 hi.
RAMPS = {
    "skin":  ["#4a2020", "#a05040", "#d88868", "#f8c098", "#fce0c8"],
    "hair":  ["#200c10", "#58201c", "#943c24", "#d06c30", "#f0a050"],
    "cape":  ["#100828", "#281c68", "#3c3ca8", "#5c74e0", "#90b0f8"],
    "cloth": ["#282040", "#686090", "#a8a8cc", "#e8e8f4", "#ffffff"],
    "leather": ["#200c04", "#4c2810", "#7c4820", "#b07038", "#d89858"],
    "gold":  ["#3c2000", "#8c5800", "#d09818", "#f8d040", "#fff0a0"],
    "plume": ["#300410", "#78101c", "#c02830", "#f05048", "#ff9080"],
    "eye":   ["#080818", "#102050", "#2050a0", "#4890e0", "#ffffff"],
    "suit":  ["#0c0c1c", "#1c1c38", "#303058", "#4c4c80", "#7070b0"],
    # gear slots, recoloured by tier in the game
    "helm":  None, "armor": None, "sword": None, "shield": None,
}
BRONZE = {"light": "#e4a050", "dark": "#a85c1c", "hi": "#fcd8a8"}


def mix(a, b, t):
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]; b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def tier_ramp(t):
    """outline, deep, dark, light, hi; sprites.js tierRamp() derives the same from a tier."""
    return [mix(t["dark"], "#000000", 0.62), mix(t["dark"], "#000000", 0.3), t["dark"], t["light"], t["hi"]]


GEAR = ["helm", "armor", "sword", "shield"]
for g in GEAR:
    RAMPS[g] = tier_ramp(BRONZE)


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.mat = [[None] * w for _ in range(h)]
        self.shade = [[0] * w for _ in range(h)]
        self.layer = [[-1] * w for _ in range(h)]
        self.n = 0
        self.nooutline = set()

    def put(self, x, y, mat, s, layer=None):
        x, y = int(x), int(y)
        if 0 <= x < self.w and 0 <= y < self.h:
            self.mat[y][x] = mat; self.shade[y][x] = max(0, min(4, s))
            self.layer[y][x] = self.n if layer is None else layer

    def begin(self, outline=True):
        self.n += 1
        if not outline: self.nooutline.add(self.n)
        return self.n


def lit(nx, ny, cap=4, bias=0.0):
    nz = math.sqrt(max(0.0, 1 - nx * nx - ny * ny))
    d = nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2] + bias
    s = 4 if d > 0.9 else 3 if d > 0.5 else 2 if d > 0.1 else 1
    return min(s, cap)


def ellipse(c, cx, cy, rx, ry, mat, cap=4, bias=0.0, outline=True, flat=None):
    c.begin(outline)
    for y in range(int(cy - ry - 1), int(cy + ry + 2)):
        for x in range(int(cx - rx - 1), int(cx + rx + 2)):
            nx, ny = (x + .5 - cx) / rx, (y + .5 - cy) / ry
            if nx * nx + ny * ny <= 1:
                c.put(x, y, mat, flat if flat is not None else lit(nx * .9, ny * .9, cap, bias))


def inside(px, py, pts):
    hit = False
    for i in range(len(pts)):
        (x1, y1), (x2, y2) = pts[i], pts[i - 1]
        if (y1 > py) != (y2 > py) and px < (x2 - x1) * (py - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def poly(c, pts, mat, shade_fn=None, cap=4, outline=True, flat=None):
    c.begin(outline)
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, max(1, (x1 - x0) / 2), max(1, (y1 - y0) / 2)
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            if inside(x + .5, y + .5, pts):
                if flat is not None: s = flat
                elif shade_fn: s = shade_fn(x, y)
                else: s = lit((x + .5 - cx) / rx * .85, (y + .5 - cy) / ry * .5, cap)
                c.put(x, y, mat, s)


def blade(c, x0, y0, x1, y1, width, mat, tip=True):
    """A straight blade from hilt (x0,y0) to tip (x1,y1): bright edge, ridge, dark edge."""
    c.begin()
    L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L; px, py = -uy, ux
    for y in range(int(min(y0, y1)) - 4, int(max(y0, y1)) + 5):
        for x in range(int(min(x0, x1)) - 4, int(max(x0, x1)) + 5):
            dx, dy = x + .5 - x0, y + .5 - y0
            t = dx * ux + dy * uy; d = dx * px + dy * py
            if t < 0 or t > L: continue
            half = width / 2 * (min(1, (L - t) / 3.0) if tip else 1)
            if abs(d) <= half:
                lightside = (px * LIGHT[0] + py * LIGHT[1]) * d > 0
                s = 4 if abs(d) < 0.55 else (3 if lightside else 2)
                c.put(x, y, mat, s)


def line(c, x0, y0, x1, y1, mat, s, width=1.0, outline=True):
    c.begin(outline)
    L = max(1e-6, math.hypot(x1 - x0, y1 - y0)); ux, uy = (x1 - x0) / L, (y1 - y0) / L
    for y in range(int(min(y0, y1)) - 3, int(max(y0, y1)) + 4):
        for x in range(int(min(x0, x1)) - 3, int(max(x0, x1)) + 4):
            dx, dy = x + .5 - x0, y + .5 - y0
            t = max(0, min(L, dx * ux + dy * uy))
            if math.hypot(dx - t * ux, dy - t * uy) <= width / 2:
                c.put(x, y, mat, s)


def finish(c):
    """Selective outlines: silhouette pixels take their material's outline tone; where a shape
    meets one drawn later (in front), the shape behind gets its outline tone on that edge."""
    out = [[(c.mat[y][x], c.shade[y][x]) for x in range(c.w)] for y in range(c.h)]
    for y in range(c.h):
        for x in range(c.w):
            m = c.mat[y][x]
            if m is None or c.layer[y][x] in c.nooutline: continue
            edge = False
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                X, Y = x + dx, y + dy
                if not (0 <= X < c.w and 0 <= Y < c.h) or c.mat[Y][X] is None:
                    edge = True; break
                if c.layer[Y][X] > c.layer[y][x] and c.mat[Y][X] != m and c.layer[Y][X] not in c.nooutline:
                    edge = True; break
            if edge: out[y][x] = (m, 0)
    return out


# ---------------------------------------------------------------- the hero

def head(c, hx, hy, tilt=0):
    """Head centred near (hx, hy), facing right. Open-faced helm with a plume, bangs, big eyes."""
    # plume streaming back from the helm crest
    poly(c, [(hx - 2, hy - 8), (hx - 6, hy - 10), (hx - 12, hy - 8), (hx - 15, hy - 4), (hx - 14, hy - 1),
             (hx - 11, hy - 3), (hx - 8, hy - 4), (hx - 4, hy - 5)], "plume",
         shade_fn=lambda x, y: 3 if (x + y) % 5 == 0 else (2 if y > hy - 5 else 3))
    # hair at the back of the neck
    poly(c, [(hx - 6, hy + 1), (hx - 9, hy + 7), (hx - 6, hy + 6), (hx - 7, hy + 9), (hx - 3, hy + 6), (hx - 2, hy + 2)], "hair")
    # neck
    poly(c, [(hx - 2, hy + 6), (hx + 3, hy + 6), (hx + 3, hy + 11), (hx - 2, hy + 11)], "skin", flat=1)
    # face
    ellipse(c, hx + 1.5, hy + 2, 6.4, 6.6, "skin", cap=3, bias=0.2)
    # jaw / chin to the right
    poly(c, [(hx + 1, hy + 4), (hx + 7, hy + 3), (hx + 6, hy + 7), (hx + 3, hy + 9), (hx - 1, hy + 8)], "skin", cap=3,
         shade_fn=lambda x, y: 2 if y >= hy + 7 else 3)
    # helm dome
    ellipse(c, hx - 0.5, hy - 3, 7.2, 5.6, "helm")
    # cheek guard down the back of the face
    poly(c, [(hx - 7.5, hy - 3), (hx - 3, hy - 2), (hx - 2, hy + 3), (hx - 4, hy + 6), (hx - 7.5, hy + 3)], "helm")
    # brow band in gold
    line(c, hx - 6, hy - 1.5, hx + 7, hy - 2.5, "gold", 3, width=1.4)
    # crest ridge
    line(c, hx - 4, hy - 8, hx + 4, hy - 7, "helm", 4, width=1.0, outline=False)
    # bangs falling under the brow band
    for bx, by, l in ((hx - 1, hy - 1, 4), (hx + 2, hy - 1.5, 3), (hx + 6, hy - 2, 2.5)):
        poly(c, [(bx - 1.8, by), (bx + 1.4, by), (bx + 0.6, by + l)], "hair", shade_fn=lambda x, y: 3 if y < hy + 1 else 2)
    # eye (big, facing right) and a hint of the far eye
    ex, ey = hx + 4, hy + 2
    c.begin(False)
    for dy in range(4):
        c.put(ex, ey + dy, "eye", 0)
        c.put(ex + 1, ey + dy, "eye", 2 if dy > 1 else 1)
    c.put(ex + 1, ey + 1, "eye", 4)
    c.put(ex, ey - 1, "hair", 1); c.put(ex + 1, ey - 1, "hair", 1); c.put(ex + 2, ey - 1, "hair", 1)
    c.put(hx + 7, ey + 1, "eye", 0); c.put(hx + 7, ey + 2, "eye", 1)
    # mouth and cheek
    c.put(hx + 5, hy + 7, "skin", 1)
    c.put(hx + 2, hy + 5, "skin", 4)


def body(c, x, y, lean=0):
    """Torso with pauldrons, belt and tabard; (x, y) is the neck."""
    L = lean
    # tabard skirt
    poly(c, [(x - 6 + L, y + 13), (x + 7 + L, y + 13), (x + 8, y + 21), (x + 3, y + 20), (x, y + 22),
             (x - 3, y + 20), (x - 7, y + 21)], "cape",
         shade_fn=lambda X, Y: 1 if X < x - 3 or Y > y + 19 else (3 if X > x + 3 + L else 2))
    # gold trim and emblem on the tabard
    line(c, x - 6, y + 19.5, x + 7, y + 19.5, "gold", 2, width=1, outline=False)
    line(c, x + 1 + L, y + 14, x + 1, y + 18, "gold", 3, width=1.2, outline=False)
    # breastplate
    poly(c, [(x - 6 + L, y + 1), (x + 6 + L, y + 1), (x + 7 + L, y + 6), (x + 5 + L, y + 12), (x - 4 + L, y + 12),
             (x - 6 + L, y + 6)], "armor",
         shade_fn=lambda X, Y: lit((X - x - L - 1) / 7.5, (Y - y - 5) / 8, 4, 0.1))
    # chest ridge and plate line
    line(c, x + 1 + L, y + 3, x + 1 + L, y + 10, "armor", 4, outline=False)
    line(c, x - 5 + L, y + 9, x + 6 + L, y + 9, "armor", 1, outline=False)
    # belt with buckle
    poly(c, [(x - 6 + L, y + 11), (x + 7 + L, y + 11), (x + 7 + L, y + 14), (x - 6 + L, y + 14)], "leather")
    poly(c, [(x + 1 + L, y + 11), (x + 4 + L, y + 11), (x + 4 + L, y + 14), (x + 1 + L, y + 14)], "gold")
    # pauldrons
    ellipse(c, x - 6 + L, y + 3, 4.2, 3.6, "armor")
    ellipse(c, x + 6 + L, y + 3, 4.2, 3.6, "armor")
    line(c, x - 9 + L, y + 5, x - 3 + L, y + 5, "gold", 3, width=1.0)
    line(c, x + 3 + L, y + 5, x + 9 + L, y + 5, "gold", 3, width=1.0)


def legs(c, x, y, stance=0):
    """Legs from the hips at (x, y) down to the ground at y+19."""
    for lx, back in ((x - 3 - stance, True), (x + 3 + stance, False)):
        poly(c, [(lx - 2.5, y), (lx + 2.5, y), (lx + 2.5, y + 8), (lx - 2.5, y + 8)], "suit",
             shade_fn=lambda X, Y, lx=lx, back=back: (3 if X > lx else 2) - (1 if back else 0))
        # greave
        poly(c, [(lx - 2.8, y + 7), (lx + 2.8, y + 7), (lx + 2.5, y + 14), (lx - 2.5, y + 14)], "armor",
             shade_fn=lambda X, Y, lx=lx, back=back: (lit((X + .5 - lx) / 3, -0.2) - (1 if back else 0)))
        ellipse(c, lx, y + 8, 2.6, 1.8, "armor", bias=-0.2 if back else 0)  # knee
        # boot
        poly(c, [(lx - 3, y + 14), (lx + 2.5, y + 14), (lx + 3, y + 17), (lx + 5.5, y + 18), (lx + 5.5, y + 20),
                 (lx - 3, y + 20)], "leather", shade_fn=lambda X, Y, back=back: (2 if Y > y + 18 else 3) - (1 if back else 0))


def cape(c, x, y, sway=0):
    """Cape hanging from the shoulders at (x, y), billowing back to the left."""
    pts = [(x - 2, y), (x + 3, y), (x + 2, y + 10), (x + 1, y + 24), (x - 4, y + 27), (x - 8, y + 26),
           (x - 12 - sway, y + 28), (x - 15 - sway, y + 24), (x - 12 - sway, y + 14), (x - 8, y + 5)]
    def fold(X, Y):
        f = math.sin((X - x) * 0.85 + (Y - y) * 0.25)
        return 3 if f > 0.55 else 2 if f > -0.4 else 1
    poly(c, pts, "cape", shade_fn=fold)
    # gold trim along the hem
    line(c, x - 15 - sway, y + 24, x - 12 - sway, y + 28, "gold", 2, width=1.2, outline=False)


def arm_far(c, sx, sy, hx, hy):
    line(c, sx, sy, hx, hy, "suit", 1, width=3.2)


def arm_near(c, sx, sy, ex, ey, hx, hy):
    line(c, sx, sy, ex, ey, "suit", 3, width=3.4)
    line(c, ex, ey, hx, hy, "armor", 3, width=3.6)       # vambrace
    ellipse(c, hx, hy, 2.2, 2.2, "leather")               # gauntlet


def sword(c, hx, hy, ang, length=20):
    """Sword gripped at (hx, hy), blade pointing at angle ang (degrees, 0 = right, -90 = up)."""
    a = math.radians(ang); ux, uy = math.cos(a), math.sin(a); px, py = -uy, ux
    # pommel and grip behind the hand
    line(c, hx - ux * 3, hy - uy * 3, hx, hy, "leather", 2, width=1.6)
    ellipse(c, hx - ux * 4, hy - uy * 4, 1.3, 1.3, "gold", flat=3)
    gx, gy = hx + ux * 1.6, hy + uy * 1.6
    blade(c, gx, gy, gx + ux * length, gy + uy * length, 3.4, "sword")
    line(c, gx - px * 3.4, gy - py * 3.4, gx + px * 3.4, gy + py * 3.4, "gold", 3, width=1.8)


def swoosh(c, cx, cy, r, a0, a1):
    c.begin(False)
    for i in range(80):
        a = math.radians(a0 + (a1 - a0) * i / 79)
        for k, s in ((0, 4), (1, 4), (2, 3), (3, 2)):
            if i / 79 > 0.2 * k:
                c.put(cx + math.cos(a) * (r - k), cy + math.sin(a) * (r - k), "cloth", s)


def hero(pose):
    c = Canvas(W, H)
    G = 52                      # ground row (feet end at G)
    if pose == "idle":
        nx, ny, lean = 17, 22, 0
        cape(c, nx, ny + 1)
        arm_far(c, nx - 6, ny + 4, nx - 7, ny + 13)
        legs(c, nx, G - 20)
        body(c, nx, ny, lean)
        head(c, nx + 1, ny - 9)
        sword(c, nx + 10, ny + 11, -55)
        arm_near(c, nx + 6, ny + 4, nx + 8, ny + 8, nx + 10, ny + 11)
    elif pose == "windup":
        nx, ny, lean = 16, 23, -1
        cape(c, nx, ny + 1, sway=1)
        legs(c, nx, G - 20, stance=1)
        body(c, nx, ny, lean)
        head(c, nx, ny - 9)
        sword(c, nx - 4, ny + 11, 195, 19)
        arm_near(c, nx + 5, ny + 4, nx + 2, ny + 9, nx - 4, ny + 11)
    elif pose == "slash":
        nx, ny, lean = 19, 23, 1
        swoosh(c, nx + 6, ny + 6, 19, -110, 25)
        cape(c, nx, ny + 1, sway=3)
        legs(c, nx, G - 20, stance=2)
        body(c, nx, ny, lean)
        head(c, nx + 2, ny - 9)
        sword(c, nx + 12, ny + 9, 18, 19)
        arm_near(c, nx + 6, ny + 4, nx + 9, ny + 6, nx + 12, ny + 9)
    return finish(c)


def kite_shield():
    c = Canvas(15, 19)
    pts = [(0.5, 1), (14.5, 1), (14.5, 8), (12, 13), (7.5, 18.5), (3, 13), (0.5, 8)]
    poly(c, pts, "shield", shade_fn=lambda x, y: lit((x - 6.5) / 8, (y - 7) / 12, 4, 0.05))
    # rim and a gold sunburst boss
    line(c, 7.5, 3, 7.5, 15, "gold", 3, width=1.4, outline=False)
    line(c, 3, 7, 12, 7, "gold", 3, width=1.4, outline=False)
    ellipse(c, 7.5, 7, 2.2, 2.2, "gold", outline=False)
    c.begin(False); c.put(7, 6, "gold", 4)
    return finish(c)


# ---------------------------------------------------------------- output

MATS = list(RAMPS)
CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!#$%&*+=?@^~<>"


def letter(mat, s):
    return CHARS[MATS.index(mat) * 5 + s]


def rows_of(grid):
    return ["".join("." if m is None else letter(m, s) for m, s in row) for row in grid]


def preview(frames, path, scale=6):
    from PIL import Image
    grids = list(frames.values())
    w = sum(len(g[0]) + 4 for g in grids)
    sheet = Image.new("RGBA", (w * scale, H * scale), (60, 44, 92, 255))
    x = 0
    for g in grids:
        for y, row in enumerate(g):
            for X, (m, s) in enumerate(row):
                if m is None: continue
                rgb = tuple(int(RAMPS[m][s][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
                sheet.paste(rgb, ((x + X) * scale, y * scale, (x + X + 1) * scale, (y + 1) * scale))
        x += len(g[0]) + 4
    sheet.save(path)


def main():
    frames = {f"knight_{p}": hero(p) for p in ("idle", "windup", "slash")}
    frames["shield"] = kite_shield()
    palette = {letter(m, s): RAMPS[m][s] for m in MATS for s in range(5)}
    data = json.loads(SPRITES.read_text())
    data["hero"] = {
        "palette": palette,
        "gear_ramps": {m: "".join(letter(m, s) for s in range(5)) for m in GEAR},
        "bob_row": 34,  # the idle "breath" frame drops everything above this row by a pixel
        "sprites": {name: rows_of(g) for name, g in frames.items()},
    }
    SPRITES.write_text(json.dumps(data, indent=2) + "\n")
    print(f"wrote the hero into {SPRITES}")
    if len(sys.argv) > 1:
        preview(frames, sys.argv[1])
        print(f"wrote {sys.argv[1]}")


if __name__ == "__main__":
    main()
