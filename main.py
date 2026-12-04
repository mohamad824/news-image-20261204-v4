#!/usr/bin/env python3
"""DAYLIGHT DATA WALL — make.fun news-image-20261204 v4.
Stdlib-only renderer: own PNG codec, 3D primitives, glyph-atlas text.
"""
import binascii
import json
import math
import os
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
W = H = 1024

# ---------- palette ----------
GROUND = (244, 248, 251)
WHITE = (255, 255, 255)
BORDER = (201, 216, 228)
INK = (18, 33, 46)
MUTED = (74, 96, 118)
BLUE = (14, 127, 214)
DBLUE = (10, 84, 150)
CYAN = (18, 181, 201)
AMBER = (245, 158, 11)
ORANGE = (240, 100, 35)
RED = (224, 52, 43)
GREEN = (29, 158, 108)
PURPLE = (124, 58, 237)
PALE_BLUE = (232, 242, 250)
PALE_CYAN = (230, 247, 249)
PALE_AMBER = (253, 243, 224)
PALE_GREEN = (230, 244, 236)
PALE_RED = (253, 236, 234)
PALE_GRAY = (238, 243, 247)
OCEAN = (234, 244, 251)


def shade(c, f):
    return tuple(max(0, min(255, int(round(v * f)))) for v in c)


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


# ---------- PNG reader (grayscale atlases) ----------
def read_png_gray(path):
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = b""
    w = h = None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h = struct.unpack(">II", chunk[:8])
        elif typ == b"IDAT":
            idat += chunk
        pos += 12 + ln
    raw = zlib.decompress(idat)
    out = bytearray(w * h)
    stride = w
    prev = bytearray(stride)
    p = 0
    for yy in range(h):
        f = raw[p]; p += 1
        row = bytearray(raw[p:p + stride]); p += stride
        if f == 1:
            for i in range(1, stride):
                row[i] = (row[i] + row[i - 1]) & 255
        elif f == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                a = row[i - 1] if i else 0
                row[i] = (row[i] + ((a + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = row[i - 1] if i else 0
                b = prev[i]
                c = prev[i - 1] if i else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 255
        out[yy * stride:(yy + 1) * stride] = row
        prev = row
    return w, h, bytes(out)


# ---------- PNG writer ----------
def write_png(path, buf, w, h):
    rows = []
    prev = bytes(w * 3)
    table = bytes(min(v, 256 - v) for v in range(256))
    for yy in range(h):
        row = bytes(buf[yy * w * 3:(yy + 1) * w * 3])

        def score(bts):
            return sum(bts.translate(table))
        sub = bytearray(len(row))
        for i in range(len(row)):
            a = row[i - 3] if i >= 3 else 0
            sub[i] = (row[i] - a) & 255
        up = bytearray(len(row))
        for i in range(len(row)):
            up[i] = (row[i] - prev[i]) & 255
        cands = [(score(row), 0, row), (score(sub), 1, bytes(sub)), (score(up), 2, bytes(up))]
        cands.sort(key=lambda t: t[0])
        rows.append(bytes([cands[0][1]]) + cands[0][2])
        prev = row
    comp = zlib.compress(b"".join(rows), 9)

    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        c += struct.pack(">I", binascii.crc32(typ + data) & 0xFFFFFFFF)
        return c

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    Path(path).write_bytes(png)
    return len(png)


# ---------- framebuffer ----------
class FB:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def blend(self, x, y, c, a=255):
        if 0 <= x < W and 0 <= y < H and a > 0:
            i = (y * W + x) * 3
            if a >= 255:
                self.buf[i] = c[0]; self.buf[i + 1] = c[1]; self.buf[i + 2] = c[2]
            else:
                ia = 255 - a
                self.buf[i] = (c[0] * a + self.buf[i] * ia) // 255
                self.buf[i + 1] = (c[1] * a + self.buf[i + 1] * ia) // 255
                self.buf[i + 2] = (c[2] * a + self.buf[i + 2] * ia) // 255

    def fill_rect(self, x, y, w, h, c, a=255):
        x = int(round(x)); y = int(round(y)); w = int(round(w)); h = int(round(h))
        x0 = max(0, x); y0 = max(0, y); x1 = min(W, x + w); y1 = min(H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        if a >= 255:
            row = bytes(c) * (x1 - x0)
            for yy in range(y0, y1):
                i = (yy * W + x0) * 3
                self.buf[i:i + len(row)] = row
        else:
            for yy in range(y0, y1):
                for xx in range(x0, x1):
                    self.blend(xx, yy, c, a)

    def rect_border(self, x, y, w, h, c, t=1):
        self.fill_rect(x, y, w, t, c)
        self.fill_rect(x, y + h - t, w, t, c)
        self.fill_rect(x, y, t, h, c)
        self.fill_rect(x + w - t, y, t, h, c)

    def polygon(self, pts, c, a=255):
        pts = [(float(px), float(py)) for px, py in pts]
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys)))); y1 = min(H - 1, int(math.ceil(max(ys))))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            yc = yy + 0.5
            nodes = []
            for i in range(n):
                x1, y1p = pts[i]; x2, y2p = pts[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    nodes.append(x1 + (yc - y1p) * (x2 - x1) / (y2p - y1p))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                xa = int(round(nodes[k])); xb = int(round(nodes[k + 1]))
                if xb > xa:
                    self.fill_rect(xa, yy, xb - xa, 1, c, a)

    def circle(self, cx, cy, r, c, a=255):
        cx = float(cx); cy = float(cy); r = float(r)
        y0 = max(0, int(cy - r)); y1 = min(H - 1, int(cy + r) + 1)
        for yy in range(y0, y1 + 1):
            dy = yy + 0.5 - cy
            if abs(dy) > r:
                continue
            dx = math.sqrt(r * r - dy * dy)
            xa = int(round(cx - dx)); xb = int(round(cx + dx))
            self.fill_rect(xa, yy, max(1, xb - xa), 1, c, a)

    def ellipse(self, cx, cy, rx, ry, c, a=255):
        cx = float(cx); cy = float(cy)
        y0 = max(0, int(cy - ry)); y1 = min(H - 1, int(cy + ry) + 1)
        for yy in range(y0, y1 + 1):
            dy = (yy + 0.5 - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            xa = int(round(cx - dx)); xb = int(round(cx + dx))
            self.fill_rect(xa, yy, max(1, xb - xa), 1, c, a)

    def line(self, x1, y1, x2, y2, c, width=1, a=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist * 1.5))
        r = max(0.5, width / 2.0)
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, c, a)

    def dashed_line(self, x1, y1, x2, y2, c, width=1, dash=5, gap=4):
        dist = math.hypot(x2 - x1, y2 - y1)
        if dist == 0:
            return
        ux = (x2 - x1) / dist; uy = (y2 - y1) / dist
        d = 0.0
        while d < dist:
            e = min(dist, d + dash)
            self.line(x1 + ux * d, y1 + uy * d, x1 + ux * e, y1 + uy * e, c, width)
            d += dash + gap

    def panel(self, x, y, w, h, fill=WHITE, border=BORDER, shadow=True):
        if shadow:
            self.fill_rect(x + 3, y + 4, w, h, INK, 30)
            self.fill_rect(x + 1, y + 2, w, h, INK, 16)
        self.fill_rect(x, y, w, h, fill)
        self.rect_border(x, y, w, h, border)

    def prism(self, x, y, w, h, depth, c):
        dx = depth * 0.55; dy = depth * 0.42
        self.polygon([(x, y), (x + dx, y - dy), (x + w + dx, y - dy), (x + w, y)], shade(c, 1.28))
        self.polygon([(x + w, y), (x + w + dx, y - dy), (x + w + dx, y + h - dy), (x + w, y + h)], shade(c, 0.68))
        self.fill_rect(x, y, w, h, c)

    def bar3d(self, x, base, w, h, c, depth=7):
        self.prism(x, base - h, w, h, depth, c)

    def cylinder(self, x, y, w, h, c):
        self.fill_rect(x, y + 3, w, h - 3, c)
        self.ellipse(x + w / 2, y + h - 2, w / 2, 3, shade(c, 0.8))
        self.ellipse(x + w / 2, y + 3, w / 2, 3, shade(c, 1.25))

    def burst(self, cx, cy, r, c, spikes=10):
        pts = []
        for i in range(spikes * 2):
            ang = math.pi * i / spikes
            rr = r if i % 2 == 0 else r * 0.45
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        self.polygon(pts, c)


