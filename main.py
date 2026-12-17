#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

A tiny pure-stdlib rasterizer draws one cartoon scene at 2x resolution,
box-downsamples it for anti-aliasing, and writes a PNG with a hand-rolled
encoder (zlib + struct only). No text appears anywhere in the picture.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024
SS = 2
N = W * SS
buf = bytearray(N * N * 3)


def sc(v):
    return int(round(v * SS))


def fill_span(y, x0, x1, c, a=255):
    if y < 0 or y >= N:
        return
    x0 = max(0, x0)
    x1 = min(N, x1)
    if x1 <= x0:
        return
    i = (y * N + x0) * 3
    if a >= 255:
        buf[i:i + (x1 - x0) * 3] = bytes(c) * (x1 - x0)
    else:
        ia = 255 - a
        for x in range(x0, x1):
            j = (y * N + x) * 3
            buf[j] = (c[0] * a + buf[j] * ia) // 255
            buf[j + 1] = (c[1] * a + buf[j + 1] * ia) // 255
            buf[j + 2] = (c[2] * a + buf[j + 2] * ia) // 255


def rect(x, y, w, h, c, a=255):
    for yy in range(sc(y), sc(y + h)):
        fill_span(yy, sc(x), sc(x + w), c, a)


def ellipse(cx, cy, rx, ry, c, a=255):
    cx, cy, rx, ry = sc(cx), sc(cy), max(1, sc(rx)), max(1, sc(ry))
    for yy in range(cy - ry, cy + ry + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = int(rx * math.sqrt(1 - t * t))
        fill_span(yy, cx - dx, cx + dx + 1, c, a)


def circle(cx, cy, r, c, a=255):
    ellipse(cx, cy, r, r, c, a)


def poly(points, c, a=255):
    pts = [(sc(x), sc(y)) for x, y in points]
    ys = [p[1] for p in pts]
    for yy in range(min(ys), max(ys) + 1):
        nodes = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if y1 == y2:
                continue
            if min(y1, y2) <= yy < max(y1, y2):
                nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            fill_span(yy, int(nodes[i]), int(nodes[i + 1]) + 1, c, a)


def stamp(cx, cy, r, c, a=255):
    circle(cx, cy, r, c, a)


def line(x1, y1, x2, y2, w, c, a=255):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, w / 3.0)))
    for i in range(steps + 1):
        t = i / steps
        stamp(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2.0, c, a)


def polyline(points, w, c, a=255):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], w, c, a)


def bezier(p0, p1, p2, p3, w, c, a=255):
    prev = p0
    for i in range(1, 41):
        t = i / 40.0
        u = 1 - t
        x = (u ** 3 * p0[0] + 3 * u * u * t * p1[0]
             + 3 * u * t * t * p2[0] + t ** 3 * p3[0])
        y = (u ** 3 * p0[1] + 3 * u * u * t * p1[1]
             + 3 * u * t * t * p2[1] + t ** 3 * p3[1])
        line(prev[0], prev[1], x, y, w, c, a)
        prev = (x, y)


def arc(cx, cy, rx, ry, a0, a1, w, c, a=255):
    steps = max(8, int(abs(a1 - a0) / 2.0))
    prev = None
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + rx * math.cos(t), cy + ry * math.sin(t))
        if prev is not None:
            line(prev[0], prev[1], p[0], p[1], w, c, a)
        prev = p


def rounded_rect(x, y, w, h, r, c, a=255):
    rect(x + r, y, w - 2 * r, h, c, a)
    rect(x, y + r, w, h - 2 * r, c, a)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, c, a)


def star(cx, cy, r, c, a=255):
    pts = []
    for i in range(8):
        ang = math.radians(i * 45 - 90)
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    poly(pts, c, a)


def drop(cx, cy, r, c, a=255):
    circle(cx, cy + r * 0.35, r * 0.72, c, a)
    poly([(cx - r * 0.62, cy + r * 0.35), (cx + r * 0.62, cy + r * 0.35),
          (cx, cy - r * 1.15)], c, a)


# Palette
INK = (58, 42, 54)
TEAL_D = (38, 120, 122)
ORANGE = (247, 145, 48)
ORANGE_D = (214, 102, 30)
CREAM = (255, 243, 214)
PINK = (255, 138, 168)
PURPLE = (139, 92, 246)
RED = (232, 57, 62)
YELLOW = (255, 201, 60)
BLUE = (72, 164, 235)
WHITE = (255, 255, 255)


