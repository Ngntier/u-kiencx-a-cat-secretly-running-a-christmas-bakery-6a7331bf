#!/usr/bin/env python3
"""A cat secretly running a Christmas bakery, drawn procedurally.

Stdlib only: a tiny raster canvas, shape helpers, and a hand-rolled
PNG encoder (zlib + struct). Writes entry.png into MAKEFUN_OUTPUT_DIR.
"""
import math
import os
import struct
import zlib

W = H = 1024


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h, base):
        self.w, self.h = w, h
        self.px = bytearray(bytes(base) * (w * h))

    def put(self, x, y, col, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i:i + 3] = bytes(col)
            elif alpha > 0.0:
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - alpha) + col[k] * alpha)

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        xa, xb = max(0, int(x0)), min(self.w, int(x1))
        if xb <= xa:
            return
        if alpha >= 1.0:
            row = bytes(col) * (xb - xa)
            for y in range(max(0, int(y0)), min(self.h, int(y1))):
                i = (y * self.w + xa) * 3
                self.px[i:i + len(row)] = row
        elif alpha > 0.0:
            tables = [bytes(int(v * (1 - alpha) + col[k] * alpha)
                            for v in range(256)) for k in range(3)]
            span = (xb - xa) * 3
            for y in range(max(0, int(y0)), min(self.h, int(y1))):
                i = (y * self.w + xa) * 3
                for k in range(3):
                    seg = bytes(self.px[i + k:i + span:3])
                    self.px[i + k:i + span:3] = seg.translate(tables[k])

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        span = max(1, int(y1) - int(y0))
        for y in range(max(0, int(y0)), min(self.h, int(y1))):
            self.rect(x0, y, x1, y + 1, mix(top, bottom, (y - y0) / span))

    def rrect(self, x0, y0, x1, y1, r, col, alpha=1.0):
        self.rect(x0 + r, y0, x1 - r, y1, col, alpha)
        self.rect(x0, y0 + r, x1, y1 - r, col, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.ellipse(cx, cy, r, r, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / max(1.0, ry)
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            self.rect(cx - half, y, cx + half, y + 1, col, alpha)

    def ring(self, cx, cy, rx, ry, thick, col, alpha=1.0):
        grow = thick / 2 / min(rx, ry)
        for y in range(max(0, int(cy - ry * (1 + grow))),
                       min(self.h, int(cy + ry * (1 + grow)) + 1)):
            t = (y - cy) / ry
            outer = 1 + grow
            if abs(t) > outer:
                continue
            xo = rx * math.sqrt(max(0.0, outer * outer - t * t))
            inner = 1 - grow
            xi = rx * math.sqrt(inner * inner - t * t) if abs(t) < inner else 0.0
            self.rect(cx - xo, y, cx - xi, y + 1, col, alpha)
            self.rect(cx + xi, y, cx + xo, y + 1, col, alpha)

    def poly(self, pts, col, alpha=1.0):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            nodes = []
            for i in range(len(pts)):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % len(pts)]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    nodes.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self.rect(nodes[i], y, nodes[i + 1], y + 1, col, alpha)

    def line(self, x0, y0, x1, y1, thick, col, alpha=1.0):
        steps = max(2, int(math.hypot(x1 - x0, y1 - y0)))
        for s in range(steps + 1):
            t = s / steps
            self.ellipse(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                         thick / 2, thick / 2, col, alpha)

    def curve(self, pts, thick, col, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      thick, col, alpha)

    def glow(self, cx, cy, r, col, strength=0.35):
        for rad in range(int(r), 0, -6):
            self.ellipse(cx, cy, rad, rad, col, strength * (1 - rad / r) * 0.16)

    def save_png(self, path):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * stride:(y + 1) * stride]

        def chunk(kind, data):
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(png)


# palette
WALL_T, WALL_B = (38, 84, 70), (24, 58, 50)
WOOD_D, WOOD, WOOD_L = (92, 52, 30), (140, 84, 44), (188, 122, 66)
CREAM, FLOUR = (250, 238, 214), (255, 252, 244)
RED, RED_D = (196, 48, 44), (148, 32, 34)
GREEN, GREEN_D = (52, 128, 72), (30, 88, 50)
GOLD, ORANGE = (246, 184, 64), (240, 138, 52)
NIGHT, NIGHT_L = (18, 30, 66), (44, 66, 118)
BRICK, BRICK_D = (158, 76, 56), (120, 54, 42)
CAT, CAT_D, CAT_L = (238, 150, 66), (206, 106, 40), (252, 196, 128)
INK = (52, 34, 28)


