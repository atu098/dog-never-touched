#!/usr/bin/env python3
"""One image: a golden retriever pretending it never touched the sofa cushion.

Pure-standard-library rasteriser: shapes are drawn into a 2x supersampled
RGB buffer, box-downsampled to 1024x1024 and written as a PNG with zlib.
No PIL, no image model, no external assets.
"""
# Draft notes (this entry only):
# 1. The joke must read in one second: proud dog centre frame, ruined
#    cushion right beside it, fluff absolutely everywhere else.
# 2. Golden fur against a teal sofa gives the strongest silhouette split,
#    so the dog stays readable even at thumbnail size in a pair vote.
# 3. Innocence is acted, not labelled: eyes slid up-left away from the
#    wreckage, brows raised high, lips puckered in a casual whistle.
# 4. A tilted halo sells "angel, obviously" without any caption text;
#    the tilt is the tell that the halo is not quite earned.
# 5. One fluff ball perched on the head and one on the nose are the
#    evidence the dog is ignoring; keep them small but unmissable.
# 6. The right cushion is the crime scene: jagged torn hole, fabric flap
#    peeled back, stuffing bursting out in a frozen explosion.
# 7. The left cushion stays mostly intact so the damage reads as one
#    specific event, not a generally shabby sofa.
# 8. Fluff piles in both foreground corners frame the dog and push the
#    mess toward the viewer; airborne puffs fill the wall space.
# 9. Front paws placed neatly together and chest out = proud posture,
#    the opposite of a dog caught mid-shred.
# 10. Tail plume curls up on the left with wag lines: unbothered energy.
# 11. Crooked picture frame on the wall is a quiet second casualty.
# 12. Warm cream wall and wooden floor keep the palette cosy-editorial;
#     the red rug anchors the bottom edge under the sofa.
# 13. Dark-brown underlay shapes give every key form a cartoon outline
#     without needing a stroke primitive.
# 14. 2x supersampling then box downsample keeps ellipse edges smooth
#     while the flat colour fields still compress far under 1 MiB.
# 15. Scanline fills (analytic ellipse spans, polygon edge crossings)
#     keep pure-Python rendering to a couple of seconds per run.
# 16. Deterministic layout, no randomness: both grader runs must produce
#     the identical file, so every puff position is hand-placed.
# 17. No text anywhere in the picture; the brief wants the pose and the
#     wreckage to carry the story on their own.

import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor
SW, SH = W * SS, H * SS

# palette
INK = (122, 74, 32)         # warm brown outline
WALL_TOP = (250, 231, 199)
WALL_BOT = (243, 205, 160)
FLOOR = (176, 122, 74)
FLOOR_DK = (150, 100, 58)
RUG = (198, 91, 78)
RUG_DK = (170, 70, 60)
SOFA = (46, 127, 134)
SOFA_LT = (64, 150, 156)
SOFA_DK = (33, 99, 106)
SOFA_INK = (24, 74, 80)
FUR = (232, 169, 78)
FUR_LT = (240, 180, 92)
FUR_DK = (196, 127, 53)
CREAM = (255, 232, 196)
FLUFF = (255, 250, 240)
FLUFF_SH = (226, 214, 196)
NOSE = (62, 42, 38)
PINK = (244, 164, 150)
GOLD = (250, 197, 66)
WHITE = (255, 255, 255)