fb = FB()


# ---------- fonts ----------
class Font:
    def __init__(self, key):
        self.key = key
        meta = json.loads((ASSETS / f"{key}.json").read_text(encoding="utf-8"))
        self.size = meta["size"]; self.ascent = meta["ascent"]
        self.glyphs = meta["glyphs"]
        self.aw, self.ah, self.alpha = read_png_gray(ASSETS / f"{key}.png")
        self.cache = {}

    def glyph(self, ch):
        return self.glyphs.get(ch) or self.glyphs.get("?")

    def width(self, s, xs=1.0):
        return sum(self.glyph(ch)["adv"] for ch in s) * xs

    def scaled(self, ch, xs):
        key = (ch, round(xs, 3))
        if key in self.cache:
            return self.cache[key]
        g = self.glyph(ch)
        gw, gh = g["w"], g["h"]
        if gw == 0 or gh == 0:
            res = (0, gh, b"")
            self.cache[key] = res
            return res
        dw = max(1, int(round(gw * xs)))
        out = bytearray(dw * gh)
        for yy in range(gh):
            src_row = (g["y"] + yy) * self.aw + g["x"]
            for dx in range(dw):
                lo = dx / xs; hi = (dx + 1) / xs
                total = 0.0; wsum = 0.0
                sx = int(math.floor(lo))
                while sx < hi and sx < gw:
                    wgt = min(hi, sx + 1) - max(lo, sx)
                    if wgt > 0:
                        total += self.alpha[src_row + sx] * wgt
                        wsum += wgt
                    sx += 1
                out[yy * dw + dx] = int(round(total / wsum)) if wsum else 0
        res = (dw, gh, bytes(out))
        self.cache[key] = res
        return res

    def draw(self, x, y, s, c, xs=1.0, align="left"):
        if align == "center":
            x -= self.width(s, xs) / 2
        elif align == "right":
            x -= self.width(s, xs)
        cx = float(x)
        for ch in s:
            g = self.glyph(ch)
            dw, gh, pix = self.scaled(ch, xs)
            if dw and gh:
                gx = int(round(cx + g["x0"] * xs))
                gy = int(round(y + g["y0"]))
                for yy in range(gh):
                    base = yy * dw
                    for xx in range(dw):
                        a = pix[base + xx]
                        if a:
                            fb.blend(gx + xx, gy + yy, c, a)
            cx += g["adv"] * xs
        return cx

    def wrap(self, s, maxw, xs=1.0):
        words = s.split()
        lines = []
        cur = ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if self.width(trial, xs) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        return lines

    def draw_wrapped(self, x, y, s, c, maxw, lh, xs=1.0, max_lines=None):
        lines = self.wrap(s, maxw, xs)
        if max_lines:
            lines = lines[:max_lines]
        for i, ln in enumerate(lines):
            self.draw(x, y + i * lh, ln, c, xs)
        return y + len(lines) * lh, len(lines)

    def fit_xs(self, s, maxw, base_xs=1.0, min_xs=0.62):
        xs = base_xs
        while xs > min_xs and self.width(s, xs) > maxw:
            xs -= 0.02
        return xs

    def draw_fit(self, x, y, s, c, maxw, base_xs=1.0, align="left", min_xs=0.62):
        xs = self.fit_xs(s, maxw, base_xs, min_xs)
        return self.draw(x, y, s, c, xs, align)


FONTS = {}


def F(key):
    if key not in FONTS:
        FONTS[key] = Font(key)
    return FONTS[key]


def chip(x, y, text, bg, fg, font="b10", pad=5, h=15, xs=0.9):
    f = F(font)
    w = f.width(text, xs) + pad * 2
    fb.fill_rect(x, y, w, h, bg)
    f.draw(x + w / 2, y + (h - f.size) / 2 + 1, text, fg, xs, "center")
    return w


def chip_right(xr, y, text, bg, fg, font="b10", pad=5, h=15, xs=0.9):
    f = F(font)
    w = f.width(text, xs) + pad * 2
    chip(xr - w, y, text, bg, fg, font, pad, h, xs)
    return w


# ---------- lead art ----------
def art_lead1(x, y, w, h):
    fb.fill_rect(x, y, w, h, PALE_CYAN)
    fb.rect_border(x, y, w, h, BORDER)
    for gx in range(int(x) + 18, int(x + w) - 6, 26):
        fb.line(gx, y + 4, gx, y + h - 4, (205, 230, 240), 1)
    base = y + h - 20
    fb.line(x + 10, base, x + w - 8, base, INK, 2)
    scale = (h - 38) / 165.0
    groups = [
        ("EXP", "+90K", 90, CYAN, False),
        ("ACT", "−6K", -6, RED, True),
        ("SEP", "+3K", 3, AMBER, False),
        ("OCT", "+144K", 144, GREEN, False),
    ]
    gw = (w - 30) / 4
    for i, (lab, val, v, c, below) in enumerate(groups):
        bx = x + 16 + i * gw
        bw = 30
        if below:
            fb.prism(bx, base + 1, bw, 6, 6, c)
            F("b11").draw(bx + bw + 4, base + 1, val, RED, 0.85)
        else:
            hh = max(3, v * scale)
            if lab == "SEP":
                ghost = 60 * scale
                fb.rect_border(bx, base - ghost, bw, ghost, AMBER, 1)
                fb.dashed_line(bx, base - ghost, bx + bw, base - ghost, ORANGE, 1)
                fb.bar3d(bx, base, bw, hh, c, 7)
                F("b11").draw(bx + bw / 2, base - ghost - 14, val, shade(ORANGE, 0.85), 0.85, "center")
            elif lab == "OCT":
                fb.bar3d(bx, base, bw, hh, c, 7)
                F("b11").draw(bx + bw / 2, base - hh + 3, val, WHITE, 0.85, "center")
            else:
                fb.bar3d(bx, base, bw, hh, c, 7)
                F("b11").draw(bx + bw / 2, base - hh - 14, val, shade(c, 0.8), 0.85, "center")
        F("b10").draw(bx + bw / 2, y + h - 12, lab, MUTED, 0.9, "center")
    chip(x + 54, y + 4, "REVISED −78K", RED, WHITE, "b10", 5, 14)


