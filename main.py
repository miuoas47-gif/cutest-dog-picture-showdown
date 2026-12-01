#!/usr/bin/env python3
"""Cutest Dog Picture Showdown — entry program.

Draws one cute dog portrait (a golden retriever puppy with big sparkling
eyes, tongue out, and a red bandana) with pure Python stdlib raster drawing
and writes it as a 1024x1024 PNG to $MAKEFUN_OUTPUT_DIR/entry.png
(default /output/entry.png).

No arguments, no network, no randomness: two runs produce byte-identical
output. The PNG stays well under the gate's 1 MiB cap.
"""

import math
import os
import struct
import sys
import zlib

WIDTH = 1024
HEIGHT = 1024
OUTPUT_NAME = "entry.png"

# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 239, 210)
CREAM_BOTTOM = (255, 222, 172)
HALO_OUTER = (255, 244, 214)
HALO_MID = (255, 248, 228)
HALO_INNER = (255, 251, 238)
BOKEH = (255, 228, 178)
GRASS = (169, 207, 142)
GRASS_SHADOW = (143, 181, 115)
FUR = (233, 169, 75)
FUR_DARK = (198, 127, 46)
FUR_DEEP = (176, 100, 31)
FUR_LIGHT = (251, 227, 184)
BANDANA = (217, 79, 61)
BANDANA_DARK = (183, 58, 44)
NOSE = (74, 46, 30)
EYE = (46, 27, 16)
TONGUE = (242, 139, 160)
TONGUE_LINE = (214, 96, 122)
MOUTH = (122, 59, 46)
BLUSH = (246, 168, 160)
WHITE = (255, 255, 255)
FLOWER_WHITE = (255, 250, 240)
FLOWER_PINK = (255, 183, 197)
FLOWER_YELLOW = (255, 214, 90)


class Canvas:
    """An RGB pixel buffer with fast span-based shape fills."""

    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.pixels = bytearray(width * height * 3)

    def _clamp_span(self, y, x0, x1):
        if y < 0 or y >= self.height:
            return None
        x0 = max(0, int(math.floor(x0)))
        x1 = min(self.width - 1, int(math.ceil(x1)))
        if x1 < x0:
            return None
        return x0, x1

    def fill_span(self, y, x0, x1, color):
        span = self._clamp_span(y, x0, x1)
        if span is None:
            return
        x0, x1 = span
        row = y * self.width * 3
        start = row + x0 * 3
        count = (x1 - x0 + 1) * 3
        self.pixels[start:start + count] = bytes(color) * (x1 - x0 + 1)

    def fill_row_gradient(self, y, top, bottom):
        t = y / max(1, self.height - 1)
        color = tuple(
            round(top[i] + (bottom[i] - top[i]) * t) for i in range(3)
        )
        row = y * self.width * 3
        self.pixels[row:row + self.width * 3] = bytes(color) * self.width

    def ellipse(self, cx, cy, rx, ry, color, angle_deg=0.0):
        """Filled ellipse, optionally rotated by angle_deg degrees."""
        theta = math.radians(angle_deg)
        u = math.cos(theta)
        v = math.sin(theta)
        a2 = rx * rx
        b2 = ry * ry
        coef_a = (u * u) / a2 + (v * v) / b2
        coef_b_factor = 2.0 * u * v * (1.0 / a2 - 1.0 / b2)
        coef_c_factor = (v * v) / a2 + (u * u) / b2
        extent = max(rx, ry)
        y0 = max(0, int(math.floor(cy - extent)))
        y1 = min(self.height - 1, int(math.ceil(cy + extent)))
        for y in range(y0, y1 + 1):
            dy = y - cy
            coef_b = coef_b_factor * dy
            coef_c = coef_c_factor * dy * dy - 1.0
            disc = coef_b * coef_b - 4.0 * coef_a * coef_c
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x_left = cx + (-coef_b - root) / (2.0 * coef_a)
            x_right = cx + (-coef_b + root) / (2.0 * coef_a)
            self.fill_span(y, x_left, x_right, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def polygon(self, points, color):
        """Filled polygon via a scanline fill over its edges."""
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.height - 1, int(math.ceil(max(ys))))
        n = len(points)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, y0p = points[i]
                x1, y1p = points[(i + 1) % n]
                if (y0p <= y < y1p) or (y1p <= y < y0p):
                    if y1p == y0p:
                        continue
                    t = (y - y0p) / (y1p - y0p)
                    xs.append(x0 + t * (x1 - x0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill_span(y, xs[i], xs[i + 1], color)

    def disc(self, cx, cy, r, color):
        self.circle(cx, cy, r, color)

    def arc(self, cx, cy, r, start_deg, end_deg, color, width=6):
        """Stroke an arc (angles in degrees; 0 is +x, 90 is +y/down)."""
        steps = max(8, int(abs(end_deg - start_deg) / 2.0))
        for i in range(steps + 1):
            ang = math.radians(start_deg + (end_deg - start_deg) * i / steps)
            x = cx + r * math.cos(ang)
            y = cy + r * math.sin(ang)
            self.circle(x, y, width / 2.0, color)

    def line(self, x0, y0, x1, y1, color, width=5):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / 2.0))
        for i in range(steps + 1):
            t = i / steps
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            self.circle(x, y, width / 2.0, color)