class Canvas:
    def __init__(self):
        self.buf = bytearray(SW * SH * 3)
        self.ox = self.oy = 0   # group translation, in supersampled px

    def span(self, y, x0, x1, c):
        """Fill one supersampled scanline span, clipped."""
        y += self.oy
        x0 += self.ox
        x1 += self.ox
        if y < 0 or y >= SH:
            return
        x0 = max(0, x0)
        x1 = min(SW, x1)
        if x1 <= x0:
            return
        i = (y * SW + x0) * 3
        self.buf[i:i + (x1 - x0) * 3] = bytes(c) * (x1 - x0)

    def rect(self, x, y, w, h, c):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, int(x * SS), int((x + w) * SS), c)

    def rrect(self, x, y, w, h, r, c):
        for yy in range(int(y * SS), int((y + h) * SS)):
            fy = yy / SS
            inset = 0.0
            if fy < y + r:
                d = (y + r) - fy
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            elif fy > y + h - r:
                d = fy - (y + h - r)
                inset = r - math.sqrt(max(0.0, r * r - d * d))
            self.span(yy, int((x + inset) * SS), int((x + w - inset) * SS), c)

    def ellipse(self, cx, cy, rx, ry, c, rot=0.0):
        if rot == 0.0:
            for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
                fy = yy / SS
                t = (fy - cy) / ry
                if abs(t) >= 1.0:
                    continue
                dx = rx * math.sqrt(1.0 - t * t)
                self.span(yy, int((cx - dx) * SS), int((cx + dx) * SS), c)
            return
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        ext = math.sqrt(rx * rx + ry * ry)
        for yy in range(int((cy - ext) * SS), int((cy + ext) * SS) + 1):
            fy = yy / SS
            for xx in range(int((cx - ext) * SS), int((cx + ext) * SS) + 1):
                fx = xx / SS
                dx, dy = fx - cx, fy - cy
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                if u * u + v * v <= 1.0:
                    self.span(yy, xx, xx + 1, c)

    def ring(self, cx, cy, rx, ry, thick, c, rot=0.0):
        """Ellipse outline band (the halo)."""
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        ext = math.sqrt(rx * rx + ry * ry) + thick
        for yy in range(int((cy - ext) * SS), int((cy + ext) * SS) + 1):
            fy = yy / SS
            for xx in range(int((cx - ext) * SS), int((cx + ext) * SS) + 1):
                fx = xx / SS
                dx, dy = fx - cx, fy - cy
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                q = u * u + v * v
                inner = 1.0 - thick / min(rx, ry)
                if inner * inner <= q <= 1.0:
                    self.span(yy, xx, xx + 1, c)

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            fy = yy / SS
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), c)

    def line(self, x1, y1, x2, y2, w, c):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         w / 2, w / 2, c)

    def arc(self, cx, cy, rx, ry, a0, a1, w, c):
        steps = max(8, int(abs(a1 - a0) / 4))
        px = py = None
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
            if px is not None:
                self.line(px, py, x, y, w, c)
            px, py = x, y

    def puff(self, cx, cy, r):
        """One ball of cushion stuffing: shadowed cluster of lobes."""
        for dx, dy, rr in ((0, r * 0.22, r * 0.92),):
            self.ellipse(cx + dx, cy + dy, rr, rr * 0.8, FLUFF_SH)
        for dx, dy, rr in ((-0.45, 0.1, 0.62), (0.45, 0.1, 0.62),
                           (0, -0.32, 0.72), (-0.15, 0.28, 0.6),
                           (0.3, 0.3, 0.55)):
            self.ellipse(cx + dx * r, cy + dy * r, rr * r, rr * r * 0.85,
                         FLUFF)

    def sparkle(self, cx, cy, r, c=GOLD):
        self.poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                   (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                   (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                   (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], c)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def scene(cv):
    # ---- room -------------------------------------------------------
    for y in range(0, 712, 4):
        cv.rect(0, y, W, 4, lerp(WALL_TOP, WALL_BOT, y / 712))
    cv.rect(0, 712, W, H - 712, FLOOR)
    for i, y in enumerate(range(748, H, 52)):
        cv.rect(0, y, W, 5, FLOOR_DK)
    for x in range(90, W, 210):
        cv.rect(x, 712, 5, H - 712, FLOOR_DK)
    cv.ellipse(512, 930, 470, 105, RUG_DK)
    cv.ellipse(512, 924, 440, 92, RUG)
    cv.ellipse(512, 924, 372, 68, RUG_DK)
    cv.ellipse(512, 924, 345, 58, RUG)

    # crooked picture frame, a quiet second casualty
    cv.poly([(96, 128), (268, 104), (282, 252), (110, 276)], INK)
    cv.poly([(112, 142), (254, 122), (266, 240), (124, 260)], CREAM)
    cv.ellipse(196, 176, 30, 30, GOLD)
    cv.poly([(124, 258), (176, 204), (214, 238), (238, 214), (264, 240)],
            (120, 170, 110))
    # wall clock, also slightly askew
    cv.ellipse(856, 178, 62, 62, INK)
    cv.ellipse(856, 178, 54, 54, WHITE)
    cv.line(856, 178, 856, 142, 7, NOSE)
    cv.line(856, 178, 884, 192, 7, NOSE)
    cv.ellipse(856, 178, 7, 7, NOSE)

    # ---- sofa -------------------------------------------------------
    cv.ellipse(512, 830, 430, 30, (146, 96, 56))          # floor shadow
    cv.rrect(96, 352, 832, 372, 70, SOFA_INK)             # back outline
    cv.rrect(104, 360, 816, 356, 64, SOFA)
    cv.rrect(140, 392, 330, 250, 46, SOFA_LT)             # back cushions
    cv.rrect(554, 392, 330, 250, 46, SOFA_LT)
    cv.rrect(88, 724, 848, 96, 30, SOFA_DK)               # seat base
    for x in (150, 838):
        cv.rect(x, 812, 34, 52, INK)                      # legs
    cv.rrect(64, 500, 150, 300, 58, SOFA_INK)             # arms
    cv.rrect(810, 500, 150, 300, 58, SOFA_INK)
    cv.rrect(74, 510, 130, 282, 52, SOFA)
    cv.rrect(820, 510, 130, 282, 52, SOFA)
    cv.ellipse(139, 528, 58, 30, SOFA_LT)
    cv.ellipse(885, 528, 58, 30, SOFA_LT)
    # intact left seat cushion
    cv.rrect(196, 628, 300, 104, 34, SOFA_DK)
    cv.rrect(206, 636, 280, 88, 30, SOFA_LT)

    # ---- exploded right cushion: the crime scene --------------------
    cv.rrect(606, 616, 330, 124, 34, SOFA_INK)
    cv.rrect(616, 624, 310, 108, 30, SOFA_LT)
    hole = [(682, 664), (724, 634), (760, 660), (804, 632), (838, 664),
            (884, 646), (898, 690), (856, 706), (876, 736), (820, 728),
            (786, 752), (752, 722), (706, 742), (694, 704), (660, 700)]
    cv.poly(hole, (18, 52, 58))
    # torn fabric teeth pointing into the hole
    for tri in ([(724, 634), (748, 668), (772, 640)],
                [(838, 664), (812, 692), (850, 700)],
                [(786, 752), (778, 714), (812, 728)],
                [(694, 704), (730, 694), (706, 736)]):
        cv.poly(tri, SOFA_DK)
    cv.poly([(884, 646), (962, 588), (940, 672), (898, 690)], SOFA_DK)
    cv.poly([(884, 646), (946, 602), (928, 664), (898, 690)], SOFA)
    # claw scratches across the right back cushion: more evidence
    for dx in (0, 38, 76):
        cv.line(748 + dx, 436, 708 + dx, 540, 9, SOFA_INK)
        cv.line(756 + dx, 438, 718 + dx, 538, 4, SOFA_LT)
    # a coil spring sprung out of the hole, against the sofa back
    spring = [(776, 648), (742, 620), (788, 604), (746, 578), (792, 560),
              (756, 532)]
    for wdt, col in ((15, SOFA_INK), (9, (168, 176, 182))):
        for (x1, y1), (x2, y2) in zip(spring, spring[1:]):
            cv.line(x1, y1, x2, y2, wdt, col)
    # stuffing bursting from the rim, dark hole left visible in the middle
    for cx, cy, r in ((696, 688, 36), (852, 638, 38), (882, 714, 36),
                      (758, 734, 36), (838, 592, 34), (730, 600, 28),
                      (664, 646, 30)):
        cv.puff(cx, cy, r)

    # ---- the dog (shifted left so the wrecked cushion shows) --------
    cv.ox = -86 * SS
    # tail plume curling up on the left, wagging
    cv.ellipse(296, 632, 62, 136, INK, rot=26)
    cv.ellipse(296, 632, 54, 128, FUR_DK, rot=26)
    cv.ellipse(262, 540, 42, 78, (214, 150, 80), rot=26)
    cv.ellipse(244, 492, 30, 48, FUR, rot=26)             # paler tail tip
    for a0, a1 in ((150, 218), (138, 206)):
        cv.arc(232, 548, 70, 102, a0, a1, 10, INK)
    # haunches and body
    cv.ellipse(368, 716, 108, 104, INK)
    cv.ellipse(656, 716, 108, 104, INK)
    cv.ellipse(368, 716, 100, 96, FUR_DK)
    cv.ellipse(656, 716, 100, 96, FUR_DK)
    cv.ellipse(512, 612, 192, 208, INK)
    cv.ellipse(512, 612, 184, 200, FUR)
    cv.ellipse(512, 656, 112, 152, CREAM)                 # chest
    # zigzag chest ruff where neck meets chest
    cv.poly([(428, 540), (458, 578), (486, 544), (512, 584), (540, 544),
             (568, 578), (598, 540), (584, 512), (440, 512)], CREAM)
    # front legs, paws placed neatly together
    for cx in (452, 572):
        cv.rrect(cx - 46, 640, 92, 168, 40, INK)
        cv.rrect(cx - 39, 646, 78, 156, 34, FUR_LT)
        cv.ellipse(cx, 806, 52, 30, INK)
        cv.ellipse(cx, 804, 46, 25, CREAM)
        cv.line(cx - 16, 790, cx - 16, 812, 5, INK)
        cv.line(cx + 16, 790, cx + 16, 812, 5, INK)
    # hind paws peeking out at the sides
    for cx in (330, 694):
        cv.ellipse(cx, 818, 62, 30, INK)
        cv.ellipse(cx, 816, 56, 25, FUR_LT)
        cv.line(cx - 18, 802, cx - 18, 824, 5, INK)
        cv.line(cx + 14, 802, cx + 14, 824, 5, INK)

    # ears, long and floppy
    cv.ellipse(348, 398, 66, 138, INK, rot=14)
    cv.ellipse(676, 398, 66, 138, INK, rot=-14)
    cv.ellipse(348, 398, 58, 130, FUR_DK, rot=14)
    cv.ellipse(676, 398, 58, 130, FUR_DK, rot=-14)
    cv.ellipse(356, 420, 30, 88, (214, 150, 80), rot=14)
    cv.ellipse(668, 420, 30, 88, (214, 150, 80), rot=-14)

    # head, tilted a touch toward the intact side
    cv.ellipse(512, 352, 182, 162, INK)
    cv.ellipse(512, 352, 174, 154, FUR_LT)
    cv.ellipse(512, 282, 120, 66, FUR)                    # crown shading
    for tx in (472, 512, 552):                            # forehead tuft
        cv.ellipse(tx, 212, 26, 34, FUR_LT, rot=(tx - 512) // 3)
    cv.ellipse(404, 442, 62, 48, CREAM)                   # cheeks
    cv.ellipse(620, 442, 62, 48, CREAM)
    cv.ellipse(512, 438, 98, 68, CREAM)                   # muzzle
    cv.ellipse(384, 448, 34, 20, PINK)                    # blush
    cv.ellipse(640, 448, 34, 20, PINK)

    # eyes: wide, slid up-left, away from the wreckage
    for cx in (438, 586):
        cv.ellipse(cx, 348, 40, 46, WHITE)
        cv.ellipse(cx - 14, 332, 19, 23, NOSE)
        cv.ellipse(cx - 20, 324, 7, 9, WHITE)
        cv.arc(cx, 344, 42, 48, 195, 345, 8, INK)         # upper lid line
    # brows raised high: who, me?
    cv.arc(438, 282, 46, 26, 200, 330, 11, INK)
    cv.arc(586, 282, 46, 26, 210, 340, 11, INK)

    # nose and the casual whistle
    cv.ellipse(512, 414, 42, 30, NOSE)
    cv.ellipse(498, 404, 14, 9, (120, 96, 88))
    cv.line(512, 442, 512, 458, 6, INK)
    cv.arc(512, 450, 46, 32, 30, 100, 7, INK)             # smirk to whistle
    cv.ellipse(556, 476, 20, 16, INK)                     # puckered lips
    cv.ellipse(556, 476, 13, 10, (196, 110, 96))
    cv.ellipse(556, 476, 6, 5, (110, 58, 50))
    # one small musical note drifting clear of the cheek
    cv.ellipse(706, 424, 16, 12, SOFA_INK, rot=-18)
    cv.line(719, 420, 719, 366, 8, SOFA_INK)
    cv.poly([(719, 366), (753, 379), (753, 407), (719, 394)], SOFA_INK)

    # tilted halo
    cv.ring(516, 168, 104, 30, 17, (214, 156, 32), rot=-11)
    cv.ring(516, 164, 104, 30, 13, GOLD, rot=-11)
    cv.sparkle(392, 138, 20)
    cv.sparkle(648, 120, 15)
    cv.sparkle(668, 210, 12)

    # ---- fluff: the evidence ----------------------------------------
    cv.puff(596, 222, 34)                                 # on the head
    cv.puff(548, 398, 17)                                 # on the nose
    cv.puff(330, 300, 26)                                 # stuck to an ear
    cv.ox = 0
    airborne = [(168, 360, 30), (250, 470, 24), (120, 560, 34),
                (790, 330, 30), (884, 420, 26), (930, 300, 22),
                (712, 250, 24), (300, 210, 22), (150, 250, 20),
                (860, 560, 30), (210, 640, 26), (892, 512, 22)]
    for cx, cy, r in airborne:
        cv.puff(cx, cy, r)
    # piles on the sofa arms and spilling to the floor
    for cx, cy, r in ((140, 512, 44), (888, 500, 48), (120, 806, 62),
                      (226, 856, 74), (330, 902, 58), (700, 906, 62),
                      (812, 858, 78), (918, 800, 60), (512, 938, 52),
                      (96, 920, 54), (936, 922, 56)):
        cv.puff(cx, cy, r)
    # a torn fabric scrap on the floor, still trailing stuffing
    cv.poly([(742, 884), (828, 862), (846, 912), (766, 930)], SOFA_DK)
    cv.poly([(754, 886), (820, 868), (834, 906), (770, 920)], SOFA)
    cv.puff(800, 892, 30)


def downsample(cv):
    """Box-average the 2x buffer down to 1024x1024 RGB bytes."""
    src, out = cv.buf, bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = r0 + SW * 3
        o = y * W * 3
        for x in range(W):
            i = r0 + 6 * x
            j = r1 + 6 * x
            out[o] = (src[i] + src[i + 3] + src[j] + src[j + 3]) >> 2
            out[o + 1] = (src[i + 1] + src[i + 4] + src[j + 1] + src[j + 4]) >> 2
            out[o + 2] = (src[i + 2] + src[i + 5] + src[j + 2] + src[j + 5]) >> 2
            o += 3
    return bytes(out)


def write_png(path, rgb):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = Canvas()
    scene(cv)
    size = write_png(os.path.join(out_dir, "entry.png"), downsample(cv))
    print(f"wrote entry.png {W}x{H} {size} bytes")


if __name__ == "__main__":
    main()