def art_lead2(x, y, w, h):
    fb.fill_rect(x, y, w, h, PALE_BLUE)
    fb.rect_border(x, y, w, h, BORDER)
    F("r9").draw(x + 6, y + 3, "INDEXED 100 = OPEN", MUTED, 0.9)
    ribbons = [
        (BLUE, y + 13, y + h - 36),
        (ORANGE, y + 20, y + h - 26),
        (RED, y + 16, y + h - 16),
    ]
    x1 = x + 10; x2 = x + w - 118
    for c, y1, y2 in ribbons:
        midx = (x1 + x2) / 2; midy = (y1 + y2) / 2 - 4
        pts = [(x1, y1), (midx, midy), (x2, y2), (x2, y2 + 9), (midx, midy + 9), (x1, y1 + 9)]
        fb.polygon(pts, c)
        fb.line(x1, y1, midx, midy, shade(c, 1.3), 2)
        fb.line(midx, midy, x2, y2, shade(c, 1.3), 2)
        fb.circle(x1, y1 + 4, 3, shade(c, 0.75))
    fb.line(x2 + 2, y + h - 16, x2 + 14, y + h - 6, RED, 3)
    fb.polygon([(x2 + 14, y + h - 4), (x2 + 6, y + h - 8), (x2 + 15, y + h - 12)], RED)
    lx = x + w - 108
    labels = [("NASDAQ −2.37%", BLUE), ("NVDA −7.81%", RED), ("BTC $48,069", ORANGE), ("NVDA $138.81", INK)]
    for i, (t, c) in enumerate(labels):
        fb.fill_rect(lx, y + 9 + i * 12 + 3, 7, 7, c)
        F("b11").draw_fit(lx + 11, y + 8 + i * 12, t, c, 96, 0.88)


def art_lead3(x, y, w, h):
    fb.fill_rect(x, y, w, h, PALE_GREEN)
    fb.rect_border(x, y, w, h, BORDER)
    isl = [(0, 20), (14, 11), (34, 14), (52, 7), (72, 12), (90, 9), (104, 15), (118, 11),
           (127, 19), (112, 27), (88, 32), (56, 34), (24, 32), (6, 27)]
    ix = x + 8; iy = y + 13
    fb.polygon([(ix + px + 5, iy + py + 6) for px, py in isl], shade(GREEN, 0.55))
    fb.polygon([(ix + px, iy + py) for px, py in isl], (74, 190, 120))
    fb.line(ix + 16, iy + 20, ix + 54, iy + 15, shade(GREEN, 0.7), 2)
    fb.line(ix + 54, iy + 15, ix + 92, iy + 21, shade(GREEN, 0.7), 2)
    fb.circle(ix + 8, iy + 30, 2.5, shade(GREEN, 0.8))
    fb.circle(ix + 122, iy + 26, 2.5, shade(GREEN, 0.8))
    wx, wy = ix + 64, iy + 18
    fb.line(wx, wy, wx, wy - 11, RED, 2)
    fb.circle(wx, wy - 13, 5, RED)
    fb.circle(wx, wy - 13, 2, WHITE)
    F("b9").draw(wx + 8, wy - 17, "WAMENA", RED, 0.9)
    F("r9").draw(x + 6, y + 3, "POLICE FIGURES", MUTED, 0.9)
    base = y + h - 14
    bars = [("62", "DEAD", RED, 17), ("69", "HURT", AMBER, 19), ("11,111", "OUT", CYAN, 28)]
    bx = x + w - 118
    for i, (v, lab, c, hh) in enumerate(bars):
        xx = bx + i * 38
        fb.bar3d(xx, base, 24, hh, c, 6)
        F("b11").draw(xx + 12, base - hh - 15, v, shade(c, 0.8), 0.85, "center")
        F("b9").draw(xx + 12, base + 2, lab, MUTED, 0.9, "center")


# ---------- grid mini scenes ----------
def scene_bg(x, y, w, h, tint):
    fb.fill_rect(x, y, w, h, tint)
    fb.rect_border(x, y, w, h, BORDER)


def scene_g1(x, y, w, h):
    scene_bg(x, y, w, h, PALE_BLUE)
    base = y + h - 4
    fb.prism(x + 14, base - 20, 30, 20, 6, (120, 145, 165))
    fb.prism(x + 58, base - 30, 38, 30, 7, (90, 120, 150))
    fb.prism(x + 108, base - 16, 28, 16, 5, (140, 165, 185))
    for bx, by in [(66, base - 24), (78, base - 18), (66, base - 12)]:
        fb.fill_rect(x + bx, by, 6, 5, (255, 220, 130))
    fb.burst(x + 82, base - 32, 13, ORANGE, 9)
    fb.burst(x + 82, base - 32, 7, (255, 210, 80), 8)
    # missile diagonal
    mx, my = x + 118, y + 8
    fb.line(mx, my, mx + 34, my + 14, WHITE, 7)
    fb.line(mx, my, mx + 34, my + 14, INK, 1)
    fb.polygon([(mx + 34, my + 10), (mx + 44, my + 17), (mx + 33, my + 19)], RED)
    fb.burst(mx - 4, my - 2, 8, ORANGE, 8)
    fb.circle(x + 96, y + 10, 6, (180, 190, 200), 150)
    fb.circle(x + 104, y + 7, 5, (180, 190, 200), 120)


def scene_g2(x, y, w, h):
    scene_bg(x, y, w, h, PALE_AMBER)
    base = y + h - 4
    fb.prism(x + 18, base - 20, 78, 20, 7, (130, 140, 150))
    fb.prism(x + 30, base - 34, 12, 16, 4, (100, 110, 120))
    fb.prism(x + 62, base - 30, 10, 12, 4, (100, 110, 120))
    fb.polygon([(x + 18, base - 20), (x + 42, base - 28), (x + 66, base - 20)], shade((130, 140, 150), 0.8))
    fb.burst(x + 104, base - 28, 16, RED, 10)
    fb.burst(x + 104, base - 28, 9, ORANGE, 9)
    fb.burst(x + 104, base - 28, 5, (255, 220, 100), 8)
    for ang in (-0.8, -0.3, 0.2, 0.7):
        fb.line(x + 104, base - 28, x + 104 + 22 * math.cos(ang), base - 28 + 14 * math.sin(ang), ORANGE, 2)
    fb.circle(x + 36, y + 7, 6, (170, 175, 180), 160)
    fb.circle(x + 45, y + 4, 5, (170, 175, 180), 120)


def scene_g3(x, y, w, h):
    scene_bg(x, y, w, h, PALE_CYAN)
    wy = y + h - 16
    fb.fill_rect(x + 2, wy, w - 4, 14, (150, 215, 235))
    fb.line(x + 2, wy, x + w - 2, wy, CYAN, 2)
    fb.polygon([(x + 16, wy - 8), (x + 128, wy - 8), (x + 118, wy + 2), (x + 28, wy + 2)], (30, 50, 70))
    fb.prism(x + 24, wy - 18, 22, 10, 4, RED)
    fb.prism(x + 50, wy - 18, 22, 10, 4, BLUE)
    fb.prism(x + 76, wy - 18, 22, 10, 4, GREEN)
    fb.prism(x + 104, wy - 24, 16, 16, 4, WHITE)
    fb.fill_rect(x + 108, wy - 21, 8, 4, CYAN)
    for mx in (44, 84, 122):
        my = wy + 8
        fb.circle(x + mx, my, 5, INK)
        for k in range(6):
            ang = math.pi * k / 3
            fb.line(x + mx, my, x + mx + 8 * math.cos(ang), my + 5 * math.sin(ang), INK, 2)


