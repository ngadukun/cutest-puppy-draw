#!/usr/bin/env python3
"""Draw the Cutest Puppy.

A pure-stdlib program that paints an original scene -- a fluffy golden
puppy peeking over a soft pink blanket, with a red ball and a butterfly --
and writes it as an 800x600 PNG.  No third-party libraries, no network,
no files read: every pixel is computed from the drawing code below.

Run:  python3 main.py
Out:  puppy.png in $MAKEFUN_OUTPUT_DIR (or next to this script).
"""

import math
import os
import struct
import sys
import zlib

WIDTH = 800
HEIGHT = 600
OUT_NAME = "puppy.png"


# ---------------------------------------------------------------- PNG output

def _png_chunk(kind, data):
    chunk = struct.pack(">I", len(data)) + kind + data
    chunk += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return chunk


def write_png(path, width, height, rgb):
    """Encode a flat RGB bytearray as a PNG file (filter 0 scanlines)."""
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    blob = b"\x89PNG\r\n\x1a\n"
    blob += _png_chunk(b"IHDR", ihdr)
    blob += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    blob += _png_chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(blob)


# ------------------------------------------------------------------ canvas

def clamp01(v):
    if v < 0.0:
        return 0.0
    if v > 1.0:
        return 1.0
    return v