def background():
    top = (116, 205, 198)
    bottom = (214, 243, 226)
    for yy in range(N):
        t = yy / N
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        fill_span(yy, 0, N, c)
    # Soft wall dots, kept subtle so the silhouettes stay clean.
    for cx, cy, r in ((90, 110, 16), (250, 70, 11), (470, 120, 14),
                      (650, 80, 10), (940, 130, 15), (120, 300, 10),
                      (600, 250, 9), (960, 300, 11)):
        circle(cx, cy, r, WHITE, 70)
    # Morning sun, top right, behind the clock's panic.
    circle(918, 108, 62, (255, 224, 130))
    circle(918, 108, 48, (255, 238, 168))
    for ang in range(0, 360, 45):
        t = math.radians(ang)
        line(918 + 76 * math.cos(t), 108 + 76 * math.sin(t),
             918 + 98 * math.cos(t), 108 + 98 * math.sin(t), 10,
             (255, 214, 110))


def bed():
    # Headboard and mattress.
    rounded_rect(48, 372, 560, 330, 46, (176, 116, 82))
    rounded_rect(70, 394, 516, 286, 36, (196, 138, 98))
    ellipse(512, 946, 470, 42, TEAL_D, 90)
    rounded_rect(36, 692, 952, 238, 52, (255, 250, 238))
    rounded_rect(36, 692, 952, 66, 33, WHITE)
    # Blanket across the foot of the bed.
    poly([(36, 812), (988, 812), (988, 878), (940, 930), (84, 930),
          (36, 878)], (84, 156, 214))
    for x in range(110, 960, 118):
        arc(x, 812, 52, 30, 0, 180, 13, (120, 190, 238))
    rect(36, 884, 952, 16, (62, 128, 190))
    # Big pillow the cat is melting into.
    ellipse(348, 612, 318, 128, (255, 226, 232))
    ellipse(348, 592, 300, 112, (255, 240, 244))
    ellipse(112, 596, 58, 74, (255, 226, 232))
    ellipse(584, 596, 58, 74, (255, 226, 232))