def scene_g4(x, y, w, h):
    scene_bg(x, y, w, h, PALE_GRAY)
    base = y + h - 6
    fb.line(x + 4, base + 2, x + w - 4, base + 2, MUTED, 2)
    fb.prism(x + 14, base - 24, 62, 18, 6, (150, 160, 170))
    fb.prism(x + 80, base - 20, 26, 14, 5, BLUE)
    fb.polygon([(x + 106, base - 20), (x + 116, base - 12), (x + 106, base - 6)], BLUE)
    fb.fill_rect(x + 84, base - 17, 12, 7, (190, 230, 250))
    fb.circle(x + 30, base - 3, 7, INK); fb.circle(x + 30, base - 3, 3, WHITE)
    fb.circle(x + 62, base - 3, 7, INK); fb.circle(x + 62, base - 3, 3, WHITE)
    fb.circle(x + 96, base - 3, 7, INK); fb.circle(x + 96, base - 3, 3, WHITE)
    fb.cylinder(x + 126, base - 24, 16, 22, ORANGE)
    fb.cylinder(x + 146, base - 24, 16, 22, RED)
    fb.line(x + 126, base - 16, x + 142, base - 16, WHITE, 2)
    fb.line(x + 146, base - 16, x + 162, base - 16, WHITE, 2)


def scene_g5(x, y, w, h):
    scene_bg(x, y, w, h, PALE_BLUE)
    cx, cy = x + w / 2, y + 18
    for dx, dy in [(-38, -8), (38, -8), (-38, 10), (38, 10)]:
        fb.line(cx, cy, cx + dx, cy + dy, INK, 3)
        fb.ellipse(cx + dx, cy + dy, 15, 4, (120, 140, 160))
        fb.ellipse(cx + dx, cy + dy, 15, 4, (120, 140, 160))
        fb.circle(cx + dx, cy + dy, 3, INK)
    fb.ellipse(cx, cy, 16, 8, (40, 60, 80))
    fb.circle(cx, cy + 9, 4, RED)
    fb.circle(cx, cy + 9, 2, WHITE)
    fb.dashed_line(cx, cy + 14, cx, y + h - 6, RED, 2)
    fb.ellipse(cx, y + h - 6, 14, 3, RED, 90)


def scene_g6(x, y, w, h):
    scene_bg(x, y, w, h, PALE_AMBER)
    ox, oy = x + 22, y + h - 22
    dxv, dyv = 17, 7
    for r in range(3):
        for c in range(5):
            px = ox + c * dxv + r * 8
            py = oy - r * dyv
            col = WHITE if (r + c) % 2 == 0 else (70, 95, 125)
            fb.polygon([(px, py), (px + dxv, py - 4), (px + dxv + 8, py - 11), (px + 8, py - 7)], col)
    # king (white, left)
    kx, ky = x + 52, y + h - 10
    fb.fill_rect(kx - 8, ky - 4, 16, 4, WHITE); fb.rect_border(kx - 8, ky - 4, 16, 4, INK, 2)
    fb.polygon([(kx - 6, ky - 4), (kx + 6, ky - 4), (kx + 4, ky - 16), (kx - 4, ky - 16)], WHITE)
    fb.line(kx - 6, ky - 4, kx - 4, ky - 16, INK, 2); fb.line(kx + 6, ky - 4, kx + 4, ky - 16, INK, 2)
    fb.line(kx - 4, ky - 16, kx + 4, ky - 16, INK, 2)
    for px in (-5, 0, 5):
        fb.polygon([(kx + px - 2, ky - 16), (kx + px + 2, ky - 16), (kx + px, ky - 21)], WHITE)
        fb.line(kx + px - 2, ky - 16, kx + px, ky - 21, INK, 1)
        fb.line(kx + px + 2, ky - 16, kx + px, ky - 21, INK, 1)
    fb.line(kx, ky - 26, kx, ky - 20, INK, 2); fb.line(kx - 3, ky - 23, kx + 3, ky - 23, INK, 2)
    # knight (dark, right)
    nx, ny = x + 112, y + h - 10
    fb.fill_rect(nx - 9, ny - 4, 18, 4, INK)
    fb.polygon([(nx - 7, ny - 4), (nx + 7, ny - 4), (nx + 3, ny - 14), (nx + 9, ny - 20),
                (nx + 2, ny - 25), (nx - 5, ny - 23), (nx - 3, ny - 16), (nx - 8, ny - 10)], INK)
    fb.circle(nx + 1, ny - 20, 1.6, WHITE)
    fb.polygon([(nx - 4, ny - 23), (nx - 1, ny - 27), (nx + 1, ny - 23)], INK)


def scene_g7(x, y, w, h):
    scene_bg(x, y, w, h, PALE_AMBER)
    cx, cy = x + w / 2, y + h - 8
    fb.ellipse(cx - 6, cy, 26, 6, (120, 75, 35))
    fb.ellipse(cx - 6, cy - 3, 20, 5, (160, 105, 50))
    fb.line(cx - 4, cy - 6, cx + 44, cy - 30, (120, 75, 35), 6)
    # gavel head as rotated prism (parallelogram)
    hx, hy = cx - 22, cy - 22
    fb.polygon([(hx, hy), (hx + 34, hy - 12), (hx + 40, hy - 2), (hx + 6, hy + 10)], (140, 90, 40))
    fb.polygon([(hx, hy), (hx + 34, hy - 12), (hx + 37, hy - 7), (hx + 3, hy + 5)], (185, 130, 65))
    fb.line(hx + 8, hy - 2, hx + 14, hy + 8, (90, 55, 25), 3)
    fb.line(hx + 26, hy - 9, hx + 32, hy + 1, (90, 55, 25), 3)
    fb.burst(cx - 8, cy - 10, 8, AMBER, 8)


def scene_g8(x, y, w, h):
    scene_bg(x, y, w, h, PALE_CYAN)
    cx, cy = x + w / 2, y + h / 2
    for i in range(5):
        off = -18 + i * 9
        fb.line(cx + off, cy - 14, cx + off, cy - 21, (200, 160, 40), 3)
        fb.line(cx + off, cy + 14, cx + off, cy + 21, (200, 160, 40), 3)
        fb.line(cx - 26, cy + off * 0.6, cx - 33, cy + off * 0.6, (200, 160, 40), 3)
        fb.line(cx + 26, cy + off * 0.6, cx + 33, cy + off * 0.6, (200, 160, 40), 3)
    fb.prism(cx - 26, cy - 14, 52, 28, 6, (25, 60, 100))
    fb.rect_border(cx - 16, cy - 8, 32, 16, CYAN, 2)
    F("b11").draw(cx, cy - 7, "TSMC", WHITE, 0.9, "center")


def scene_g9(x, y, w, h):
    scene_bg(x, y, w, h, PALE_GREEN)
    base = y + h - 8
    fb.line(x + 6, base + 3, x + w - 6, base + 3, INK, 2)
    for tx in range(int(x) + 10, int(x + w) - 8, 14):
        fb.line(tx, base + 1, tx + 6, base + 5, MUTED, 2)
    fb.prism(x + 18, base - 24, 92, 18, 6, (55, 95, 75))
    fb.prism(x + 88, base - 34, 24, 12, 5, (40, 75, 60))
    fb.fill_rect(x + 94, base - 31, 12, 7, (190, 230, 250))
    fb.prism(x + 28, base - 32, 10, 9, 4, (70, 80, 85))
    fb.polygon([(x + 18, base - 6), (x + 8, base - 1), (x + 18, base - 1)], RED)
    for wx in (34, 62, 96):
        fb.circle(x + wx, base - 3, 7, INK); fb.circle(x + wx, base - 3, 3, (200, 210, 220))
    fb.fill_rect(x + 24, base - 20, 56, 4, (255, 220, 130))
    fb.circle(x + 34, y + 7, 5, (180, 190, 195), 150)
    fb.circle(x + 42, y + 4, 4, (180, 190, 195), 110)