def draw_flower(canvas, cx, cy, petal_color):
    for k in range(5):
        ang = math.radians(-90 + k * 72)
        px = cx + 11 * math.cos(ang)
        py = cy + 11 * math.sin(ang)
        canvas.circle(px, py, 7, petal_color)
    canvas.circle(cx, cy, 6, FLOWER_YELLOW)


def draw_dog(canvas):
    # --- backdrop: warm gradient, halo glow, soft bokeh dots ---
    for y in range(HEIGHT):
        canvas.fill_row_gradient(y, CREAM_TOP, CREAM_BOTTOM)
    canvas.circle(512, 470, 400, HALO_OUTER)
    canvas.circle(512, 470, 345, HALO_MID)
    canvas.circle(512, 470, 295, HALO_INNER)
    for (x, y, r) in [(150, 200, 26), (880, 180, 20), (90, 480, 16),
                      (940, 520, 22), (830, 120, 12), (200, 120, 14),
                      (120, 700, 18), (920, 720, 15)]:
        canvas.circle(x, y, r, BOKEH)

    # --- grassy hill and soft shadow ---
    canvas.ellipse(512, 1180, 720, 190, GRASS)
    canvas.ellipse(512, 1020, 320, 45, GRASS_SHADOW)

    # --- body, chest and bandana ---
    canvas.ellipse(512, 950, 340, 230, FUR)
    canvas.ellipse(512, 930, 170, 120, FUR_LIGHT)
    canvas.polygon([(372, 838), (652, 838), (512, 962)], BANDANA)
    for (x, y) in [(450, 870), (574, 870), (512, 884), (485, 912),
                   (539, 912), (512, 848)]:
        canvas.circle(x, y, 9, WHITE)
    canvas.circle(512, 838, 24, BANDANA_DARK)
    canvas.polygon([(492, 852), (512, 838), (488, 880)], BANDANA_DARK)
    canvas.polygon([(532, 852), (512, 838), (536, 880)], BANDANA_DARK)

    # --- floppy ears (behind the head) ---
    canvas.ellipse(285, 470, 95, 180, FUR_DARK, angle_deg=28)
    canvas.ellipse(739, 470, 95, 180, FUR_DARK, angle_deg=-28)
    canvas.ellipse(305, 480, 58, 135, FUR_DEEP, angle_deg=28)
    canvas.ellipse(719, 480, 58, 135, FUR_DEEP, angle_deg=-28)

    # --- head, forehead tuft and blaze ---
    canvas.ellipse(512, 480, 255, 240, FUR)
    canvas.polygon([(478, 268), (512, 222), (546, 268)], FUR_DARK)
    canvas.polygon([(500, 268), (522, 232), (540, 268)], FUR)
    canvas.ellipse(512, 400, 120, 95, FUR_LIGHT)

    # --- muzzle cheeks and blush ---
    canvas.ellipse(455, 560, 95, 70, FUR_LIGHT)
    canvas.ellipse(569, 560, 95, 70, FUR_LIGHT)
    canvas.ellipse(372, 548, 36, 20, BLUSH)
    canvas.ellipse(652, 548, 36, 20, BLUSH)

    # --- eyes with sparkle highlights and eyebrows ---
    for cx in (415, 609):
        canvas.circle(cx, 430, 44, EYE)
        canvas.circle(cx - 14, 414, 15, WHITE)
        canvas.circle(cx + 15, 446, 6, WHITE)
    canvas.arc(415, 418, 56, 200, 340, FUR_DARK, width=7)
    canvas.arc(609, 418, 56, 200, 340, FUR_DARK, width=7)

    # --- nose ---
    canvas.ellipse(512, 542, 56, 40, NOSE)
    canvas.ellipse(492, 528, 16, 10, WHITE)

    # --- smile and tongue ---
    canvas.arc(478, 580, 34, 15, 165, MOUTH, width=6)
    canvas.arc(546, 580, 34, 15, 165, MOUTH, width=6)
    canvas.ellipse(512, 648, 46, 58, TONGUE)
    canvas.line(512, 612, 512, 692, TONGUE_LINE, width=4)

    # --- whisker dots ---
    for (x, y) in [(400, 540), (412, 566), (398, 590),
                   (624, 540), (612, 566), (626, 590)]:
        canvas.circle(x, y, 3, FUR_DARK)

    # --- little flowers on the grass ---
    draw_flower(canvas, 150, 930, FLOWER_WHITE)
    draw_flower(canvas, 880, 900, FLOWER_PINK)
    draw_flower(canvas, 120, 990, FLOWER_PINK)
    draw_flower(canvas, 900, 970, FLOWER_WHITE)


def encode_png(canvas):
    """Encode the RGB buffer as a PNG (filter 0 rows, zlib level 9)."""
    raw = bytearray()
    stride = canvas.width * 3
    for y in range(canvas.height):
        raw.append(0)
        start = y * stride
        raw += canvas.pixels[start:start + stride]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", canvas.width, canvas.height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    return png


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    canvas = Canvas(WIDTH, HEIGHT)
    draw_dog(canvas)
    png = encode_png(canvas)
    try:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, OUTPUT_NAME)
        with open(path, "wb") as f:
            f.write(png)
    except OSError:
        fallback = os.path.join(os.getcwd(), "output")
        os.makedirs(fallback, exist_ok=True)
        path = os.path.join(fallback, OUTPUT_NAME)
        with open(path, "wb") as f:
            f.write(png)
    print(f"wrote {path} ({len(png)} bytes, {WIDTH}x{HEIGHT})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