class Canvas:
    """A small RGB canvas with soft-edged (anti-aliased) shapes."""

    def __init__(self, width, height, top, bottom):
        self.w = width
        self.h = height
        self.px = bytearray(width * height * 3)
        for y in range(height):
            t = y / max(1, height - 1)
            r = top[0] + (bottom[0] - top[0]) * t
            g = top[1] + (bottom[1] - top[1]) * t
            b = top[2] + (bottom[2] - top[2]) * t
            base = y * width * 3
            for x in range(width):
                i = base + x * 3
                self.px[i] = int(r)
                self.px[i + 1] = int(g)
                self.px[i + 2] = int(b)

    def blend(self, x, y, color, alpha):
        if alpha <= 0.0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        if alpha > 1.0:
            alpha = 1.0
        i = (y * self.w + x) * 3
        self.px[i] = int(self.px[i] * (1.0 - alpha) + color[0] * alpha)
        self.px[i + 1] = int(self.px[i + 1] * (1.0 - alpha) + color[1] * alpha)
        self.px[i + 2] = int(self.px[i + 2] * (1.0 - alpha) + color[2] * alpha)

    def disc(self, cx, cy, r, color, alpha=1.0):
        """Filled circle with a one-pixel soft edge."""
        x0 = max(0, int(cx - r - 2))
        x1 = min(self.w - 1, int(cx + r + 2))
        y0 = max(0, int(cy - r - 2))
        y1 = min(self.h - 1, int(cy + r + 2))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy) - r
                self.blend(x, y, color, alpha * clamp01(0.5 - d))

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, angle=0.0):
        """Filled ellipse, optionally rotated by angle (radians)."""
        ca = math.cos(angle)
        sa = math.sin(angle)
        ext = max(rx, ry) + 2
        x0 = max(0, int(cx - ext))
        x1 = min(self.w - 1, int(cx + ext))
        y0 = max(0, int(cy - ext))
        y1 = min(self.h - 1, int(cy + ext))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                dx = x + 0.5 - cx
                dy = y + 0.5 - cy
                px = dx * ca + dy * sa
                py = -dx * sa + dy * ca
                d = math.sqrt((px / rx) ** 2 + (py / ry) ** 2) - 1.0
                edge = min(rx, ry)
                self.blend(x, y, color, alpha * clamp01(0.5 - d * edge))

    def rrect(self, x, y, w, h, r, color, alpha=1.0):
        """Filled rounded rectangle with a soft edge."""
        x0 = max(0, int(x - 2))
        x1 = min(self.w - 1, int(x + w + 2))
        y0 = max(0, int(y - 2))
        y1 = min(self.h - 1, int(y + h + 2))
        for yy in range(y0, y1 + 1):
            for xx in range(x0, x1 + 1):
                qx = min(max(xx + 0.5, x + r), x + w - r) - (xx + 0.5)
                qy = min(max(yy + 0.5, y + r), y + h - r) - (yy + 0.5)
                d = math.hypot(qx, qy) - r
                self.blend(xx, yy, color, alpha * clamp01(0.5 - d))

    def poly(self, points, color, alpha=1.0):
        """Filled polygon (scanline fill)."""
        ys = [p[1] for p in points]
        y0 = max(0, int(min(ys)))
        y1 = min(self.h - 1, int(max(ys)) + 1)
        n = len(points)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = points[i]
                x2, y2p = points[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    xs.append(x1 + (yc - y1p) * (x2 - x1) / (y2p - y1p))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                for x in range(max(0, int(xs[k])), min(self.w - 1, int(xs[k + 1])) + 1):
                    self.blend(x, y, color, alpha)

    def line(self, x0, y0, x1, y1, width, color, alpha=1.0):
        """Thick line drawn as a chain of soft discs."""
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for s in range(steps + 1):
            t = s / steps
            self.disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                      width / 2.0, color, alpha)

    def arc(self, cx, cy, r, a0, a1, width, color, alpha=1.0):
        """Thick arc (angles in radians)."""
        steps = int(abs(a1 - a0) * r) + 4
        for s in range(steps + 1):
            a = a0 + (a1 - a0) * s / steps
            self.disc(cx + r * math.cos(a), cy + r * math.sin(a),
                      width / 2.0, color, alpha)

    def heart(self, cx, cy, s, color, alpha=1.0):
        """A little heart of overall size s."""
        self.disc(cx - s * 0.32, cy - s * 0.18, s * 0.36, color, alpha)
        self.disc(cx + s * 0.32, cy - s * 0.18, s * 0.36, color, alpha)
        self.poly([(cx - s * 0.62, cy - s * 0.05),
                   (cx + s * 0.62, cy - s * 0.05),
                   (cx, cy + s * 0.72)], color, alpha)

    def sparkle(self, cx, cy, s, color, alpha=1.0):
        """A four-point star sparkle."""
        self.poly([(cx, cy - s), (cx + s * 0.28, cy - s * 0.28),
                   (cx + s, cy), (cx + s * 0.28, cy + s * 0.28),
                   (cx, cy + s), (cx - s * 0.28, cy + s * 0.28),
                   (cx - s, cy), (cx - s * 0.28, cy - s * 0.28)],
                  color, alpha)

    def pawprint(self, cx, cy, s, color, alpha=0.85):
        """A small paw print: one pad and three toes."""
        self.ellipse(cx, cy + s * 0.28, s * 0.52, s * 0.38, color, alpha)
        self.disc(cx - s * 0.5, cy - s * 0.28, s * 0.2, color, alpha)
        self.disc(cx, cy - s * 0.42, s * 0.2, color, alpha)
        self.disc(cx + s * 0.5, cy - s * 0.28, s * 0.2, color, alpha)


# ------------------------------------------------------------------- palette

CREAM_TOP = (255, 248, 236)
CREAM_BOTTOM = (255, 228, 188)
SUN = (255, 214, 120)
FLOOR = (233, 180, 126)
FLOOR_LINE = (205, 148, 90)
RUG = (246, 217, 176)
BLANKET = (255, 194, 212)
BLANKET_DARK = (244, 164, 190)
BLANKET_DOT = (255, 255, 255)
FUR = (246, 197, 115)
FUR_DARK = (217, 154, 74)
FUR_LIGHT = (255, 227, 179)
BROWN = (74, 44, 31)
PINK = (255, 143, 163)
BLUSH = (255, 150, 170)
RED = (232, 74, 74)
WHITE = (255, 255, 255)
LILAC = (179, 136, 235)
LILAC_LIGHT = (225, 190, 231)


# --------------------------------------------------------------------- scene