def scene_g10(x, y, w, h):
    scene_bg(x, y, w, h, PALE_BLUE)
    cx, cy = x + 52, y + 14
    for dx, dy, r in [(-22, 3, 11), (-6, -3, 14), (12, -2, 12), (24, 4, 9)]:
        fb.circle(cx + dx, cy + dy, r, (120, 145, 170))
    fb.fill_rect(cx - 28, cy, 62, 8, (120, 145, 170))
    for i in range(6):
        rx = cx - 24 + i * 10
        fb.line(rx, cy + 10, rx - 5, cy + 24, BLUE, 2)
    gx, gy = x + w - 52, y + 6
    fb.fill_rect(gx, gy, 20, h - 12, WHITE)
    fb.rect_border(gx, gy, 20, h - 12, BLUE, 2)
    fb.fill_rect(gx + 2, gy + 10, 16, h - 24, CYAN)
    for i in range(4):
        fb.line(gx + 14, gy + 5 + i * 8, gx + 20, gy + 5 + i * 8, INK, 1)
    F("b11").draw(gx - 6, gy + 8, "10.37", DBLUE, 0.85, "right")
    F("b9").draw(gx - 6, gy + 20, "INCHES", MUTED, 0.85, "right")


GRID_SCENES = [scene_g1, scene_g2, scene_g3, scene_g4, scene_g5,
               scene_g6, scene_g7, scene_g8, scene_g9, scene_g10]


# ---------- world map ----------
CONTINENTS = [
    [(-168, 66), (-140, 70), (-125, 72), (-110, 68), (-95, 70), (-85, 66), (-80, 73), (-75, 72),
     (-65, 60), (-55, 52), (-60, 46), (-70, 42), (-74, 39), (-76, 35), (-80, 32), (-81, 26),
     (-84, 30), (-89, 30), (-94, 29), (-97, 26), (-97, 22), (-94, 18), (-90, 21), (-87, 21),
     (-86, 16), (-83, 9), (-79, 9), (-83, 15), (-87, 13), (-92, 15), (-97, 16), (-105, 20),
     (-110, 24), (-114, 29), (-117, 33), (-122, 37), (-124, 46), (-130, 54), (-145, 60), (-160, 58)],
    [(-45, 60), (-30, 68), (-22, 70), (-20, 76), (-30, 82), (-45, 80), (-55, 76), (-53, 66)],
    [(-79, 9), (-75, 11), (-68, 11), (-60, 8), (-52, 5), (-50, 0), (-44, -3), (-35, -8), (-39, -13),
     (-40, -21), (-48, -26), (-52, -33), (-58, -39), (-62, -41), (-65, -45), (-67, -50), (-68, -55),
     (-71, -54), (-73, -46), (-73, -37), (-70, -30), (-70, -20), (-75, -15), (-79, -8), (-81, -4),
     (-80, 1), (-77, 4)],
    [(-17, 15), (-10, 31), (-5, 35), (3, 37), (10, 37), (11, 34), (20, 32), (30, 31), (33, 27),
     (35, 24), (38, 20), (40, 15), (43, 12), (48, 11), (51, 12), (48, 5), (41, -2), (40, -8),
     (36, -18), (33, -26), (28, -33), (20, -35), (17, -32), (14, -22), (13, -12), (9, -1), (9, 4),
     (-8, 5), (-13, 8)],
    [(-9, 37), (-9, 43), (-2, 44), (-5, 48), (0, 50), (3, 53), (7, 54), (8, 57), (12, 56),
     (18, 56), (21, 59), (24, 59), (28, 60), (30, 62), (28, 66), (32, 70), (45, 68), (60, 69),
     (75, 72), (90, 75), (105, 77), (120, 73), (135, 72), (150, 70), (160, 69), (170, 66),
     (178, 65), (170, 60), (162, 60), (158, 52), (156, 50), (142, 50), (140, 40), (138, 35),
     (129, 33), (122, 31), (120, 25), (110, 20), (108, 15), (105, 9), (103, 5), (100, 7),
     (98, 10), (94, 17), (92, 21), (89, 22), (86, 20), (80, 15), (77, 8), (72, 20), (66, 25),
     (61, 25), (57, 27), (52, 26), (50, 24), (55, 24), (59, 22), (55, 17), (48, 14), (43, 12),
     (39, 20), (35, 28), (34, 31), (36, 36), (30, 36), (27, 37), (23, 37), (19, 40), (16, 38),
     (12, 44), (7, 44), (3, 43), (0, 38), (-2, 37)],
    [(95, 5), (100, 0), (104, -3), (106, -6), (102, -4), (97, 2)],
    [(109, 1), (113, 4), (117, 6), (119, 1), (117, -3), (110, -3)],
    [(131, -1), (136, -2), (141, -3), (146, -6), (150, -9), (147, -9), (142, -8), (136, -4), (132, -3)],
    [(119, 0), (121, 1), (123, 0), (120, -2)],
    [(105, -6), (110, -7), (114, -8), (114, -9), (106, -8)],
    [(113, -22), (114, -28), (115, -34), (118, -35), (124, -33), (130, -32), (135, -35),
     (138, -35), (140, -38), (145, -38), (150, -37), (153, -32), (153, -27), (151, -24),
     (146, -19), (142, -11), (142, -14), (136, -12), (135, -15), (132, -11), (130, -12),
     (126, -14), (122, -17), (118, -20)],
    [(130, 31), (133, 34), (137, 35), (140, 36), (141, 40), (142, 44), (140, 42), (139, 38), (135, 34), (131, 32)],
    [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 55), (1, 52), (-1, 50)],
    [(43, -16), (47, -15), (50, -16), (49, -20), (47, -24), (45, -25), (44, -20), (43, -17)],
    [(167, -46), (170, -44), (173, -42), (176, -38), (174, -37), (172, -41), (169, -44)],
]

PINS = [
    (1, 38.90, -77.04, RED), (2, 40.71, -74.01, BLUE), (3, -4.10, 138.95, ORANGE),
    (4, 50.45, 30.52, RED), (5, 56.24, 43.46, PURPLE), (6, 26.57, 56.25, BLUE),
    (7, 33.89, 35.50, GREEN), (8, 32.78, 35.94, ORANGE), (9, 46.22, 6.18, BLUE),
    (10, 43.24, 76.89, PURPLE), (11, 33.45, -112.07, RED), (12, 39.90, 116.40, GREEN),
    (13, 34.27, -119.29, BLUE),
]
CLUSTER = {4, 5, 6, 7, 8, 9}


def in_poly(lon, lat, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > lat) != (yj > lat):
            xint = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if lon < xint:
                inside = not inside
        j = i
    return inside


