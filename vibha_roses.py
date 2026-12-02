#!/usr/bin/env python3
"""
VIBHA  -  a romantic, fully animated ASCII rose experience for the terminal.

  1. A bouquet grows from the bottom of the screen; a rose vine climbs up and
     around the centre and every rose blooms, petal ring by petal ring.
  2. When all roses are open, glowing hearts emerge from between them.
  3. Hearts float up, pulse, expand and shrink, trailing colourful sparkles.
  4. VIBHA appears in the centre, wrapped in roses and orbiting hearts.
  5. Roses keep swaying, hearts keep floating - then everything dissolves
     and the whole story begins again, seamlessly.

Run:      python3 vibha_roses.py
Quit:     Ctrl+C
Needs:    Python 3.7+, no packages. A 256-colour, UTF-8 terminal at least
          76x28 (100x38 or bigger looks best). Windows: use Windows Terminal.
"""
import math
import os
import random
import shutil
import sys
import time

# ----------------------------------------------------------------- timeline --
BLOOM = 4.2            # seconds a rose takes to open
VINE_START = 2.0       # vine begins to climb
VINE_TIME = 7.0        # ...and reaches the top after this long
T_HEARTS = 13.6        # hearts begin to emerge (all roses are open)
T_NAME = 15.5          # VIBHA is revealed
T_LOOP = 56.0          # length of one full cycle
FADE_OUT = 3.5         # dissolve at the end of the cycle
FPS = 30

# ----------------------------------------------------------------- palettes --
PAL = {                # dark -> light, ANSI 256 colours
    "red":   [52, 88, 124, 160, 196, 210],
    "pink":  [89, 125, 162, 198, 205, 218],
    "white": [240, 245, 249, 252, 255, 231],
}
HEARTS = [             # edge, body, core, halo
    (203, 196, 160, 89),
    (211, 205, 198, 96),
    (219, 213, 207, 97),
    (225, 219, 213, 133),
    (177, 171, 135, 54),
    (231, 225, 219, 139),
]
SPARK_COLS = [226, 229, 231, 51, 87, 123, 213, 201, 207, 219, 159, 190, 214]
SPARK_CH = "✦✧*+·"
PETAL_COLS = [160, 196, 203, 205, 211, 218, 255, 252, 162]
NAME_GRAD = [231, 231, 225, 219, 213, 207, 201, 207, 213, 219, 225]
GREEN = [28, 34, 22, 40]

GLYPHS = [             # V I B H A  (5x5)
    ["X...X", "X...X", "X...X", ".X.X.", "..X.."],
    ["XXXXX", "..X..", "..X..", "..X..", "XXXXX"],
    ["XXXX.", "X...X", "XXXX.", "X...X", "XXXX."],
    ["X...X", "X...X", "XXXXX", "X...X", "X...X"],
    [".XXX.", "X...X", "XXXXX", "X...X", "X...X"],
]
BOW = [
    " .--.   .--. ",
    "(  ♥ \\ / ♥  )",
    " `--( @ )--' ",
    "     /|\\     ",
    "    / | \\    ",
]
BOW_COL = [207, 201, 213, 171, 135]
INV2PI = 1.0 / 6.283185307179586


def smooth(x):
    x = 0.0 if x < 0 else 1.0 if x > 1 else x
    return x * x * (3 - 2 * x)


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def line(x0, y0, x1, y1):
    n = int(max(abs(x1 - x0), abs(y1 - y0)))
    if n == 0:
        return [(x0, y0)]
    return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]


# cached geometry for roses: (ex, ey, radius, angle, light-numerator)
_TAB = {}


def tab(dx, dy):
    k = (dx, dy)
    v = _TAB.get(k)
    if v is None:
        ex = dx * 0.5
        v = (ex, dy, math.hypot(ex, dy), math.atan2(dy, ex), -ex * 0.5 - dy)
        _TAB[k] = v
    return v