def draw_sunshine(cv):
    # A soft morning sun in the top-left corner and gentle light rays.
    cv.disc(105, 82, 150, SUN, 0.16)
    cv.disc(105, 82, 105, SUN, 0.22)
    cv.disc(105, 82, 68, SUN, 0.35)
    cv.disc(105, 82, 44, (255, 232, 160), 0.95)
    for tip_x, tip_y in ((330, 8), (430, 30), (255, 130), (60, 300)):
        cv.poly([(105, 82), (tip_x, tip_y), (tip_x + 26, tip_y + 10)],
                WHITE, 0.10)


def draw_floor(cv):
    cv.rrect(0, 468, 800, 132, 0, FLOOR)
    for y in (516, 566):
        cv.line(0, y, 800, y, 3, FLOOR_LINE, 0.55)
    for x in (180, 420, 660):
        cv.line(x, 468, x - 26, 600, 3, FLOOR_LINE, 0.4)
    cv.ellipse(400, 548, 305, 44, RUG, 0.95)
    cv.ellipse(400, 548, 272, 34, (250, 226, 190), 0.9)
    cv.pawprint(628, 540, 17, (201, 138, 75), 0.8)
    cv.pawprint(690, 566, 14, (201, 138, 75), 0.7)


def draw_butterfly(cv):
    cx, cy = 648, 138
    cv.ellipse(cx - 26, cy - 14, 26, 17, LILAC, 0.95, angle=-0.5)
    cv.ellipse(cx + 26, cy - 14, 26, 17, LILAC, 0.95, angle=0.5)
    cv.ellipse(cx - 20, cy + 16, 17, 12, LILAC_LIGHT, 0.95, angle=0.5)
    cv.ellipse(cx + 20, cy + 16, 17, 12, LILAC_LIGHT, 0.95, angle=-0.5)
    cv.disc(cx - 26, cy - 14, 6, WHITE, 0.8)
    cv.disc(cx + 26, cy - 14, 6, WHITE, 0.8)
    cv.ellipse(cx, cy, 5, 15, BROWN, 0.95)
    cv.arc(cx - 2, cy - 16, 12, math.pi * 1.05, math.pi * 1.5, 2.5, BROWN, 0.9)
    cv.arc(cx + 2, cy - 16, 12, math.pi * 1.5, math.pi * 1.95, 2.5, BROWN, 0.9)
    cv.disc(cx - 13, cy - 26, 2.5, BROWN, 0.9)
    cv.disc(cx + 13, cy - 26, 2.5, BROWN, 0.9)


def draw_ball(cv):
    cx, cy, r = 118, 486, 52
    cv.disc(cx, cy, r, RED)
    cv.disc(cx - 2, cy + 4, r - 12, (240, 96, 96))
    cv.arc(cx, cy, r - 14, math.pi * 1.15, math.pi * 1.85, 9, WHITE, 0.85)
    cv.disc(cx - 18, cy - 20, 11, WHITE, 0.85)
    cv.disc(cx - 18, cy - 20, 5, (255, 255, 255), 0.9)


def draw_blanket(cv):
    # A soft pink blanket draped across the bottom, scalloped top edge.
    cv.rrect(0, 400, 800, 200, 0, BLANKET)
    for x in range(10, 800, 46):
        cv.disc(x, 402, 27, BLANKET)
    cv.rrect(0, 400, 800, 16, 0, BLANKET_DARK, 0.35)
    for x, y, r in ((80, 500, 9), (210, 545, 11), (330, 505, 8),
                    (560, 540, 10), (690, 495, 9), (740, 555, 8),
                    (150, 565, 7), (470, 500, 7)):
        cv.disc(x, y, r, BLANKET_DOT, 0.75)
    cv.line(40, 470, 760, 470, 3, BLANKET_DARK, 0.25)