def draw_map(x, y, w, h):
    fb.fill_rect(x, y, w, h, OCEAN)
    fb.rect_border(x, y, w, h, BORDER)
    lat_top, lat_bot = 78.0, -57.0

    def proj(lat, lon):
        return (x + (lon + 180) / 360.0 * w, y + (lat_top - lat) / (lat_top - lat_bot) * h)

    for lon in range(-150, 180, 30):
        gx, _ = proj(0, lon)
        fb.line(gx, y + 2, gx, y + h - 2, (207, 227, 242), 1)
    for lat in range(-30, 61, 30):
        _, gy = proj(lat, 0)
        fb.line(x + 2, gy, x + w - 2, gy, (207, 227, 242), 1)
    shades = [(14, 90, 168), (26, 134, 214), (53, 182, 217), (127, 209, 232)]
    lat = 76.0
    while lat > -56:
        lon = -178.0
        while lon < 180:
            if any(in_poly(lon, lat, p) for p in CONTINENTS):
                v = math.sin(lon * 12.9898 + lat * 78.233) * 43758.5453
                e = v - math.floor(v)
                e2 = 0.5 + 0.5 * math.sin(lon * 0.11 + lat * 0.23)
                idx = min(3, int((e * 0.6 + e2 * 0.4) * 4))
                px, py = proj(lat, lon)
                fb.circle(px, py, 2.05, shades[idx])
            lon += 2.9
        lat -= 2.9
    # pins
    pos = {}
    for num, plat, plon, c in PINS:
        gx, gy = proj(plat, plon)
        pos[num] = (gx, gy, c)
    # leader lines first (under discs)
    eu_box = (x + 146, y + 112, 132, 30)
    us_box = (x + 6, y + h - 66, 122, 30)
    # disc offsets so near-identical ground points stay readable; tick ends at true point
    offsets = {1: (2, -12), 2: (16, -4), 7: (-10, -2), 8: (10, 3), 11: (8, 10), 13: (-12, -8),
               4: (-4, -3), 9: (-8, 0), 5: (7, 5), 10: (10, 8), 6: (12, 8)}
    for k, num in enumerate((4, 5, 6, 7, 8, 9)):
        gx, gy, _ = pos[num]
        ox, oy = offsets.get(num, (0, 0))
        fb.line(gx + ox, gy - 9 + oy, eu_box[0] + 14 + k * 20, eu_box[1] + 2, (120, 145, 165), 1, 170)
    for k, num in enumerate((1, 2)):
        gx, gy, _ = pos[num]
        ox, oy = offsets.get(num, (0, 0))
        fb.line(gx + ox, gy - 9 + oy, us_box[0] + us_box[2] - 8 - k * 18, us_box[1] + 6, (120, 145, 165), 1, 170)
    for num, plat, plon, c in PINS:
        gx, gy, _ = pos[num]
        r = 8 if num in CLUSTER else (13 if num >= 10 else 12)
        if num in (1, 2):
            r = 10
        ox, oy = offsets.get(num, (0, 0))
        cxp, cyp = gx + ox, gy - 9 - r * 0.55 + oy
        fb.ellipse(gx + 2, gy + 2, r * 0.8, 2.5, INK, 70)
        fb.line(gx, gy, cxp, cyp + r * 0.6, shade(c, 0.7), 2)
        fb.circle(cxp, cyp, r + 1.6, WHITE)
        fb.circle(cxp, cyp, r, c)
        F("b12").draw(cxp, cyp - 7, str(num), WHITE, 0.85, "center")
    # callout boxes
    for (bx, by, bw, bh), t1, t2 in [
        (eu_box, "EUROPE / MIDEAST", "4 5 6 7 8 9"),
        (us_box, "US EAST COAST", "1 WASH · 2 NYC"),
    ]:
        fb.fill_rect(bx + 2, by + 3, bw, bh, INK, 35)
        fb.fill_rect(bx, by, bw, bh, WHITE)
        fb.rect_border(bx, by, bw, bh, BLUE, 1)
        F("b10").draw(bx + bw / 2, by + 2, t1, DBLUE, 0.9, "center")
        F("b12").draw(bx + bw / 2, by + 14, t2, INK, 0.9, "center")