def star(c, cx, cy, r, col, alpha=1.0, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    c.poly(pts, col, alpha)


def garland(c, x0, x1, y, sag):
    pts = [(x0 + (x1 - x0) * t / 24,
            y + sag * math.sin(math.pi * t / 24)) for t in range(25)]
    c.curve(pts, 26, GREEN_D)
    for i, (x, yy) in enumerate(pts):
        if i % 2 == 0:
            c.ellipse(x, yy - 6, 17, 13, GREEN)
        if i % 4 == 2:
            c.ellipse(x, yy + 8, 7, 7, RED)
            c.ellipse(x - 3, yy + 5, 2, 2, CREAM)


def string_lights(c):
    bulbs = [RED, GOLD, (96, 200, 150), (250, 240, 200), (240, 120, 90)]
    for row, (y0, sag) in enumerate(((36, 64), (96, 52))):
        pts = [(-10 + 1044 * t / 40, y0 + sag * math.sin(math.pi * t / 40))
               for t in range(41)]
        c.curve(pts, 4, (20, 36, 32))
        for i in range(2, 40, 3):
            x, y = pts[i]
            col = bulbs[(i // 3 + row) % len(bulbs)]
            c.glow(x, y + 16, 34, col, 0.5)
            c.rect(x - 3, y, x + 3, y + 10, INK)
            c.ellipse(x, y + 19, 9, 12, col)
            c.ellipse(x - 3, y + 14, 3, 4, CREAM, 0.85)


def window(c):
    # arched night window, left: the secrecy cue
    c.rrect(52, 128, 312, 540, 26, WOOD_D)
    c.rrect(68, 144, 296, 524, 20, NIGHT)
    for y in range(144, 524):
        t = (y - 144) / 380
        c.rect(68, y, 296, y + 1, mix(NIGHT_L, NIGHT, t))
    c.ellipse(182, 196, 128, 62, NIGHT_L)          # arch top blend
    c.ellipse(238, 208, 34, 34, (252, 238, 190))   # moon
    c.ellipse(222, 198, 30, 30, mix(NIGHT_L, NIGHT, 0.18))
    for sx, sy, sr in ((104, 196, 5), (142, 258, 4), (96, 322, 4),
                       (196, 300, 5), (262, 330, 4), (128, 396, 4),
                       (238, 420, 4), (170, 356, 3)):
        star(c, sx, sy, sr * 2.2, (255, 246, 210), 0.95)
    c.poly([(68, 524), (68, 478), (130, 452), (206, 476), (296, 458),
            (296, 524)], (226, 238, 248))          # snowy hills, clipped
    c.poly([(68, 524), (150, 486), (232, 502), (296, 488), (296, 524)],
           (205, 226, 242))
    for tx in (108, 150, 258):                     # distant pines
        c.poly([(tx, 408), (tx - 22, 470), (tx + 22, 470)], (24, 70, 60))
        c.poly([(tx, 380), (tx - 17, 436), (tx + 17, 436)], (32, 88, 68))
    c.rect(176, 144, 188, 524, WOOD_D)             # panes
    c.rect(68, 330, 296, 342, WOOD_D)
    c.rrect(68, 144, 296, 524, 20, CREAM, 0.0)
    c.poly([(52, 128), (118, 128), (92, 330), (52, 400)], RED_D)   # curtains
    c.poly([(312, 128), (246, 128), (272, 330), (312, 400)], RED_D)
    c.poly([(52, 128), (104, 128), (84, 300), (52, 360)], RED)
    c.poly([(312, 128), (260, 128), (280, 300), (312, 360)], RED)
    c.rect(40, 532, 324, 556, WOOD)                # sill
    c.rect(40, 532, 324, 542, WOOD_L)
    # hanging blank sign with a crescent: closed for the night
    c.line(150, 452, 128, 486, 4, INK)
    c.line(214, 452, 236, 486, 4, INK)
    c.rrect(118, 484, 246, 552, 10, WOOD_D)
    c.rrect(126, 492, 238, 544, 8, CREAM)
    c.ellipse(182, 518, 17, 17, GOLD)
    c.ellipse(172, 512, 15, 15, CREAM)
    star(c, 208, 506, 8, GOLD)


def shelf(c, x, y):
    c.rect(x, y + 64, x + 150, y + 78, WOOD_D)
    c.rect(x, y + 64, x + 150, y + 70, WOOD_L)
    for i, (jx, col) in enumerate(((x + 8, RED), (x + 56, GOLD), (x + 104, GREEN))):
        c.rrect(jx, y + 14, jx + 38, y + 64, 7, (238, 228, 204))
        c.rect(jx + 4, y + 34, jx + 34, y + 60, col, 0.75)
        c.rrect(jx + 2, y + 6, jx + 36, y + 18, 5, WOOD)


def oven(c):
    # brick oven, right, fire glowing
    c.rrect(726, 330, 992, 770, 24, BRICK_D)
    c.rrect(740, 344, 978, 758, 20, BRICK)
    for row in range(9):
        y = 372 + row * 44
        c.rect(740, y, 978, y + 5, BRICK_D, 0.65)
        for col in range(4):
            x = 786 + col * 56 + (28 if row % 2 else 0)
            c.rect(x, y - 40, x + 5, y, BRICK_D, 0.55)
    c.rect(714, 306, 1004, 338, WOOD_D)            # mantel
    c.rect(714, 306, 1004, 318, WOOD_L)
    garland(c, 726, 992, 348, 30)
    for sx, col in ((772, RED), (938, GREEN)):    # stockings
        c.rrect(sx, 338, sx + 34, 396, 8, col)
        c.ellipse(sx + 30, 394, 20, 14, col)
        c.rect(sx, 338, sx + 34, 354, CREAM)
    # arched mouth
    c.ellipse(859, 560, 104, 104, (40, 22, 18))
    c.rect(755, 560, 963, 724, (40, 22, 18))
    c.ellipse(859, 586, 88, 84, (120, 44, 20))
    c.rect(771, 586, 947, 714, (120, 44, 20))
    c.glow(859, 640, 150, ORANGE, 0.85)
    for fx, fh, col in ((812, 96, RED), (859, 128, ORANGE), (906, 92, RED)):
        c.poly([(fx - 30, 700), (fx, 700 - fh), (fx + 30, 700)], col)
        c.poly([(fx - 17, 700), (fx, 700 - fh * 0.62), (fx + 17, 700)], GOLD)
    c.line(790, 706, 928, 690, 22, WOOD_D)
    c.line(796, 690, 922, 708, 20, (70, 40, 24))
    for ex in range(786, 940, 26):
        c.ellipse(ex, 716, 7, 5, GOLD)
    c.rrect(742, 724, 976, 756, 10, WOOD_D)        # hearth shelf
    star(c, 859, 404, 20, GOLD)                    # star above the arch
    c.ellipse(776, 452, 21, 21, GOLD)              # oven thermometer dial
    c.ellipse(776, 452, 15, 15, CREAM)
    c.line(776, 452, 786, 442, 4, RED)
    c.line(792, 512, 926, 512, 10, (70, 44, 36))   # oven door handle bar


def background(c):
    c.vgrad(0, 0, W, 800, WALL_T, WALL_B)
    for x in range(0, W, 86):                      # faint wall stripes
        c.rect(x, 0, x + 34, 800, CREAM, 0.045)
    c.rect(0, 786, W, 800, WOOD_D)
    for y in range(800, H, 56):                    # floor boards
        c.rect(0, y, W, y + 56, mix(WOOD, WOOD_D, (y - 800) / 224))
        c.rect(0, y, W, y + 4, WOOD_D, 0.7)
    window(c)
    shelf(c, 330, 330)
    shelf(c, 560, 330)
    oven(c)
    string_lights(c)
    garland(c, 330, 700, 150, 46)
    # wreath centre-top, behind the chef hat
    c.ring(512, 208, 74, 74, 34, GREEN_D)
    c.ring(512, 208, 74, 74, 22, GREEN)
    for i in range(12):
        a = i * math.pi / 6
        c.ellipse(512 + 74 * math.cos(a), 208 + 74 * math.sin(a), 8, 8, RED)
    c.poly([(512, 292), (478, 262), (546, 262)], RED)   # bow
    c.ellipse(512, 276, 12, 10, RED_D)
    c.glow(512, 470, 430, (255, 196, 110), 0.55)   # warm room light


def cookie(c, cx, cy, r, kind):
    c.ellipse(cx, cy + 4, r, r * 0.82, (120, 72, 36))
    if kind == "star":
        star(c, cx, cy, r, (214, 150, 80))
        star(c, cx, cy, r * 0.62, CREAM)
        c.ellipse(cx, cy, 5, 5, RED)
    elif kind == "round":
        c.ellipse(cx, cy, r, r * 0.82, (222, 162, 92))
        for dx, dy in ((-0.4, -0.2), (0.35, -0.3), (0.05, 0.25), (-0.25, 0.35)):
            c.ellipse(cx + dx * r, cy + dy * r, 5, 4, (90, 50, 30))
    else:  # gingerbread person
        c.ellipse(cx, cy - r * 0.85, r * 0.42, r * 0.42, (176, 104, 54))
        c.rrect(cx - r * 0.34, cy - r * 0.45, cx + r * 0.34, cy + r * 0.55,
                12, (176, 104, 54))
        c.line(cx - r * 0.3, cy - r * 0.2, cx - r * 0.85, cy + r * 0.15, r * 0.34,
               (176, 104, 54))
        c.line(cx + r * 0.3, cy - r * 0.2, cx + r * 0.85, cy + r * 0.15, r * 0.34,
               (176, 104, 54))
        c.line(cx - r * 0.18, cy + r * 0.5, cx - r * 0.5, cy + r * 1.05, r * 0.36,
               (176, 104, 54))
        c.line(cx + r * 0.18, cy + r * 0.5, cx + r * 0.5, cy + r * 1.05, r * 0.36,
               (176, 104, 54))
        c.ellipse(cx - r * 0.15, cy - r * 0.9, 3, 3, CREAM)
        c.ellipse(cx + r * 0.15, cy - r * 0.9, 3, 3, CREAM)
        for i in range(3):
            c.ellipse(cx, cy - r * 0.25 + i * r * 0.3, 4, 4,
                      (RED, GREEN, GOLD)[i])


def paw(c, cx, cy, s=1.0, col=None):
    col = col or CAT_L
    c.ellipse(cx, cy, 34 * s, 27 * s, col)
    for dx in (-24, -8, 8, 24):
        c.ellipse(cx + dx * s, cy - 24 * s, 11 * s, 13 * s, col)
        c.line(cx + dx * s, cy - 30 * s, cx + dx * s, cy - 16 * s, 3, CAT_D, 0.6)


def cat(c):
    # tail curling up on the right, striped, tip cream
    tail = [(648, 780), (716, 742), (748, 668), (736, 592), (700, 548)]
    c.curve(tail, 52, CAT)
    for x, y in tail[1:4]:
        c.line(x - 18, y + 12, x + 18, y - 12, 13, CAT_D, 0.8)
    c.ellipse(700, 548, 26, 26, CAT)
    c.line(684, 562, 716, 536, 12, CAT_D, 0.8)
    # torso
    c.ellipse(512, 700, 182, 196, CAT)
    c.ellipse(512, 724, 150, 168, CAT_L, 0.55)
    # arms reaching to the counter (paws drawn later, over the props)
    c.curve([(392, 648), (330, 716), (318, 786)], 58, CAT)
    c.curve([(632, 648), (690, 700), (712, 742)], 58, CAT)
    for x, y in ((356, 694), (338, 738), (664, 684), (694, 720)):
        c.line(x - 16, y - 14, x + 16, y + 14, 12, CAT_D, 0.75)
    # apron
    c.poly([(428, 592), (596, 592), (648, 822), (376, 822)], CREAM)
    c.poly([(428, 592), (596, 592), (606, 640), (418, 640)], (243, 226, 196))
    c.line(428, 592, 376, 822, 9, RED)
    c.line(596, 592, 648, 822, 9, RED)
    c.line(448, 592, 512, 548, 10, RED)            # neck straps
    c.line(576, 592, 512, 548, 10, RED)
    c.rrect(462, 716, 562, 792, 14, (243, 226, 196))   # pocket
    c.rrect(462, 716, 562, 740, 10, RED)
    star(c, 512, 766, 17, GOLD)
    cookie(c, 512, 668, 26, "ginger")
    # red scarf
    c.ellipse(512, 566, 104, 40, RED)
    c.ellipse(512, 554, 104, 34, (216, 72, 62))
    c.poly([(588, 584), (626, 588), (612, 664), (580, 636)], RED_D)
    c.line(584, 634, 614, 658, 7, GOLD)
    # ears peeking out beside the hat
    c.poly([(386, 392), (338, 244), (472, 316)], CAT)
    c.poly([(638, 392), (686, 244), (552, 316)], CAT)
    c.poly([(388, 362), (362, 282), (438, 322)], (244, 164, 150))
    c.poly([(636, 362), (662, 282), (586, 322)], (244, 164, 150))
    # head
    c.ellipse(512, 446, 172, 142, CAT)
    c.poly([(356, 470), (322, 520), (372, 536)], CAT)   # cheek fluff
    c.poly([(668, 470), (702, 520), (652, 536)], CAT)
    c.ellipse(512, 516, 96, 62, CREAM)                  # muzzle
    c.ellipse(404, 506, 34, 20, (244, 150, 120), 0.55)  # blush
    c.ellipse(620, 506, 34, 20, (244, 150, 120), 0.55)
    for dx in (-52, 0, 52):                             # forehead stripes
        c.line(512 + dx, 330, 512 + dx, 366, 13, CAT_D, 0.85)
    for sx, sy in ((372, 452), (652, 452)):             # cheek stripes
        c.line(sx - 22, sy, sx + 22, sy + 8, 11, CAT_D, 0.8)
    # eyes glancing sideways: caught in the act
    for ex in (446, 578):
        c.ellipse(ex, 452, 37, 44, CREAM)
        c.ellipse(ex - 13, 456, 23, 32, (52, 140, 84))
        c.ellipse(ex - 15, 456, 11, 24, INK)
        c.ellipse(ex - 21, 440, 7, 9, CREAM)
        c.ring(ex, 452, 37, 44, 5, INK, 0.75)
    c.curve([(408, 398), (446, 384), (484, 396)], 9, CAT_D)   # raised brows
    c.curve([(540, 396), (578, 384), (616, 398)], 9, CAT_D)
    # nose and small guilty smile
    c.poly([(494, 500), (530, 500), (512, 520)], (226, 96, 104))
    c.curve([(512, 520), (512, 534), (492, 544), (476, 536)], 6, INK)
    c.curve([(512, 534), (532, 544), (548, 536)], 6, INK)
    for side in (-1, 1):                                # whiskers
        for dy in (-14, 4, 22):
            c.line(512 + side * 62, 512 + dy * 0.5,
                   512 + side * 168, 500 + dy, 4, CREAM, 0.9)
    c.ellipse(560, 498, 16, 11, FLOUR, 0.8)             # flour on cheek
    c.ellipse(452, 386, 13, 9, FLOUR, 0.7)
    # tall chef hat
    for hx, hy, hr in ((440, 252, 66), (512, 218, 78), (584, 252, 66),
                       (476, 272, 58), (548, 272, 58)):
        c.ellipse(hx, hy, hr, hr * 0.86, (238, 230, 214))
    for hx, hy, hr in ((440, 244, 60), (512, 210, 72), (584, 244, 60)):
        c.ellipse(hx, hy, hr, hr * 0.86, FLOUR)
    c.rrect(404, 286, 620, 348, 22, (238, 230, 214))
    c.rrect(404, 286, 620, 336, 20, FLOUR)
    c.rect(404, 330, 620, 340, RED)
    star(c, 512, 312, 13, GOLD)


def counter(c):
    c.ellipse(512, 806, 470, 40, (0, 0, 0), 0.18)       # soft shadow
    c.poly([(24, 788), (1000, 788), (1024, 862), (0, 862)], WOOD_L)
    c.poly([(24, 788), (1000, 788), (1008, 816), (16, 816)], (206, 146, 86))
    c.rect(0, 862, W, H, WOOD)
    for x in range(64, W, 128):                         # front panels
        c.rrect(x, 892, x + 96, 992, 12, WOOD_D, 0.55)
        c.rrect(x + 8, 900, x + 88, 984, 10, WOOD, 0.9)
    c.rect(0, 862, W, 876, WOOD_D)
    garland(c, 60, 964, 884, 40)
    for gx in (180, 512, 844):                          # hanging ornaments
        c.line(gx, 918, gx, 946, 4, GOLD)
        c.ellipse(gx, 962, 17, 17, RED)
        c.ellipse(gx - 6, 955, 5, 5, CREAM, 0.9)


def flour_pawprint(c, cx, cy, s=1.0):
    c.ellipse(cx, cy, 13 * s, 10 * s, FLOUR, 0.85)
    for dx, dy in ((-15, -11), (-5, -15), (5, -15), (15, -11)):
        c.ellipse(cx + dx * s, cy + dy * s, 5 * s, 6 * s, FLOUR, 0.85)


def props(c):
    # flour dusting across the worktop
    for fx, fy, fr in ((300, 828, 130), (520, 842, 110), (700, 830, 90),
                       (150, 842, 80)):
        c.ellipse(fx, fy, fr, fr * 0.22, FLOUR, 0.5)
    flour_pawprint(c, 566, 838)
    flour_pawprint(c, 626, 824, 0.85)
    flour_pawprint(c, 470, 826, 0.8)
    # tray of finished cookies, left
    c.rrect(66, 796, 262, 856, 12, (96, 100, 108))
    c.rrect(76, 802, 252, 848, 10, (140, 146, 154))
    cookie(c, 118, 826, 27, "star")
    cookie(c, 172, 832, 27, "round")
    cookie(c, 224, 824, 25, "star")
    # dough + rolling pin, left paw on the pin
    c.ellipse(392, 834, 118, 30, (246, 226, 186))
    c.ellipse(392, 826, 108, 27, (252, 238, 206))
    c.line(282, 800, 506, 838, 40, (222, 172, 110))
    c.line(282, 794, 506, 832, 14, (240, 198, 140))
    c.line(246, 788, 284, 800, 17, WOOD_D)
    c.line(504, 838, 544, 850, 17, WOOD_D)
    paw(c, 338, 796, 1.05)
    # gingerbread person standing guard by the dough
    cookie(c, 586, 800, 34, "ginger")
    # mixing bowl, right
    c.ellipse(842, 838, 74, 20, (0, 0, 0), 0.15)
    c.poly([(772, 800), (912, 800), (884, 856), (800, 856)], RED)
    c.ellipse(842, 800, 70, 17, RED_D)
    c.ellipse(842, 798, 60, 13, (252, 238, 206))
    c.line(866, 792, 916, 744, 13, WOOD_L)              # spoon
    c.ellipse(920, 740, 15, 19, WOOD_L)
    c.ellipse(824, 794, 12, 6, FLOUR, 0.9)
    # held tray of star cookies, right paw underneath
    c.ellipse(716, 756, 96, 22, (96, 100, 108))
    c.ellipse(716, 750, 88, 19, (150, 156, 164))
    cookie(c, 664, 736, 26, "star")
    cookie(c, 722, 730, 27, "round")
    cookie(c, 776, 738, 24, "star")
    paw(c, 714, 772, 0.95)
    # steam curls: everything is fresh from the oven
    for sx, sy in ((664, 696), (776, 700), (842, 758)):
        pts = [(sx + 9 * math.sin(t * 2.4), sy - t * 64) for t in
               (i / 12 for i in range(13))]
        c.curve(pts, 6, CREAM, 0.38)
    # flour sack on the floor, bottom right corner
    c.rrect(902, 920, 1006, 1018, 18, (232, 214, 182))
    c.rrect(922, 900, 986, 936, 12, (243, 228, 198))
    c.ellipse(954, 972, 30, 24, FLOUR, 0.85)
    star(c, 954, 972, 13, GOLD)
    flour_pawprint(c, 884, 996, 1.1)
    flour_pawprint(c, 820, 1010, 0.9)


def main():
    c = Canvas(W, H, WALL_B)
    background(c)
    cat(c)
    counter(c)
    props(c)
    # gentle vignette so the warm centre carries the picture
    for rad, alpha in ((760, 0.05), (860, 0.06), (960, 0.07)):
        c.ring(512, 500, rad, rad, 130, (10, 18, 16), alpha)
    out = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out, exist_ok=True)
    c.save_png(os.path.join(out, "entry.png"))


if __name__ == "__main__":
    main()