def draw_puppy(cv):
    # Floppy ears first so the head overlaps them.
    cv.ellipse(266, 288, 46, 96, FUR_DARK, 1.0, angle=0.42)
    cv.ellipse(534, 288, 46, 96, FUR_DARK, 1.0, angle=-0.42)
    cv.ellipse(272, 296, 28, 66, (190, 128, 58), 1.0, angle=0.42)
    cv.ellipse(528, 296, 28, 66, (190, 128, 58), 1.0, angle=-0.42)
    # Big fluffy head.
    cv.ellipse(400, 306, 152, 120, FUR)
    # Tuft of fur on top and cheek fluff.
    cv.disc(362, 196, 26, FUR)
    cv.disc(400, 186, 28, FUR)
    cv.disc(438, 196, 26, FUR)
    cv.disc(258, 352, 22, FUR_LIGHT)
    cv.disc(542, 352, 22, FUR_LIGHT)
    # Forehead patch: a lighter heart-shaped patch between the ears.
    cv.disc(400, 218, 34, FUR_LIGHT)
    cv.disc(382, 226, 22, FUR_LIGHT)
    cv.disc(418, 226, 22, FUR_LIGHT)
    # Eyes: big, round, sparkling.
    for ex in (332, 468):
        cv.disc(ex, 292, 35, WHITE)
        cv.disc(ex, 294, 21, BROWN)
        cv.disc(ex, 296, 11, (20, 12, 10))
        cv.disc(ex - 7, 285, 7, WHITE)
        cv.disc(ex + 8, 302, 3.5, WHITE)
        # Three little lashes above each eye.
        for dx, tilt in ((-16, -0.5), (0, 0.0), (16, 0.5)):
            cv.line(ex + dx, 258, ex + dx + tilt * 14, 246, 3, BROWN, 0.9)
    # Rosy cheeks.
    cv.disc(288, 348, 19, BLUSH, 0.55)
    cv.disc(512, 348, 19, BLUSH, 0.55)
    # Muzzle, nose and smile.
    cv.ellipse(400, 362, 80, 54, FUR_LIGHT)
    cv.disc(400, 338, 15, BROWN)
    cv.disc(385, 334, 10, BROWN)
    cv.disc(415, 334, 10, BROWN)
    cv.poly([(386, 342), (414, 342), (400, 356)], BROWN)
    cv.disc(392, 334, 4, WHITE, 0.85)
    cv.arc(378, 356, 20, math.pi * 0.1, math.pi * 0.85, 4, BROWN, 0.95)
    cv.arc(422, 356, 20, math.pi * 0.15, math.pi * 0.9, 4, BROWN, 0.95)
    # Happy little tongue peeking out.
    cv.ellipse(400, 388, 21, 24, PINK)
    cv.line(400, 372, 400, 404, 3, (214, 92, 122), 0.8)
    # Paws resting on the blanket edge.
    for px in (296, 504):
        cv.ellipse(px, 420, 54, 27, FUR_LIGHT)
        for dx in (-20, 0, 20):
            cv.line(px + dx, 402, px + dx, 424, 3, (214, 164, 110), 0.8)


def draw_hearts_and_sparkles(cv):
    cv.heart(168, 150, 26, PINK, 0.9)
    cv.heart(612, 300, 18, PINK, 0.75)
    cv.heart(210, 240, 14, (255, 178, 196), 0.8)
    cv.sparkle(560, 120, 12, (255, 220, 130), 0.95)
    cv.sparkle(250, 130, 9, (255, 220, 130), 0.9)
    cv.sparkle(600, 210, 8, WHITE, 0.9)
    cv.sparkle(180, 330, 8, WHITE, 0.85)


def draw():
    cv = Canvas(WIDTH, HEIGHT, CREAM_TOP, CREAM_BOTTOM)
    draw_sunshine(cv)
    draw_floor(cv)
    draw_butterfly(cv)
    draw_ball(cv)
    draw_blanket(cv)
    draw_puppy(cv)
    draw_hearts_and_sparkles(cv)
    return cv


def output_path():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        return os.path.join(out_dir, OUT_NAME)
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, OUT_NAME)


def main():
    cv = draw()
    path = output_path()
    write_png(path, WIDTH, HEIGHT, cv.px)
    print("wrote %s (%dx%d)" % (path, WIDTH, HEIGHT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