# ---------- content ----------
STATS = [
    ("−6,000", "Nov jobs · exp +90k · BLS", RED),
    ("62", "Papua · 11,111 out · police", RED),
    ("$48,069", "BTC 21:29 UTC · Finnhub", BLUE),
    ("5½–3½", "Sindarov–Gukesh · FIDE", INK),
    ("$100bn", "TSMC plan · $365bn total", GREEN),
    ("10.37 in", "Thousand Oaks · NASA", DBLUE),
]
TIMELINE = [
    ("04:50", "Papua toll 62 dead"), ("11:57", "Poland ban"), ("12:50", "EU duties"),
    ("13:30", "Payrolls −6k"), ("14:00", "Chess G9"), ("17:39", "Lagarde WEF"),
    ("19:30", "Kyiv hit"), ("21:00", "Nasdaq −2.37%"),
]
LEADS = [
    ("LEAD 1 // ECONOMY // WASHINGTON 13:30 UTC", "US JOBS SHOCK: PAYROLLS FALL 6,000", art_lead1,
     "Payrolls fell 6,000 in November vs +90,000 expected (Reuters poll), with Sep–Oct revised down 78,000. Unemployment eased to 4.0% as the workforce shrank 178,000. Yields and the dollar fell; a 25bp Fed hike on 9 Dec stayed priced.",
     "BLS USDL-26-1747 · REUTERS — CONFIRMED", RED),
    ("LEAD 2 // MARKETS // NEW YORK 21:00 UTC", "AI ROUT: NVIDIA −7.8%, BITCOIN BREAKS $48,000", art_lead2,
     "Nvidia fell 7.81% to $138.81 after a filing-delay report; OpenAI’s ~$50bn run-rate was flat two months (WSJ). Nasdaq closed −2.37%, chips −6.40%; Bitcoin hit $48,069 at 21:29 UTC, first below $48,000 since Feb 2024, amid >$1bn crypto liquidations.",
     "WSJ · REUTERS · FINNHUB — CONFIRMED", BLUE),
    ("LEAD 3 // ASIA-PACIFIC // WAMENA 04:50 UTC", "PAPUA RIOTS: 62 DEAD AFTER HOAX", art_lead3,
     "Police report 62 dead, 69 injured, 11,111 evacuated since Tuesday, sparked by a Kendari dorm attack and a hoax of 18 student deaths. 39 dead in Wamena; ~1,900 extra personnel sent. Reuters could not independently verify.",
     "REUTERS · AP — POLICE FIGURES", ORANGE),
]
GRID = [
    ("EUROPE", "4 HURT", "KYIV UNDER BALLISTIC ATTACK",
     "Fri night · 2nd wave. Debris hurt 4; ~140 hrs of air alerts in November; Friday a day of mourning. Reuters.", RED),
    ("EUROPE", "1 PLANT", "UKRAINE HITS RUSSIAN EXPLOSIVES PLANT",
     "Sverdlov plant, Dzerzhinsk — sole maker of octogen/hexogen for Iskander/Kinzhal/Zircon. Zelenskiy via Reuters.", ORANGE),
    ("MID-EAST", "3 CLAIM", "HORMUZ: IRAN CLAIMS 3 MORE TANKERS MINED",
     "IRGC claim: no ship named, no independent confirmation. Brent fell to $90.42. OilPrice/IRGC; Reuters.", BLUE),
    ("MID-EAST", "11 HELD", "LEBANON ’DAY OF RAGE’ OVER HEZBOLLAH ARMS CASE",
     "Sit-ins vs cabinet referral of the 500–780kg explosives-truck case; 11 arrested, 5 soldiers hurt. Reuters.", PURPLE),
    ("MID-EAST", "6 DEAD", "ISRAEL KILLS 6 GUNMEN IN SOUTHERN SYRIA",
     "Near Abidin, Yarmouk valley; Israeli drone downed, helicopter damaged. IDF via LWJ; Reuters.", RED),
    ("EUROPE", "41 MOVES", "CHESS: SINDAROV HOLDS 5½–3½ LEAD",
     "Game 9 drawn; needs 2 pts from 5 games for the title. FIDE reports.", GREEN),
    ("AMERICAS", "$4BN", "SEC CHARGES FIDE PRESIDENT WITH $4BN FRAUD",
     "Freedom Holding/Turlov: 264 IPOs; ~$4bn shares owed alleged; stock −25–30%; denied. SEC 2026-121.", ORANGE),
    ("AMERICAS", "$365BN", "TSMC ADDS $100 BILLION US INVESTMENT",
     "Atop $265bn plan = $365bn total; Phoenix phase-5 groundbreaking, CEO CC Wei. Reuters.", BLUE),
    ("ASIA-PAC", "1–3 DEC", "KIM JONG UN’S FIRST STATE VISIT TO CHINA",
     "Armoured-train visit 1–3 Dec; Reuters analysis published 4 Dec. Reuters.", GREEN),
    ("AMERICAS", "10.37IN", "SUPER EL NIÑO: CALIFORNIA’S RECORD DELUGE",
     "Thousand Oaks 10.37in; Long Beach 4.06in record; NASA ties 1 Dec storm to record-warm seas. NASA/NWS.", CYAN),
]
WIRES = [
    ("LAGARDE TO CHAIR WORLD ECONOMIC FORUM", "ECB chief succeeds Schwab. Reuters."),
    ("EU HITS CHINA TYRES AND PAPER WITH DUTIES", "23.89–24.01% anti-subsidy duties. Reuters."),
    ("MOZAMBIQUE DEBT TALKS ’ADVANCED’", "Paris Club relief to free social spending. Reuters."),
    ("INDIA ORDERS SPICEJET TO SUSPEND FLIGHTS", "Cash-strapped carrier halted, sources say. Reuters."),
    ("SOUTH SUDAN: 22 DEAD AS VOTER REGISTRATION DISRUPTED", "Cueibet clashes; 22 books destroyed. QNC."),
    ("GAZA DISPLACEMENT SITES DECLARED ’DISASTER AREAS’", "3 hurt Fri; 20,000+ tents flooded. Dropsite/WAFA."),
    ("SAUDI INTERCEPTS MISSILE TARGETING RIYADH", "1 missile intercepted. Dropsite."),
    ("DEMOCRATS WIN 260TH HOUSE SEAT; SHUTDOWN LOOMS", "Minnesota recount; funding standoff. Dropsite."),
    ("JUDGE: TESLA DISCRIMINATION WAS ’STANDARD OPERATING PROCEDURE’", "Tentative Fremont ruling. Reuters."),
    ("’ENCRYPT NOW’: POST-QUANTUM WARNING SHAKES MARKETS", "NSA/CISA urge migration; security stocks +13%. Reuters."),
    ("WARREN: HUANG ’LIED TO CONGRESS’", "After 3-hr Senate grilling on Nvidia chips. Reuters."),
    ("CUBA SHIPWRECK SPARKS ’TREASURE’ HUNT", "Halima, 208 containers, aground near Mariel. Reuters."),
    ("POLAND MOVES TO BAN RUSSIAN ATHLETES", "Citing sabotage and airspace violations. Reuters."),
    ("FIRE AT RUSSIAN NUCLEAR RESEARCH CENTRE KILLS 5", "Sarov; officials said industrial accident. Wire."),
    ("SYRIA REFUSES TO REPAY ASSAD-ERA DEBTS TO IRAN", "~$5bn debt acknowledged; Iran loans rejected. Dropsite."),
    ("PALESTINIAN DETAINEE DIES IN ISRAELI PRISON", "Denied scabies treatment; vehicles torched. Dropsite/WAFA."),
    ("CRICKET: ANDHRA AND BARODA REACH SMAT FINAL", "Andhra chased 204/5; Rasheed 78*. IANS/Wisden."),
    ("PRETORIUS, 20, YOUNGEST CENTURION IN ALL FORMATS", "20y 252d; Stubbs 136; SA 357/8. ANI."),
    ("SURYAKUMAR REACHES 10,000 T20 RUNS", "3rd Indian after Rohit, Kohli. SMAT reports."),
    ("COPA DEL REY DRAW: MADRID FACE AVILA, BARCA GET ZARAGOZA", "Round of 32 draw. Draw reports."),
    ("ISSF: SURUCHI BRONZE, MAJOR GOLD IN ROME", "10m air pistol final. ISSF reports."),
    ("YIELDS, DOLLAR AND OIL SLIDE; GOLD REBOUNDS", "10Y 5.012%; DXY 104.86; Brent $90.42. Reuters wrap."),
    ("US CONSUMER SENTIMENT BEATS FORECASTS", "Michigan 55.7 vs 53.0 expected. UMich."),
]
DATE_LINES = [
    "NEW IN THIS EDITION: the US market close, Bitcoin below $48,000, Kyiv’s evening ballistic attack, TSMC’s $100bn announcement, the Chess Game 9 result and the SEC’s charges against the FIDE president — all after the mid-day cut.",
    "HAPPENED 4 DEC: US payrolls release, Papua toll briefing, Game 9, Lebanon’s day of rage, the Syria clash, the Hormuz mine claims, the AI stock rout.",
    "EARLIER, REPORTED 4 DEC: Kim’s China visit (1–3 Dec), California’s storm (1 Dec; NASA analysis 4 Dec), the encryption warning and Huang hearing (3 Dec), Tesla’s tentative ruling (3 Dec), Cuba’s shipwreck (announced last Thursday).",
    "BACKGROUND ONLY, NOT 4 DEC NEWS: Warren Buffett died 1 Dec, aged 96 (Berkshire Hathaway) — context for the market week, not a Friday event.",
    "STILL TO COME: South Sudan registration deadline 5 Dec; Chess Game 10 on 6 Dec; Nvidia’s late-filing notice due 7 Dec; the Federal Reserve decision 9 Dec; US CPI 10 Dec.",
    "UNVERIFIED CLAIMS FLAGGED: Iran’s Hormuz mine strikes (no ship named, no independent confirmation) and Papua’s toll (police figures; Reuters could not independently verify).",
]
LEGEND = [
    "1 Washington · 2 New York · 3 Wamena",
    "4 Kyiv · 5 Dzerzhinsk · 6 Hormuz",
    "7 Beirut · 8 Abidin · 9 Geneva",
    "10 Almaty · 11 Phoenix · 12 Beijing",
    "13 Ventura",
]