def cat():
    # Tail curling out from under the blanket, tip flicking with contentment.
    bezier((610, 760), (730, 800), (760, 690), (690, 640), 54, ORANGE)
    bezier((610, 760), (730, 800), (760, 690), (690, 640), 54, ORANGE)
    for x, y in ((706, 742), (728, 696), (712, 656)):
        line(x - 18, y - 8, x + 18, y + 8, 13, ORANGE_D)
    # Huge blissful body sunk into the pillow.
    ellipse(408, 648, 322, 196, ORANGE)
    ellipse(408, 700, 238, 128, (255, 196, 110))
    for x in (250, 330, 490, 565):
        arc(x, 540, 34, 58, 200, 340, 15, ORANGE_D)
    # Ears.
    poly([(218, 392), (252, 238), (356, 330)], ORANGE)
    poly([(452, 330), (556, 238), (590, 392)], ORANGE)
    poly([(252, 356), (272, 282), (326, 330)], PINK)
    poly([(482, 330), (536, 282), (556, 356)], PINK)
    # Head.
    circle(404, 478, 196, ORANGE)
    ellipse(404, 548, 118, 82, (255, 214, 150))
    for x in (338, 404, 470):
        line(x, 306, x, 352, 15, ORANGE_D)
    # Earmuff band and pads: the cat has come prepared.
    arc(404, 478, 204, 204, 196, 344, 26, PURPLE)
    ellipse(204, 500, 40, 66, PURPLE)
    ellipse(604, 500, 40, 66, PURPLE)
    ellipse(204, 500, 22, 44, PINK)
    ellipse(604, 500, 22, 44, PINK)
    # One paw pressed smugly over the near earmuff.
    ellipse(626, 592, 58, 44, ORANGE)
    for dx in (-26, 0, 26):
        line(626 + dx, 564, 626 + dx, 588, 8, ORANGE_D)
    # Tightly shut, deeply satisfied eyes.
    arc(318, 486, 46, 34, 185, 355, 15, INK)
    arc(490, 486, 46, 34, 185, 355, 15, INK)
    # Blush, nose, and a smug little smile.
    ellipse(282, 552, 40, 22, PINK, 150)
    ellipse(526, 552, 40, 22, PINK, 150)
    poly([(386, 532), (422, 532), (404, 556)], (238, 92, 120))
    arc(404, 548, 44, 36, 25, 155, 11, INK)
    # Whiskers, perfectly relaxed.
    for x1, y1, x2, y2 in ((300, 540, 196, 522), (302, 566, 204, 578),
                           (508, 540, 612, 522), (506, 566, 604, 578)):
        line(x1, y1, x2, y2, 7, (255, 236, 205))
    # Front paw draped over the blanket edge.
    ellipse(300, 792, 86, 46, ORANGE)
    for dx in (-38, 0, 38):
        line(300 + dx, 766, 300 + dx, 792, 9, ORANGE_D)
    # Calm sparkles and sleep bubbles drifting up, unbothered.
    star(128, 210, 30, (255, 224, 130))
    star(664, 196, 22, (255, 224, 130))
    star(96, 420, 20, (255, 240, 190))
    for cx, cy, r in ((238, 300, 26), (196, 238, 36), (150, 162, 48)):
        circle(cx, cy, r, (196, 232, 255), 120)
        circle(cx - r // 3, cy - r // 3, max(5, r // 4), WHITE, 190)


def clock():
    cx, cy = 816, 548
    # Shadow on the mattress: it is jumping, feet off the bed.
    ellipse(cx, 806, 138, 26, TEAL_D, 110)
    # Flailing arms first, behind the body.
    line(cx - 104, cy + 30, 700, 500, 17, INK)
    polyline([(cx + 104, cy - 10), (958, 470), (946, 356)], 17, INK)
    circle(700, 500, 17, INK)
    circle(946, 356, 17, INK)
    # Cymbal in the raised hand, clear of the bell.
    ellipse(946, 330, 58, 20, YELLOW)
    ellipse(946, 322, 58, 18, (255, 222, 110))
    circle(946, 314, 13, (214, 156, 40))
    arc(946, 330, 76, 34, 200, 340, 9, (214, 156, 40))
    # Kicking legs, bent mid-jump, shoes off the mattress.
    polyline([(cx - 58, cy + 118), (716, 700), (742, 742)], 18, INK)
    polyline([(cx + 58, cy + 118), (902, 692), (880, 736)], 18, INK)
    ellipse(728, 756, 40, 20, RED)
    ellipse(866, 750, 40, 20, RED)
    # Bells, hammer, and their vibration arcs.
    line(cx - 78, cy - 104, cx - 104, cy - 148, 14, INK)
    line(cx + 78, cy - 104, cx + 104, cy - 148, 14, INK)
    ellipse(cx - 112, cy - 156, 66, 44, RED)
    ellipse(cx + 112, cy - 156, 66, 44, RED)
    ellipse(cx - 132, cy - 170, 30, 16, (255, 130, 130))
    ellipse(cx + 92, cy - 170, 30, 16, (255, 130, 130))
    line(cx, cy - 126, cx, cy - 176, 13, INK)
    circle(cx, cy - 186, 20, YELLOW)
    for r in (86, 112):
        arc(cx - 112, cy - 156, r, r * 0.72, 150, 235, 10, RED)
        arc(cx + 112, cy - 156, r, r * 0.72, -55, 30, 10, RED)
    # Body and face: tick marks only, never numerals.
    circle(cx, cy, 136, RED)
    circle(cx, cy, 118, (255, 214, 120))
    circle(cx, cy, 106, CREAM)
    for i in range(12):
        t = math.radians(i * 30 - 90)
        r1 = 84 if i % 3 == 0 else 90
        line(cx + r1 * math.cos(t), cy + r1 * math.sin(t),
             cx + 99 * math.cos(t), cy + 99 * math.sin(t),
             9 if i % 3 == 0 else 6, INK)
    # Hands pointing straight up: it is time, it is SO time.
    line(cx, cy - 18, cx, cy - 78, 13, INK)
    line(cx, cy - 18, cx + 44, cy - 58, 10, INK)
    circle(cx, cy - 18, 11, RED)
    # Squeezed-shut screaming eyes.
    polyline([(cx - 66, cy - 34), (cx - 38, cy - 18), (cx - 66, cy - 2)],
             12, INK)
    polyline([(cx + 66, cy - 34), (cx + 38, cy - 18), (cx + 66, cy - 2)],
             12, INK)
    # Flushed cheeks and a huge open shouting mouth.
    ellipse(cx - 72, cy + 34, 24, 15, PINK, 170)
    ellipse(cx + 72, cy + 34, 24, 15, PINK, 170)
    ellipse(cx, cy + 52, 44, 54, (122, 30, 44))
    ellipse(cx, cy + 82, 30, 22, (255, 110, 140))
    rect(cx - 30, cy + 2, 60, 16, WHITE)
    # Megaphone in the other hand, aimed at the cat.
    poly([(706, 486), (612, 428), (612, 552), (706, 522)], BLUE)
    ellipse(612, 490, 20, 62, (44, 116, 196))
    ellipse(612, 490, 11, 44, (24, 70, 140))
    rect(700, 492, 26, 34, (44, 116, 196))
    # Sound waves bouncing off the earmuff.
    for r in (30, 54, 78):
        arc(612, 490, r, r, 140, 220, 11, BLUE)
    # Sweat flying everywhere.
    for x, y, r in ((664, 330, 17), (724, 268, 14), (906, 262, 15),
                    (972, 452, 16), (648, 612, 14), (966, 612, 13)):
        drop(x, y, r, (120, 205, 255))
    # Motion ticks around the whole frantic body.
    for x1, y1, x2, y2 in ((652, 392, 620, 362), (980, 392, 1010, 362),
                           (640, 690, 606, 714), (986, 690, 1018, 714)):
        line(x1, y1, x2, y2, 11, RED)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * N * 3
        r1 = (2 * y + 1) * N * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4]
                          + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5]
                          + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    background()
    bed()
    cat()
    clock()
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    write_png(out, downsample())


if __name__ == "__main__":
    main()