# ------------------------------------------------------------------- canvas --
class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.diss = 0.0
        self.thr = [[random.random() for _ in range(w)] for _ in range(h)]
        self.clear()

    def clear(self):
        self.ch = [[" "] * self.w for _ in range(self.h)]
        self.co = [[0] * self.w for _ in range(self.h)]

    def put(self, x, y, c, col, a=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            th = self.thr[y][x]
            if th < self.diss or (a < 1.0 and th > a):
                return
            self.ch[y][x] = c
            self.co[y][x] = col

    def putf(self, x, y, c, col, a=1.0):
        self.put(int(math.floor(x + 0.5)), int(math.floor(y + 0.5)), c, col, a)

    def rows(self):
        out = []
        for y in range(self.h):
            row, last = [], -1
            chs, cos = self.ch[y], self.co[y]
            for x in range(self.w):
                c = chs[x]
                if c == " ":
                    row.append(" ")
                    continue
                col = cos[x]
                if col != last:
                    row.append("\x1b[38;5;%dm" % col)
                    last = col
                row.append(c)
            out.append("".join(row))
        return out


# -------------------------------------------------------------------- world --
class World:
    def __init__(self, cols, rows):
        self.W = min(cols - 1, 130)
        self.H = min(rows - 1, 50)
        W, H = self.W, self.H
        self.cv = Canvas(W, H)
        R = clamp(min(H * 0.12, W * 0.05 - 0.5), 2.2, 6.4)
        self.R = R
        y_t, y_b = R + 2, H - 9
        self.y_t, self.y_b = y_t, y_b
        self.cx = W / 2.0
        self.cy = (y_t + y_b) / 2.0
        self.ry = (y_b - y_t) / 2.0
        self.rx = W * 0.40
        self.amp = 0.6 + 1.7 * min(1.0, W / 100.0)
        self.padl = None

        # --- name geometry
        inner = (self.rx - 2 * R - 1) * 2
        self.sx, self.gap = 1, 1
        for sx, gap in ((2, 2), (2, 1), (1, 1)):
            if 25 * sx + 4 * gap <= inner:
                self.sx, self.gap = sx, gap
                break
        self.name_w = 25 * self.sx + 4 * self.gap
        self.nx0 = int(self.cx - self.name_w / 2.0)
        self.ny0 = int(self.cy - 2)
        self.letters = []          # per letter: list of (x, y, colfrac)
        for li, gl in enumerate(GLYPHS):
            lx = self.nx0 + li * (5 * self.sx + self.gap)
            cells = []
            for r in range(5):
                for c in range(5):
                    if gl[r][c] != "X":
                        continue
                    for k in range(self.sx):
                        cc = c * self.sx + k
                        cells.append((lx + cc, self.ny0 + r, cc / float(5 * self.sx)))
            self.letters.append(cells)
        solid = set((x, y) for cells in self.letters for x, y, _ in cells)
        self.halo = []             # per letter: list of (x, y, level)
        for cells in self.letters:
            hs = {}
            for x, y, _ in cells:
                for dy in range(-2, 3):
                    for dx in range(-4, 5):
                        p = (x + dx, y + dy)
                        if p in solid:
                            continue
                        lv = 1 if (abs(dx) <= 2 and abs(dy) <= 1) else 2
                        if p not in hs or hs[p] > lv:
                            hs[p] = lv
            self.halo.append([(x, y, lv) for (x, y), lv in hs.items()])
        self.solid = solid

        # --- roses on a vine around the screen centre
        self.roses = []
        names = ["red", "white", "pink", "red", "white"]
        names_s = ["pink", "red", "white", "pink", "red", "pink"]

        def add(kind, side, alpha, rr, pal, ph):
            x = self.cx + side * self.rx * math.sin(alpha)
            y = self.cy + self.ry * math.cos(alpha)
            delay = VINE_START - 0.2 + VINE_TIME * alpha / math.pi
            self.roses.append(dict(kind=kind, side=side, alpha=alpha, bx=x, by=y, R=rr,
                                   pal=PAL[pal], delay=delay + (0.12 if side > 0 else 0.0),
                                   ph=ph + (0.0 if side <= 0 else 0.9), hx=x, hy=y, burst=False))

        for i, a in enumerate([0.25, 0.75, 1.25, 1.75, 2.25, 2.85]):
            for s in (-1, 1):
                add("small", s, a, R * 0.55, names_s[i], i * 1.3)
        for i, a in enumerate([0.5, 1.0, 1.5, 2.0, 2.5]):
            for s in (-1, 1):
                add("big", s, a, R, names[i], i * 1.9 + 0.4)
        add("top", 0, math.pi, R * 1.05, "white", 0.7)
        add("bottom", 0, 0.0, R * 1.3, "red", 2.2)
        self.roses[-1]["delay"] = 1.5

        # leaves along the vine
        self.leaves = []
        k = 0
        a = 0.2
        while a < math.pi - 0.15:
            for s in (-1, 1):
                self.leaves.append((a, s, 1 if k % 2 == 0 else -1))
            a += 0.34
            k += 1

        # background stars
        n = int(W * H / 42)
        self.stars = [(random.randrange(W), random.randrange(H), random.uniform(0, 6.3),
                       random.uniform(0.8, 2.4), random.choice("·.+✦*✧")) for _ in range(n)]

        self.reset()

    def reset(self):
        self.hearts, self.sparks, self.petals = [], [], []
        self.spawn_acc = 0.0
        self.last_t = 0.0
        for r in self.roses:
            r["burst"] = False
        self.petals = [dict(wait=random.uniform(3, 18), act=False) for _ in range(26)]

    # ------------------------------------------------------------ helpers --
    def sway(self, y, t, ph):
        h = clamp((self.y_b - y) / max(1.0, self.y_b - self.y_t), 0.0, 1.0)
        return self.amp * h * (math.sin(t * 1.1) + 0.35 * math.sin(t * 1.9 + ph))

    def spark(self, x, y, n=1, spread=1.0, up=0.0, col=None, ch=None):
        for _ in range(n):
            a = random.uniform(0, 6.283)
            sp = random.uniform(0.5, 4.0) * spread
            self.sparks.append(dict(x=x, y=y, vx=math.cos(a) * sp * 1.8, vy=math.sin(a) * sp * 0.8 - up,
                                    life=random.uniform(0.7, 1.7), max=1.7,
                                    ch=ch or random.choice(SPARK_CH),
                                    col=col or random.choice(SPARK_COLS)))
        if len(self.sparks) > 420:
            del self.sparks[:len(self.sparks) - 420]

    # --------------------------------------------------------------- parts --
    def draw_stars(self, t):
        cv = self.cv
        for x, y, ph, sp, c in self.stars:
            b = (math.sin(t * sp + ph) + 1) / 2
            if b > 0.55:
                i = int((b - 0.55) / 0.45 * 5.99)
                cv.put(x, y, c, (53, 96, 139, 182, 225, 231)[min(5, i)])

    def draw_stems(self, t):
        f = smooth((t - 0.3) / 1.5)
        if f <= 0:
            return
        cv, H = self.cv, self.H
        for off, ch_ in ((-3, "/"), (0, "|"), (3, "\\")):
            ch_ = ch_ if off == 0 else ("/" if off < 0 else "\\")
            pts = line(self.cx + off, H - 1, self.cx, self.y_b)
            n = max(1, int(len(pts) * f))
            for i, (x, y) in enumerate(pts[:n]):
                cv.putf(x, y, ch_ if off else "|", GREEN[i % 3])

    def draw_vine(self, t):
        g = math.pi * clamp((t - VINE_START) / VINE_TIME, 0.0, 1.0)
        if g <= 0:
            return
        cv = self.cv
        a = 0.0
        while a <= g:
            ca, sa = math.cos(a), math.sin(a)
            y = self.cy + self.ry * ca
            sw = self.sway(y, t, 0.0)
            dxs, dys = self.rx * ca, -self.ry * sa * 2.0
            if abs(dys) > 2.2 * abs(dxs):
                c = "|"
            elif abs(dxs) > 2.2 * abs(dys):
                c = "~"
            else:
                c = "/" if dxs * dys < 0 else "\\"
            col = GREEN[int(a * 30) % 4]
            for s in (-1, 1):
                cv.putf(self.cx + s * self.rx * sa + sw, y, c if s > 0 or c in "|~" else
                        ({"/": "\\", "\\": "/"}.get(c, c)), col)
            a += 0.018
        # leaves
        for a, s, side in self.leaves:
            if a > g - 0.05:
                continue
            k = smooth((g - a) / 0.5)
            y = self.cy + self.ry * math.cos(a)
            x = self.cx + s * self.rx * math.sin(a) + self.sway(y, t, 0.0)
            out = s * side
            x += out * 3.2 * k
            glyph = "~=>" if out > 0 else "<=~"
            for q, c in enumerate(glyph):
                cv.putf(x - 1 + q, y, c, GREEN[(q + 1) % 3 + 1], k)

    def draw_rose(self, r, t):
        if t < r["delay"]:
            return
        cv = self.cv
        e = smooth((t - r["delay"]) / BLOOM)
        fade = min(1.0, (t - r["delay"]) / 0.6)
        Re = max(1.2, r["R"] * (0.30 + 0.70 * e) * (1 + 0.025 * math.sin(t * 2.1 + r["ph"])))
        ry, rx = int(Re) + 1, int(Re * 2) + 2
        tight = 1.3 + 2.2 * e
        ripple = 0.10 * math.sin(t * 1.5 + r["ph"])
        pal = r["pal"]
        cx, cy = int(math.floor(r["hx"] + 0.5)), int(math.floor(r["hy"] + 0.5))
        put = cv.put
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                ex, ey, rr, a, lx = tab(dx, dy)
                d = rr / Re
                if d > 1.0:
                    continue
                sp = (d * tight - a * INV2PI + ripple) % 1.0
                v = 0.55 * (0.5 + 0.5 * lx / Re) + 0.25 * d + 0.25 * (1 - sp)
                idx = int(v * 5.2)
                idx = 0 if idx < 0 else 5 if idx > 5 else idx
                if d < 0.2:
                    c = "@"
                    idx = max(0, idx - 1)
                elif d > 0.9:
                    if abs(ey) > abs(ex) * 0.9:
                        c = "_" if ey > 0 else "-"
                    else:
                        c = "(" if ex < 0 else ")"
                    idx = min(5, idx + 1)
                elif sp < 0.16:
                    c = ("-" if ey < 0 else "~") if abs(ey) > abs(ex) else (")" if ex > 0 else "(")
                    idx = min(5, idx + 2)
                else:
                    c = "%" if d < 0.5 else "&" if d < 0.78 else "8"
                put(cx + dx, cy + dy, c, pal[idx], fade)
        if e < 0.85:                                   # green calyx on buds
            put(cx - 1, cy + ry, "\\", 34)
            put(cx, cy + ry, "V", 40)
            put(cx + 1, cy + ry, "/", 34)
        if e >= 1.0 and not r["burst"]:                # sparkle burst when open
            r["burst"] = True
            self.spark(r["hx"], r["hy"], 14, 1.6, 0.5)

    def draw_bow(self, t):
        if t < 2.2:
            return
        k = int((t - 2.2) / 0.12)
        by = self.H - 5
        bx = int(self.cx) - 6
        for j, row in enumerate(BOW):
            if j > k:
                break
            for q, c in enumerate(row):
                self.cv.put(bx + q, by + j, c, 196 if c == "♥" else BOW_COL[j])

    def draw_heart(self, x, y, s, t, hp, ph):
        cv = self.cv
        edge, body, core, halo = hp
        ix, iy = int(math.floor(x + 0.5)), int(math.floor(y + 0.5))
        if s < 1.25:
            cv.put(ix, iy, "♥", edge)
            if s > 0.7:
                cv.put(ix - 2, iy, "·", halo)
                cv.put(ix + 2, iy, "·", halo)
            return
        ry, rx = int(s * 1.5) + 2, int(s * 2.9) + 3
        put = cv.put
        inv = 1.0 / s
        for dy in range(-ry, ry + 1):
            Y = -dy * inv + 0.12
            Y2 = Y * Y
            Y3 = Y2 * Y
            for dx in range(-rx, rx + 1):
                X = dx * 0.5 * inv
                X2 = X * X
                f = (X2 + Y2 - 1) ** 3 - X2 * Y3
                if f <= 0:
                    Xi, Yi = X * 1.3, Y * 1.3
                    Xi2, Yi2 = Xi * Xi, Yi * Yi
                    fi = (Xi2 + Yi2 - 1) ** 3 - Xi2 * Yi * Yi2
                    if fi > 0:
                        put(ix + dx, iy + dy, "♥", edge)
                    elif X < -0.15 and Y > 0.35:
                        put(ix + dx, iy + dy, "♥", core)
                    else:
                        put(ix + dx, iy + dy, "♥", body)
                else:
                    Xo, Yo = X * 0.78, Y * 0.78
                    Xo2, Yo2 = Xo * Xo, Yo * Yo
                    if (Xo2 + Yo2 - 1) ** 3 - Xo2 * Yo * Yo2 <= 0 and (dx + dy + ix) % 2 == 0:
                        put(ix + dx, iy + dy, "·", halo)

    def spawn_heart(self, t):
        cands = [r for r in self.roses if r["kind"] == "small" and t - r["delay"] > 1.0]
        if not cands:
            return
        r = random.choice(cands)
        self.hearts.append(dict(
            x0=r["hx"] + (self.cx - r["hx"]) * 0.06 + random.uniform(-1.2, 1.2), y=r["hy"],
            vy=random.uniform(1.4, 3.2), wob=random.uniform(0.8, 2.6), f=random.uniform(0.7, 1.6),
            ph=random.uniform(0, 6.3), base=random.choice([1.0, 1.3, 1.6, 1.9, 2.4, 2.9, 3.4]) * (0.55 + 0.45 * min(1.4, self.R / 4.0)),
            age=0.0, life=random.uniform(9, 15), hp=random.choice(HEARTS), x=0.0))

    def draw_hearts(self, t, dt):
        # spawning
        if t >= T_HEARTS:
            rate = 6.0 if t < T_HEARTS + 2.5 else 1.5
            self.spawn_acc += rate * dt
            while self.spawn_acc >= 1.0:
                self.spawn_acc -= 1.0
                if len(self.hearts) < 30:
                    self.spawn_heart(t)
        for h in self.hearts[:]:
            h["age"] += dt
            h["y"] -= h["vy"] * dt
            h["x"] = h["x0"] + h["wob"] * math.sin(h["age"] * h["f"] + h["ph"])
            if h["age"] > h["life"] or h["y"] < -4:
                self.hearts.remove(h)
                continue
            grow = smooth(h["age"] / 1.3)
            shrink = smooth((h["life"] - h["age"]) / 1.2)
            beat = 1.0 + 0.22 * max(0.0, math.sin(t * 4.2 + h["ph"])) ** 2 + 0.06 * math.sin(t * 1.7 + h["ph"])
            s = h["base"] * min(grow, shrink) * beat
            if s < 0.25:
                continue
            self.draw_heart(h["x"], h["y"], s, t, h["hp"], h["ph"])
            if s > 1.3 and random.random() < 0.22:
                self.spark(h["x"] + random.uniform(-s, s) * 2, h["y"] + random.uniform(-s, s), 1, 0.5, -0.4)

    def draw_orbit(self, t):
        k = smooth((t - T_NAME - 1.0) / 2.0)
        if k <= 0:
            return
        n = 10
        rxo = self.name_w / 2.0 + 5
        ryo = clamp(self.ry - self.R * 0.9, 4.0, 8.5)
        for j in range(n):
            a = t * 0.45 + j * 6.283 / n
            x = self.cx + math.cos(a) * rxo
            y = self.cy + math.sin(a) * ryo
            beat = 1.0 + 0.3 * max(0.0, math.sin(t * 4.2 + j)) ** 2
            s = (1.15 if j % 2 else 1.7) * k * beat * (0.8 + 0.2 * min(1.4, self.R / 4))
            self.draw_heart(x, y, s, t, HEARTS[j % len(HEARTS)], j)

    def draw_petals(self, t, dt):
        cv = self.cv
        for p in self.petals:
            if not p["act"]:
                p["wait"] -= dt
                if p["wait"] > 0 or t < 3.0:
                    continue
                bl = [r for r in self.roses if t - r["delay"] > 1.5]
                if not bl:
                    p["wait"] = 0.5
                    continue
                r = random.choice(bl)
                p.update(act=True, x=r["hx"] + random.uniform(-r["R"], r["R"]) * 1.6, y=r["hy"],
                         bx=0.0, vy=random.uniform(1.6, 3.6), amp=random.uniform(1.2, 4.0),
                         f=random.uniform(0.6, 1.6), ph=random.uniform(0, 6.3),
                         drift=random.uniform(-0.8, 0.9), ch=random.choice(",\"~)(`'"),
                         col=random.choice(PETAL_COLS), age=0.0)
                p["bx"] = p["x"]
                continue
            p["age"] += dt
            p["y"] += p["vy"] * dt
            p["bx"] += p["drift"] * dt * 2
            x = p["bx"] + p["amp"] * math.sin(p["f"] * t + p["ph"])
            if p["y"] > self.H + 1:
                p.update(act=False, wait=random.uniform(0, 3))
                continue
            cv.putf(x, p["y"], p["ch"], p["col"], min(1.0, p["age"] * 2))

    def draw_sparks(self, dt):
        cv = self.cv
        for s in self.sparks[:]:
            s["life"] -= dt
            if s["life"] <= 0:
                self.sparks.remove(s)
                continue
            s["vy"] += 2.5 * dt
            s["x"] += s["vx"] * dt
            s["y"] += s["vy"] * dt
            s["vx"] *= 0.985
            tw = s["life"] < 0.5 and int(s["life"] * 24) % 2
            cv.putf(s["x"], s["y"], "·" if tw else s["ch"], s["col"], min(1.0, s["life"] / 0.9))

    def draw_name(self, t):
        cv = self.cv
        if t < T_NAME:
            return
        sx = self.sx
        pulse = 0.5 + 0.5 * math.sin(t * 2.0)
        ps = []
        for li, cells in enumerate(self.letters):
            ts = T_NAME + li * 0.55
            p = smooth((t - ts) / 0.9)
            ps.append(p)
            if p <= 0:
                continue
            if p > 0.45:                               # glow halo (soft ASCII aura)
                for x, y, lv in self.halo[li]:
                    w = math.sin(t * 2.2 - x * 0.15 + y * 0.6)
                    if lv == 1:
                        cv.put(x, y, "▒" if w > 0.1 else "░", 125 if pulse > 0.5 else 89, p)
                    elif w > 0.0:
                        cv.put(x, y, "░" if w > 0.5 else "·", 96 if pulse > 0.5 else 53, p)
            for x, y, fr in cells:                     # drop shadow
                if fr <= p and (x + 2, y + 1) not in self.solid:
                    cv.put(x + 2, y + 1, "▒", 90)
        for li, cells in enumerate(self.letters):
            p = ps[li]
            if p <= 0:
                continue
            edge_x = None
            for x, y, fr in cells:
                if fr > p:
                    continue
                if p < 1.0 and fr > p - 0.14:
                    col = 231
                else:
                    col = NAME_GRAD[int(x * 0.22 - t * 5 + y * 0.6) % len(NAME_GRAD)]
                cv.put(x, y, "█", col)
                if p < 1.0 and fr > p - 0.14:
                    edge_x = x
            if edge_x is not None and random.random() < 0.7:
                self.spark(edge_x, self.ny0 + random.randint(0, 4), 2, 0.7, 0.8)

    # --------------------------------------------------------------- frame --
    def frame(self, t):
        dt = clamp(t - self.last_t, 0.0, 0.1)
        self.last_t = t
        cv = self.cv
        cv.clear()
        d_in = max(0.0, 1.0 - t / 1.6)
        d_out = clamp((t - (T_LOOP - FADE_OUT)) / FADE_OUT, 0.0, 1.0)
        cv.diss = max(d_in, d_out)

        for r in self.roses:                          # swaying
            r["hx"] = r["bx"] + self.sway(r["by"], t, r["ph"])
            r["hy"] = r["by"] + 0.3 * math.sin(t * 1.6 + r["ph"])

        self.draw_stars(t)
        self.draw_stems(t)
        self.draw_vine(t)
        for kind in ("small", "big", "top", "bottom"):
            for r in self.roses:
                if r["kind"] == kind:
                    self.draw_rose(r, t)
        self.draw_bow(t)
        self.draw_hearts(t, dt)
        self.draw_orbit(t)
        self.draw_petals(t, dt)
        self.draw_name(t)
        self.draw_sparks(dt)
        return cv.rows()


# --------------------------------------------------------------------- main --
def main():
    if os.name == "nt":
        os.system("")                                  # enable ANSI on Windows
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    size = shutil.get_terminal_size((100, 40))
    if size.columns < 76 or size.lines < 28:
        print("Please enlarge your terminal to at least 76x28 (100x38 or more is best).")
        return
    out = sys.stdout
    out.write("\x1b[?1049h\x1b[?25l\x1b[48;5;16m\x1b[2J")
    world, cur = World(*size), size
    t0 = time.perf_counter()
    nxt, cycle = t0, 0
    try:
        while True:
            s = shutil.get_terminal_size((100, 40))
            if s != cur:
                cur = s
                if s.columns >= 76 and s.lines >= 28:
                    out.write("\x1b[48;5;16m\x1b[2J")
                    world = World(*s)
                    t0 = time.perf_counter()
                    cycle = 0
            el = time.perf_counter() - t0
            if el >= T_LOOP:                           # seamless restart
                t0 += T_LOOP
                el -= T_LOOP
                world.reset()
            rows = world.frame(el)
            padl = " " * ((cur.columns - world.W) // 2)
            padt = (cur.lines - 1 - world.H) // 2
            out.write("\x1b[H" + "\n" * max(0, padt) + "\n".join(padl + r for r in rows))
            out.flush()
            nxt += 1.0 / FPS
            d = nxt - time.perf_counter()
            if d > 0:
                time.sleep(d)
            else:
                nxt = time.perf_counter()
    except KeyboardInterrupt:
        pass
    finally:
        out.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        out.flush()


if __name__ == "__main__":
    main()