# ---------- layout ----------
def main():
    fb.fill_rect(0, 0, W, H, GROUND)
    M = 14
    CW = W - 2 * M  # 996

    # header row
    F("b11").draw(M, 14, "WORLD NEWS CONTROL // DATA WALL", BLUE, 0.9)
    chip_right(W - M, 12, "36 STORIES · 6 REGIONS", WHITE, DBLUE, "b11", 6, 16)
    fb.rect_border(W - M - F("b11").width("36 STORIES · 6 REGIONS", 0.9) - 12, 12,
                   F("b11").width("36 STORIES · 6 REGIONS", 0.9) + 12, 16, BLUE)

    # masthead
    F("b44").draw(M, 26, "FRIDAY 4 DECEMBER 2026", INK, 0.78)
    chip_right(W - M, 28, "FULL-DAY EDITION", BLUE, WHITE, "b11", 8, 17)
    chip_right(W - M, 49, "CUT-OFF 21:30 UTC", AMBER, INK, "b11", 8, 17)

    # leads band
    fb.fill_rect(M, 70, CW, 18, AMBER)
    F("b13").draw_fit(M + CW / 2, 73, "LEADS: US JOBS SHOCK · AI ROUT HITS NVIDIA & BITCOIN · PAPUA RIOTS: 62 DEAD",
                      INK, CW - 16, 0.9, "center")

    # stat strip
    sy = 86
    fb.panel(M, sy, CW, 34)
    cellw = CW / 6
    for i, (num, cap, c) in enumerate(STATS):
        cx = M + i * cellw
        if i:
            fb.line(cx, sy + 4, cx, sy + 30, BORDER, 1)
        F("b20").draw_fit(cx + 8, sy + 2, num, c, cellw - 14, 0.9)
        F("r10").draw_fit(cx + 8, sy + 23, cap, MUTED, cellw - 12, 0.92)

    # timeline
    ty = 121
    fb.panel(M, ty, CW, 37, fill=PALE_BLUE)
    F("b11").draw(M + 8, ty + 2, "THE DAY IN UTC", DBLUE, 0.9)
    tw = CW / 4
    for i, (tm, tx) in enumerate(TIMELINE):
        cx = M + (i % 4) * tw + 8
        cy = ty + 14 + (i // 4) * 11
        F("mb11").draw(cx, cy, tm, BLUE, 0.9)
        F("r11").draw_fit(cx + 42, cy, tx, INK, tw - 52, 0.92)

    # leads
    ly = 160
    lh_total = 186
    colw = (CW - 12) / 3
    for i, (kicker, head, art, body, src, accent) in enumerate(LEADS):
        cx = M + i * (colw + 6)
        fb.panel(cx, ly, colw, lh_total)
        fb.fill_rect(cx, ly, colw, 3, accent)
        F("b10").draw_fit(cx + 8, ly + 5, kicker, accent, colw - 14, 0.88)
        hy = ly + 17
        F("b24").draw_wrapped(cx + 8, hy, head, INK, colw - 14, 23, 0.8, 2)
        ay = hy + 47
        art(cx + 6, ay, colw - 12, 60)
        by = ay + 63
        F("r11").draw_wrapped(cx + 8, by, body, INK, colw - 15, 11.5, 0.74, 4)
        F("b9").draw_fit(cx + 8, ly + lh_total - 12, src, MUTED, colw - 14, 0.9)

    # grid header
    gy = ly + lh_total + 5
    F("b13").draw(M, gy, "MORE TOP STORIES // 10 REPORTS", INK, 0.9)
    F("b11").draw(W - M, gy + 1, "4–13 · SIX REGIONS, FIVE FIELDS", MUTED, 0.9, "right")
    gy += 16
    gcolw = (CW - 24) / 5
    growh = 122
    for idx, (region, keyfig, head, body, accent) in enumerate(GRID):
        cx = M + (idx % 5) * (gcolw + 6)
        cy = gy + (idx // 5) * (growh + 5)
        fb.panel(cx, cy, gcolw, growh)
        chipw = chip(cx + 5, cy + 4, str(idx + 1), accent, WHITE, "b11", 5, 14)
        F("b10").draw(cx + 9 + chipw, cy + 5, region, MUTED, 0.88)
        F("b10").draw(cx + gcolw - 5, cy + 5, keyfig, accent, 0.88, "right")
        F("b15").draw_wrapped(cx + 6, cy + 19, head, INK, gcolw - 11, 15, 0.68, 2)
        GRID_SCENES[idx](cx + 5, cy + 50, gcolw - 10, 38)
        F("r10").draw_wrapped(cx + 6, cy + 89, body, INK, gcolw - 11, 11, 0.76, 3)

    # lower: wires + map
    wy = gy + 2 * growh + 9
    wh = 300
    wires_w = 636
    map_w = CW - wires_w - 6
    fb.panel(M, wy, wires_w, wh)
    F("b12").draw(M + 8, wy + 4, "WIRES // 23 BRIEFS", INK, 0.9)
    F("b10").draw(M + wires_w - 8, wy + 5, "W1–W12 | W13–W23", MUTED, 0.9, "right")
    wcolw = (wires_w - 20) / 2
    hf = F("b11"); df = F("r10")
    measured = []
    for i, (head, det) in enumerate(WIRES):
        measured.append(hf.wrap(f"W{i + 1} {head}", wcolw - 4, 0.72))
    avail = wh - 24
    for col in range(2):
        cx = M + 8 + col * (wcolw + 6)
        rng = list(range(0, 12)) if col == 0 else list(range(12, 23))
        n_head = sum(len(measured[i]) for i in rng)
        natural = n_head * 11.5 + len(rng) * 10.5
        lh_h = 11.5 + min(2.0, max(0.0, (avail - natural) / max(1, n_head)))
        yy = wy + 19
        for i in rng:
            head, det = WIRES[i]
            for ln in measured[i]:
                if ln.startswith(f"W{i + 1} "):
                    pre = f"W{i + 1}"
                    F("b11").draw(cx, yy, pre, BLUE, 0.72)
                    F("b11").draw(cx + F("b11").width(pre + " ", 0.72), yy, ln[len(pre) + 1:], INK, 0.72)
                else:
                    F("b11").draw(cx, yy, ln, INK, 0.72)
                yy += lh_h
            df.draw_fit(cx + 2, yy, det, MUTED, wcolw - 6, 0.92, min_xs=0.7)
            yy += 10.5
    fb.line(M + wires_w / 2 + 1, wy + 20, M + wires_w / 2 + 1, wy + wh - 6, BORDER, 1)

    # map panel
    mx = M + wires_w + 6
    fb.panel(mx, wy, map_w, wh)
    F("b12").draw(mx + 8, wy + 4, "WORLD MAP // 13 PINS", INK, 0.9)
    draw_map(mx + 6, wy + 19, map_w - 12, 200)
    ly2 = wy + 223
    for i, ln in enumerate(LEGEND):
        F("r10").draw_fit(mx + 8, ly2 + i * 12, ln, INK, map_w - 14, 0.92)
    F("r9").draw(mx + 8, wy + wh - 13, "True lat/lon. Dots shaded by elevation.", MUTED, 0.9)

    # log panel
    logy = wy + wh + 5
    logh = 80
    fb.panel(M, logy, CW, logh, fill=PALE_AMBER, border=(230, 200, 140))
    F("b11").draw_fit(M + 8, logy + 3,
                      "LOG // DATE CHECK — Full-day edition, cut-off 21:30 UTC, Friday 4 December 2026.",
                      INK, CW - 16, 0.9)
    yy = logy + 14
    for ln in DATE_LINES:
        label, _, rest = ln.partition(": ")
        bf = F("b9"); rf = F("r9")
        xs = 0.9
        while xs > 0.6 and bf.width(label + ": ", xs) + rf.width(rest, xs) > CW - 16:
            xs -= 0.02
        bf.draw(M + 8, yy, label + ": ", INK, xs)
        rf.draw(M + 8 + bf.width(label + ": ", xs), yy, rest, INK, xs)
        yy += 9.4
    F("r9").draw_fit(M + 8, logy + logh - 10,
                     "SOURCES: BLS · Reuters · AP · WSJ · SEC · NASA/NWS · FIDE reports · Bloomberg · Dropsite · IANS/Wisden · Finnhub — 4 Dec 2026.",
                     MUTED, CW - 16, 0.9)

    # footer
    fy = logy + logh + 3
    F("b10").draw(M, fy, "WORLD NEWS CONTROL · FRIDAY 4 DECEMBER 2026 · ONE PAGE · 36 STORIES", INK, 0.9)
    F("b10").draw(W - M, fy, "END OF TRANSMISSION", RED, 0.9, "right")

    outdir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    outdir.mkdir(parents=True, exist_ok=True)
    write_png(outdir / "entry.png", fb.buf, W, H)


if __name__ == "__main__":
    main()
