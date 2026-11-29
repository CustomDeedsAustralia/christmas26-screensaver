#!/usr/bin/env python3
"""
Christmas 2026 screensaver for the HX-C149HAX01.1 14.5-inch display (2560x720).

A midnight rooftop lounge drawn entirely with pygame primitives in a flat,
colour-blocked style: a balcony with glass doors, a mid-century armchair, a
ginger cat asleep on a chunky knit blanket, a steaming mug of hot chocolate
and a small geometric Christmas tree, all overlooking snowy city rooftops, a
towering city Christmas tree and an elevated monorail.

Animation: layered snowfall, pulsing fairy lights, light reflections drifting
across the door glass, steam curling from the mug, the cat's slow breathing,
a monorail every 30 seconds and a configurable Santa flyby.

The scene follows the system clock through a full day: pale winter daylight,
an amber dusk, dark purple evening and midnight black, while the city
windows switch on at dusk and go dark one by one as the night gets later.

Everything is painted once in daylight colours and then re-lit (multiply by
the ambient colour, add the warm light) whenever the clock moves the
lighting far enough. The per-frame cost is one opaque background blit plus
small sprites, so it stays within reach of a Raspberry Pi.
"""

from __future__ import annotations

import argparse
import datetime
import math
import os
import random
import sys
from pathlib import Path

MIN_PYTHON = (3, 9)
SCRIPT_DIR = Path(__file__).resolve().parent
ASSET_DIR = SCRIPT_DIR / "assets"

try:
    import pygame
except ImportError:
    print(
        "Missing dependency: pygame\n\n"
        "Install with:\n"
        "  pip install -r requirements.txt\n\n"
        "On Raspberry Pi OS you may also need:\n"
        "  sudo apt update\n"
        "  sudo apt install python3-venv python3-pip libsdl2-2.0-0\n",
        file=sys.stderr,
    )
    sys.exit(1)

# --- Display (physical panel: 2560 wide x 720 tall) ---
SCREEN_W = 2560
SCREEN_H = 720

# --- Santa flyby (CLI: --no-santa, --santa-interval, --santa-speed, --santa-size) ---
SANTA_ENABLED = True
SANTA_INTERVAL = (30.0, 300.0)   # seconds between flybys, picked at random in this range
SANTA_SPEED = 170.0              # px/s at full resolution
SANTA_SIZE = 1.0                 # 1.0 = a team about 420 px long
SANTA_ALTITUDE = (84, 200)       # y range of the flight path centre

# --- Monorail (CLI: --no-train, --train-interval) ---
TRAIN_ENABLED = True
TRAIN_INTERVAL = 30.0            # seconds between departures
TRAIN_SPEED = 200.0              # px/s at full resolution

# --- Other timing ---
ANIM_SPEED = 1.0                 # CLI: --speed
CAT_BREATH_SECONDS = 4.8
CAT_BREATH_AMOUNT = 0.055        # how far the cat's back rises (fraction of its height)
CAT_TWITCH_INTERVAL = (18.0, 70.0)
RELIGHT_THRESHOLD = 3            # colour steps the lighting must move before a re-light
CLOCK_TICK = 0.25                # seconds between clock / window checks

# --- Scene layout (full-resolution pixels; scaled by --render-scale) ---
WALL_W = 430                     # apartment wall and glass doors fill x < WALL_W
FLOOR_Y = 606                    # top of the balcony floor
RAIL_Y = 430                     # top of the railing handrail
RAIL_POST_PITCH = 213
HORIZON_Y = 540                  # the sky gradient ends here (behind the city)
CITY_Y0 = 130                    # vertical band that holds the baked city layers
CITY_Y1 = FLOOR_Y + 4
TRACK_Y = 372                    # top of the monorail deck
FURNITURE_FLOOR_Y = 668          # where chair, table and tree stand
CHAIR_X = 660
TABLE_X = 930
MINI_TREE_X = 1068
CITY_TREE_X = 1830
CITY_TREE_TOP = 150
CITY_TREE_BASE = 452
CITY_TREE_HALF_W = 104
DOOR_PANES = ((60, 108, 150, 486), (226, 108, 150, 486))   # x, y, w, h
SCONCE_POS = (411, 190)
BULB_SPAN = 190                  # distance between fairy-light hanging points
BULB_SAG = 24

# --- Lighting keyframes: hour, sky top, sky middle, sky horizon, ambient, night ---
# "ambient" multiplies every daylight-coloured surface; "night" (0..1) drives
# stars, lamps and how strongly the warm lights show.
SKY_KEYS = (
    (0.0, (4, 5, 12), (9, 10, 24), (20, 20, 44), (68, 74, 126), 1.0),
    (5.5, (4, 5, 12), (10, 11, 26), (24, 22, 48), (68, 74, 126), 1.0),
    (6.6, (22, 28, 66), (64, 56, 104), (150, 96, 112), (98, 94, 140), 0.78),
    (7.6, (86, 118, 172), (176, 170, 196), (244, 190, 156), (192, 178, 188), 0.3),
    (9.0, (132, 160, 196), (178, 196, 216), (220, 228, 236), (236, 240, 248), 0.0),
    (15.0, (132, 160, 196), (178, 196, 216), (220, 228, 236), (236, 240, 248), 0.0),
    (16.3, (96, 112, 170), (190, 150, 160), (250, 178, 116), (216, 182, 172), 0.3),
    (17.3, (52, 42, 104), (120, 70, 116), (206, 104, 92), (142, 114, 152), 0.72),
    (18.3, (32, 24, 72), (56, 40, 96), (90, 60, 110), (102, 94, 154), 0.92),
    (20.0, (22, 17, 54), (36, 28, 72), (56, 42, 86), (88, 88, 146), 1.0),
    (22.0, (12, 10, 32), (20, 17, 46), (34, 28, 60), (76, 80, 136), 1.0),
)
# Brightness of the lamp behind the glass doors through the day.
INTERIOR_KEYS = (
    (0.0, 0.34), (0.75, 0.24), (5.6, 0.24), (6.6, 0.8), (8.2, 0.42),
    (15.6, 0.42), (17.0, 1.0), (23.25, 1.0),
)
FAR_HAZE = 0.30                  # how far the distant skyline fades into the horizon colour

# --- Palette (daylight colours; the lighting pass darkens them at night) ---
SNOW = (238, 242, 250)
SNOW_SHADE = (198, 210, 234)
FAR_BACK_COLORS = ((150, 158, 184), (140, 150, 178), (160, 162, 188))
FAR_COLORS = ((104, 112, 142), (96, 104, 136), (112, 108, 140), (90, 100, 128), (118, 116, 146))
MID_COLORS = ((92, 100, 132), (110, 96, 122), (84, 104, 118))
NEAR_COLORS = ((136, 86, 78), (86, 100, 130), (72, 100, 108), (128, 118, 122),
               (152, 114, 86), (98, 86, 118))
ROOF_COLORS = ((66, 60, 72), (74, 54, 58), (54, 64, 80))
FAR_BACK_GLASS = (118, 128, 157)
FAR_GLASS = (78, 88, 117)
NEAR_GLASS = (48, 56, 81)
WINDOW_WARM = ((255, 208, 122), (255, 188, 98), (255, 224, 158), (244, 160, 92))
TV_COLORS = ((120, 170, 255), (170, 200, 255), (90, 130, 230), (200, 170, 255), (150, 220, 240))
TRACK_COLOR = (186, 190, 208)
AMBER = (255, 176, 64)
BURNT_ORANGE = (240, 106, 40)
MINT = (120, 240, 196)
WARM_WHITE = (255, 232, 190)
BULB_COLORS = (AMBER, MINT, BURNT_ORANGE, WARM_WHITE)
TREE_LIGHT_COLORS = ((255, 84, 72), (255, 204, 84), (96, 232, 172), (116, 172, 255))
WALL_COLOR = (92, 96, 114)
FRAME_COLOR = (46, 48, 60)
HANDRAIL_COLOR = (58, 62, 76)
DECK_COLOR = (124, 102, 92)
SCONCE_COLOR = (255, 226, 170)

# --- Detail / performance presets ---
DETAIL_PRESETS = {
    "low": {"snow_layers": 2, "near_flakes": 14, "bulb_step": 46, "reflections": 4,
            "steam": 5, "tv_windows": 4, "tree_lights": 40, "twinklers": 0,
            "sparkles": 8, "halo": False, "smooth": False},
    "medium": {"snow_layers": 3, "near_flakes": 26, "bulb_step": 34, "reflections": 6,
               "steam": 7, "tv_windows": 8, "tree_lights": 60, "twinklers": 10,
               "sparkles": 14, "halo": True, "smooth": True},
    "high": {"snow_layers": 4, "near_flakes": 44, "bulb_step": 26, "reflections": 9,
             "steam": 9, "tv_windows": 14, "tree_lights": 84, "twinklers": 22,
             "sparkles": 20, "halo": True, "smooth": True},
}
# Far snow layers, back to front: flake px, flakes per tile, fall px/s, sway px, brightness.
SNOW_LAYERS = (
    (2, 300, 36.0, 10.0, 0.74),
    (2, 240, 56.0, 16.0, 0.88),
    (3, 170, 80.0, 22.0, 1.0),
    (3, 120, 104.0, 28.0, 1.0),
)

LEVELS = 6                       # brightness steps cached for each glow sprite
BREATH_FRAMES = 14
SANTA_FRAMES = 6
SANTA_BASE_SCALE = 0.85
SANTA_CANVAS = (500, 124)
SANTA_NOSE = (463, 37)           # lead reindeer's nose inside SANTA_CANVAS
SANTA_REAR = (20, 84)            # where the sparkle trail leaves the sleigh
TRAIN_CANVAS = (590, 40)
TRAIN_BOTTOM = 32                # wheels sit this far down inside TRAIN_CANVAS


# ------------------------------------------------------------------ helpers

def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def lerp_color(a, b, t: float) -> tuple[int, int, int]:
    t = clamp(t, 0.0, 1.0)
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def scale_color(c, k: float) -> tuple[int, int, int]:
    return (
        int(clamp(c[0] * k, 0, 255)),
        int(clamp(c[1] * k, 0, 255)),
        int(clamp(c[2] * k, 0, 255)),
    )


def mul_color(a, b) -> tuple[int, int, int]:
    return (a[0] * b[0] // 255, a[1] * b[1] // 255, a[2] * b[2] // 255)


def add_color(a, b) -> tuple[int, int, int]:
    return (min(255, a[0] + b[0]), min(255, a[1] + b[1]), min(255, a[2] + b[2]))


def verify_runtime() -> None:
    if sys.version_info[:2] < MIN_PYTHON:
        major, minor = MIN_PYTHON
        print(
            f"Python {major}.{minor}+ is required (found {sys.version_info.major}."
            f"{sys.version_info.minor}).",
            file=sys.stderr,
        )
        sys.exit(1)

    if sys.platform.startswith("linux") and not (
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    ):
        print(
            "Warning: no DISPLAY or WAYLAND_DISPLAY - pygame needs a graphical session.\n"
            "Run from the Pi desktop, or enable autostart after graphical.target.",
            file=sys.stderr,
        )


def optional_asset(name: str) -> Path | None:
    """Return the path of an optional override asset beside this script, or None."""
    path = ASSET_DIR / name
    return path if path.is_file() else None


def load_optional_image(name: str) -> pygame.Surface | None:
    """Load assets/<name> if present; any failure falls back to procedural art."""
    path = optional_asset(name)
    if path is None:
        return None
    try:
        return pygame.image.load(str(path)).convert_alpha()
    except (pygame.error, OSError) as exc:
        print(f"Warning: could not load optional asset {path.name}: {exc}", file=sys.stderr)
        return None


def parse_clock(text: str) -> float:
    """Parse HH:MM (or a decimal hour) into hours since midnight."""
    try:
        if ":" in text:
            hh, mm = text.split(":", 1)
            hour = int(hh) + int(mm) / 60.0
        else:
            hour = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected HH:MM, got {text!r}") from None
    if not 0.0 <= hour < 24.0:
        raise argparse.ArgumentTypeError(f"time of day out of range: {text!r}")
    return hour


# ----------------------------------------------------------------- lighting

class Light:
    """Lighting state for one moment of the day."""

    __slots__ = ("hour", "top", "mid", "hor", "ambient", "night", "lights", "interior")

    def signature(self) -> tuple[int, ...]:
        return (*self.top, *self.mid, *self.hor, *self.ambient,
                int(self.interior * 60), int(self.lights * 60))


def _key_pair(keys, hour: float):
    """Return the two keyframes around ``hour`` and the blend between them (wraps at 24 h)."""
    hour %= 24.0
    prev = keys[-1]
    prev_h = prev[0] - 24.0
    for key in keys:
        if hour < key[0]:
            span = key[0] - prev_h
            return prev, key, ((hour - prev_h) / span if span > 0 else 0.0)
        prev, prev_h = key, key[0]
    first = keys[0]
    span = first[0] + 24.0 - prev_h
    return prev, first, ((hour - prev_h) / span if span > 0 else 0.0)


def lighting_at(hour: float) -> Light:
    a, b, t = _key_pair(SKY_KEYS, hour)
    light = Light()
    light.hour = hour % 24.0
    light.top = lerp_color(a[1], b[1], t)
    light.mid = lerp_color(a[2], b[2], t)
    light.hor = lerp_color(a[3], b[3], t)
    light.ambient = lerp_color(a[4], b[4], t)
    light.night = lerp(a[5], b[5], t)
    light.lights = lerp(0.22, 1.0, light.night)
    a, b, t = _key_pair(INTERIOR_KEYS, hour)
    light.interior = lerp(a[1], b[1], t)
    return light


# ------------------------------------------------------------ sprite helpers

_FALLOFF_STEPS = 96
_falloff_cache: dict = {}


def _falloff(power: float, alpha: bool) -> pygame.Surface:
    """Radial falloff disc, cached: white with alpha, or grey on black."""
    key = (round(power, 2), alpha)
    base = _falloff_cache.get(key)
    if base is None:
        n = _FALLOFF_STEPS
        if alpha:
            base = pygame.Surface((2 * n, 2 * n), pygame.SRCALPHA)
            base.fill((255, 255, 255, 0))
        else:
            base = pygame.Surface((2 * n, 2 * n))
            base.fill((0, 0, 0))
        for i in range(n):
            v = int(255 * ((i + 1) / n) ** power)
            pygame.draw.circle(base, (255, 255, 255, v) if alpha else (v, v, v), (n, n), n - i)
        _falloff_cache[key] = base
    return base


def make_glow(rx: float, ry: float, color, power: float = 2.0) -> pygame.Surface:
    """Radial RGB glow on black for additive blits (colour at centre, black edge)."""
    size = (max(2, int(rx * 2)), max(2, int(ry * 2)))
    surf = pygame.transform.smoothscale(_falloff(power, False), size)
    tint = pygame.Surface(size)
    tint.fill(color)
    surf.blit(tint, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    return surf


def make_soft(rx: float, ry: float, color, peak_alpha: int = 255,
              power: float = 1.6) -> pygame.Surface:
    """Soft elliptical alpha blob (transparent edge, peak_alpha centre)."""
    size = (max(2, int(rx * 2)), max(2, int(ry * 2)))
    surf = pygame.transform.smoothscale(_falloff(power, True), size)
    surf.fill((color[0], color[1], color[2], peak_alpha), special_flags=pygame.BLEND_RGBA_MULT)
    return surf


def dimmed(surf: pygame.Surface, k: float) -> pygame.Surface:
    """Copy of an RGB-on-black glow scaled to brightness k (0..1)."""
    out = surf.copy()
    v = int(clamp(k, 0.0, 1.0) * 255)
    shade = pygame.Surface(out.get_size())
    shade.fill((v, v, v))
    out.blit(shade, (0, 0), special_flags=pygame.BLEND_RGB_MULT)
    return out


def glow_levels(surf: pygame.Surface, curve: float = 1.0) -> list[pygame.Surface]:
    return [dimmed(surf, (i / (LEVELS - 1)) ** curve) for i in range(LEVELS)]


def make_grain(size: int, amp: int, rng: random.Random) -> pygame.Surface:
    """Square tile of grey noise (0..amp) for additive / subtractive film grain."""
    table = bytes((v * amp) // 255 for v in range(256))
    gray = rng.randbytes(size * size).translate(table)
    rgb = bytearray(size * size * 3)
    rgb[0::3] = gray
    rgb[1::3] = gray
    rgb[2::3] = gray
    return pygame.image.frombuffer(bytes(rgb), (size, size), "RGB").convert()


def tile_blend(target: pygame.Surface, tile: pygame.Surface, flag: int) -> None:
    tw, th = tile.get_size()
    w, h = target.get_size()
    for y in range(0, h, th):
        for x in range(0, w, tw):
            target.blit(tile, (x, y), special_flags=flag)


def bleed_edges(surf: pygame.Surface, px: int = 1) -> pygame.Surface:
    """Spread edge colours into the transparent pixels around a sprite.

    Smooth-scaling averages colour and alpha separately, so a sprite drawn on
    a transparent black canvas picks up a dark fringe. Filling the surrounding
    transparent pixels with the neighbouring colour (alpha unchanged) avoids it.
    """
    spread = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    for r in range(max(1, px), 0, -1):
        for dx, dy in ((-r, 0), (r, 0), (0, -r), (0, r), (-r, -r), (r, -r), (-r, r), (r, r)):
            spread.blit(surf, (dx, dy))
    spread.blit(surf, (0, 0))
    spread.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MAX)
    alpha = surf.copy()
    alpha.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
    spread.blit(alpha, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    return spread


def star_points(cx: float, cy: float, r_out: float, r_in: float, n: int = 5):
    pts = []
    for i in range(n * 2):
        r = r_out if i % 2 == 0 else r_in
        a = -math.pi / 2 + i * math.pi / n
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    return pts


class Canvas:
    """Drawing surface addressed in design pixels and rendered ``ss`` times larger.

    ``finish`` smooth-scales it down, which anti-aliases the flat vector shapes.
    Colours with alpha REPLACE pixels (pygame.draw semantics), so translucent
    detail goes on a separate ``layer()`` that is then ``paste``d.
    """

    def __init__(self, w: int, h: int, ss: int = 2) -> None:
        self.w, self.h, self.ss = w, h, ss
        self.surf = pygame.Surface((int(round(w * ss)), int(round(h * ss))), pygame.SRCALPHA)

    def _pts(self, pts):
        ss = self.ss
        return [(x * ss, y * ss) for x, y in pts]

    def _rect(self, r) -> pygame.Rect:
        ss = self.ss
        return pygame.Rect(int(round(r[0] * ss)), int(round(r[1] * ss)),
                           max(1, int(round(r[2] * ss))), max(1, int(round(r[3] * ss))))

    def poly(self, color, pts) -> None:
        pygame.draw.polygon(self.surf, color, self._pts(pts))

    def rect(self, color, r, radius: float = 0) -> None:
        pygame.draw.rect(self.surf, color, self._rect(r),
                         border_radius=int(round(radius * self.ss)))

    def ellipse(self, color, r) -> None:
        pygame.draw.ellipse(self.surf, color, self._rect(r))

    def circle(self, color, c, radius: float) -> None:
        ss = self.ss
        pygame.draw.circle(self.surf, color, (c[0] * ss, c[1] * ss), max(1.0, radius * ss))

    def line(self, color, a, b, width: float = 1.0) -> None:
        ss = self.ss
        pygame.draw.line(self.surf, color, (a[0] * ss, a[1] * ss), (b[0] * ss, b[1] * ss),
                         max(1, int(round(width * ss))))

    def stroke(self, color, pts, width: float) -> None:
        """Polyline with round caps and joins."""
        w = max(1, int(round(width * self.ss)))
        sp = self._pts(pts)
        if len(sp) > 1:
            pygame.draw.lines(self.surf, color, False, sp, w)
        if w > 2:
            for p in sp:
                pygame.draw.circle(self.surf, color, p, w / 2)

    def layer(self) -> Canvas:
        return Canvas(self.w, self.h, self.ss)

    def paste(self, other: Canvas) -> None:
        self.surf.blit(other.surf, (0, 0))

    def keep(self, pts) -> None:
        """Erase everything outside the polygon."""
        mask = pygame.Surface(self.surf.get_size(), pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), self._pts(pts))
        self.surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    def keep_inside(self, other: Canvas) -> None:
        """Erase everything outside another canvas's painted area."""
        mask = other.surf.copy()
        mask.fill((255, 255, 255, 0), special_flags=pygame.BLEND_RGBA_MAX)
        self.surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    def finish(self, scale: float = 1.0) -> pygame.Surface:
        size = (max(1, int(round(self.w * scale))), max(1, int(round(self.h * scale))))
        if size == self.surf.get_size():
            return self.surf
        ratio = self.surf.get_width() / size[0]
        return pygame.transform.smoothscale(
            bleed_edges(self.surf, int(math.ceil(ratio / 2))), size)


def draw_snow(cv: Canvas, p0, p1, thick: float, rng: random.Random,
              lumpy: float = 0.4) -> None:
    """Thick lumpy snow lying on the line p0 -> p1, with a shaded underside."""
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    n = max(2, int(length / max(3.0, thick * 0.85)))
    blobs = []
    for i in range(n + 1):
        u = i / n
        r = thick * (0.6 + lumpy * rng.random())
        if i in (0, n):
            r *= 0.8
        blobs.append((x0 + (x1 - x0) * u, y0 + (y1 - y0) * u - r * 0.4, r))
    for dy, col in ((thick * 0.36, SNOW_SHADE), (0.0, SNOW)):
        top = [(x, y - r + dy) for x, y, r in blobs]
        bottom = [(x, y + r * 0.5 + dy) for x, y, r in reversed(blobs)]
        cv.poly(col, top + bottom)
        for x, y, r in blobs:
            cv.circle(col, (x, y + dy), r)


# ------------------------------------------------------------- city windows

class Win:
    """One city window: where it is and when its light is on."""

    __slots__ = ("rect", "near", "glass", "color", "sprite", "on_h", "bed_h", "m_on", "m_off",
                 "lit", "tv", "tv_next", "tv_color")

    def __init__(self, rect, near: bool, glass, color, rng: random.Random) -> None:
        self.rect = rect
        self.near = near
        self.glass = glass
        self.color = color
        self.sprite = None
        self.lit = False
        self.tv = False
        self.tv_next = 0.0
        self.tv_color = color
        roll = rng.random()
        if roll < 0.16:                       # nobody home tonight
            self.on_h = self.bed_h = 0.0
        elif roll < 0.21:                     # night owl: on until morning
            self.on_h = rng.uniform(16.2, 17.6)
            self.bed_h = rng.uniform(30.0, 31.5)
        else:
            self.on_h = 15.9 + 2.4 * rng.random() ** 1.2
            self.bed_h = rng.triangular(19.6, 26.6, 22.8)
        if rng.random() < 0.28:               # early riser
            self.m_on = rng.uniform(5.3, 7.3)
            self.m_off = self.m_on + rng.uniform(0.6, 1.5)
        else:
            self.m_on = self.m_off = 0.0

    def wants_light(self, hour: float) -> bool:
        late = hour if hour >= 12.0 else hour + 24.0     # 12:00 .. 36:00
        return self.on_h <= late < self.bed_h or self.m_on <= hour < self.m_off


def window_grid(cv: Canvas, wins: list, rng: random.Random, x: float, top: float, w: float,
                size, pitch, near: bool, glass, density: float, first: float = 14,
                sills: bool = False) -> None:
    """Paint a grid of dark windows on a building and record each one."""
    ww, wh = size
    px, py = pitch
    cols = int((w - 12 + (px - ww)) // px)
    if cols <= 0:
        return
    x0 = x + (w - (cols * px - (px - ww))) / 2
    warm = rng.choice(WINDOW_WARM)
    y = top + first
    while y + wh < CITY_Y1 - 2:
        for c in range(cols):
            if rng.random() < density:
                rx, ry = int(x0 + c * px), int(y)
                cv.rect(glass, (rx, ry, ww, wh))
                if sills:
                    cv.rect(SNOW, (rx - 2, ry + wh, ww + 4, 3))
                color = warm if rng.random() < 0.7 else rng.choice(WINDOW_WARM)
                wins.append(Win((rx, ry, ww, wh), near, glass, color, rng))
        y += py


def visible_windows(wins: list, own: pygame.Surface, front: pygame.Surface | None) -> list:
    """Keep windows that nothing was painted over (in their layer or the one in front)."""
    keep = []
    limit_x, limit_y = WALL_W + 2, FLOOR_Y - 12
    for win in wins:
        x, y, ww, wh = win.rect
        if x < limit_x or x + ww > SCREEN_W - 1 or y < CITY_Y0 or y + wh > limit_y:
            continue
        ok = True
        for fx in (0.0, 0.5, 1.0):
            for fy in (0.0, 0.5, 1.0):
                pt = (int(x + fx * (ww - 1)), int(y + fy * (wh - 1)))
                if tuple(own.get_at(pt))[:3] != win.glass:
                    ok = False
                elif front is not None and front.get_at(pt)[3] != 0:
                    ok = False
        if ok:
            keep.append(win)
    return keep


def build_window_sprites(w: int, h: int, variants: int = 10) -> list[pygame.Surface]:
    """Lit window faces with tiny silhouettes: people, a tree, a cat, blinds."""
    sprites = []
    dark = (74, 42, 34)
    for v in range(variants):
        warm = WINDOW_WARM[v % len(WINDOW_WARM)]
        cv = Canvas(22, 28, ss=3)
        cv.rect(warm, (0, 0, 22, 28))
        cv.rect(lerp_color(warm, (255, 255, 240), 0.35), (0, 0, 22, 9))
        if v in (0, 5):                         # curtains
            cv.rect(scale_color(warm, 0.72), (0, 0, 4, 28))
            cv.rect(scale_color(warm, 0.72), (18, 0, 4, 28))
        if v == 1:                              # one person
            cv.circle(dark, (11, 13), 3.4)
            cv.poly(dark, [(5, 28), (7, 18), (15, 18), (17, 28)])
        elif v == 2:                            # a couple
            cv.circle(dark, (7, 14), 3.0)
            cv.poly(dark, [(2, 28), (4, 19), (10, 19), (12, 28)])
            cv.circle(dark, (15, 11), 3.2)
            cv.poly(dark, [(10, 28), (12, 16), (19, 16), (21, 28)])
        elif v == 3:                            # arms up, celebrating
            cv.circle(dark, (11, 12), 3.2)
            cv.poly(dark, [(6, 28), (8, 17), (14, 17), (16, 28)])
            cv.line(dark, (8, 18), (3, 8), 1.6)
            cv.line(dark, (14, 18), (19, 8), 1.6)
        elif v == 4:                            # a little Christmas tree
            cv.poly((40, 84, 60), [(11, 5), (4, 24), (18, 24)])
            cv.rect(dark, (10, 24, 2, 4))
            for px, py, col in ((9, 13, (255, 70, 60)), (13, 17, (90, 170, 255)),
                                (8, 21, (255, 240, 180)), (14, 22, (255, 70, 60))):
                cv.circle(col, (px, py), 1.2)
        elif v == 5:                            # reading under a lamp
            cv.poly((255, 246, 214), [(13, 5), (19, 5), (21, 11), (11, 11)])
            cv.circle(dark, (8, 17), 3.0)
            cv.poly(dark, [(2, 28), (4, 22), (13, 22), (15, 28)])
        elif v == 6:                            # cat on the sill
            cv.ellipse(dark, (6, 19, 11, 9))
            cv.circle(dark, (14, 17), 3.2)
            cv.poly(dark, [(12, 15), (12.5, 11), (14.5, 14)])
            cv.poly(dark, [(14.5, 14), (16.5, 11), (17, 15)])
        elif v == 7:                            # a toast
            cv.circle(dark, (6, 14), 3.0)
            cv.poly(dark, [(1, 28), (3, 19), (9, 19), (11, 28)])
            cv.circle(dark, (16, 14), 3.0)
            cv.poly(dark, [(11, 28), (13, 19), (19, 19), (21, 28)])
            cv.line(dark, (8, 19), (11, 11), 1.4)
            cv.line(dark, (14, 19), (11, 11), 1.4)
        elif v == 8:                            # blinds
            for by in range(3, 28, 5):
                cv.rect(scale_color(warm, 0.7), (0, by, 22, 1.6))
        elif v == 9:                            # string of coloured lights
            for i, col in enumerate(((255, 70, 60), (90, 230, 160), (90, 160, 255),
                                     (255, 240, 180), (255, 70, 60))):
                cv.circle(col, (3 + i * 4, 4 + (i % 2) * 2), 1.3)
        cv.rect(scale_color(warm, 0.55), (10.4, 0, 1.2, 28))        # glazing bars
        cv.rect(scale_color(warm, 0.55), (0, 13.4, 22, 1.2))
        sprites.append(pygame.transform.smoothscale(cv.surf, (max(1, w), max(1, h))).convert())
    return sprites


# ------------------------------------------------------------ city builders

def draw_city_tree(cv: Canvas, rng: random.Random, n_lights: int):
    """The towering town Christmas tree. Returns (lights, star position)."""
    cx, top, base, half = CITY_TREE_X, CITY_TREE_TOP, CITY_TREE_BASE, CITY_TREE_HALF_W
    greens = ((52, 106, 92), (44, 92, 82))
    tiers = 7
    cv.rect((84, 64, 60), (cx - 7, base - 8, 14, 34))
    for i in range(tiers - 1, -1, -1):
        y0 = top + (base - top) * (i / tiers) * 0.94
        y1 = top + (base - top) * min(1.0, (i + 1.45) / tiers)
        hw = half * (i + 1.25) / (tiers + 0.25)
        cv.poly(greens[i % 2], [(cx, y0), (cx - hw, y1), (cx + hw, y1)])
        for sx in (-1, 1):
            tip = (cx + sx * hw * 0.98, y1 - 1)
            up = (lerp(tip[0], cx, 0.4), lerp(tip[1], y0, 0.4))
            draw_snow(cv, tip, up, 3.2, rng)
    lights = []
    for i in range(n_lights):
        y = rng.uniform(top + 22, base - 12)
        hw = half * (y - top) / (base - top) * 0.84
        x = cx + rng.uniform(-1.0, 1.0) * hw
        group = i % len(TREE_LIGHT_COLORS)
        cv.circle(scale_color(TREE_LIGHT_COLORS[group], 0.5), (x, y), 1.8)
        lights.append((x, y, group))
    cv.poly((255, 206, 96), star_points(cx, top - 5, 14, 6))
    return lights, (cx, top - 5)


def build_far_city(rng: random.Random, wins: list, n_lights: int):
    """Distant skyline: a pale back row of towers, a nearer row, and the city tree."""
    cv = Canvas(SCREEN_W, SCREEN_H, ss=1)
    x = WALL_W - 70
    while x < SCREEN_W + 30:
        w = rng.randint(64, 150)
        top = rng.randint(205, 330)
        if abs(x + w * 0.5 - CITY_TREE_X) < 210:
            top = rng.randint(330, 400)
        col = rng.choice(FAR_BACK_COLORS)
        cv.rect(col, (x, top, w, CITY_Y1 - top))
        roll = rng.random()
        if roll < 0.3:
            mx = x + w * rng.uniform(0.3, 0.7)
            cv.line(col, (mx, top), (mx, top - rng.randint(22, 54)), 2)
        elif roll < 0.55:
            cw, ch = int(w * rng.uniform(0.4, 0.65)), rng.randint(14, 34)
            cx0 = x + (w - cw) // 2
            cv.rect(col, (cx0, top - ch, cw, ch))
            draw_snow(cv, (cx0, top - ch), (cx0 + cw, top - ch), 3.5, rng)
        draw_snow(cv, (x, top), (x + w, top), 4.0, rng)
        window_grid(cv, wins, rng, x, top, w, (5, 7), (13, 17), False, FAR_BACK_GLASS,
                    rng.choice((0.35, 0.6, 0.8)), first=12)
        x += w + rng.randint(-8, 46)

    x = WALL_W - 50
    while x < SCREEN_W + 30:
        w = rng.randint(84, 190)
        top = rng.randint(300, 425)
        if abs(x + w * 0.5 - CITY_TREE_X) < 170:
            top = rng.randint(404, 440)
        col = rng.choice(FAR_COLORS)
        dl = dr = 0
        if rng.random() < 0.3:
            if rng.random() < 0.5:
                dl = rng.randint(8, 22)
            else:
                dr = rng.randint(8, 22)
        cv.poly(col, [(x, top + dl), (x + w, top + dr), (x + w, CITY_Y1), (x, CITY_Y1)])
        cv.rect(scale_color(col, 0.86), (x + w - int(w * 0.1), top + max(dl, dr),
                                         int(w * 0.1), CITY_Y1 - top))
        if dl == dr == 0 and rng.random() < 0.35:        # rooftop water tank
            tx = x + w * rng.uniform(0.25, 0.75)
            tank = scale_color(col, 0.8)
            cv.line(tank, (tx - 7, top), (tx - 7, top - 12), 2)
            cv.line(tank, (tx + 7, top), (tx + 7, top - 12), 2)
            cv.rect(tank, (tx - 10, top - 28, 20, 17))
            cv.poly(tank, [(tx - 12, top - 28), (tx, top - 38), (tx + 12, top - 28)])
            draw_snow(cv, (tx - 11, top - 30), (tx + 11, top - 30), 3.0, rng)
        draw_snow(cv, (x - 2, top + dl), (x + w + 2, top + dr), 5.5, rng)
        window_grid(cv, wins, rng, x, top + max(dl, dr), w - int(w * 0.1), (8, 11), (20, 25),
                    False, FAR_GLASS, rng.choice((0.5, 0.7, 0.85)), first=16)
        x += w + rng.choice((0, 0, 0, 2, -6, 18))

    lights, star = draw_city_tree(cv, rng, n_lights)
    return cv, lights, star


def draw_house(cv: Canvas, wins: list, rng: random.Random, x: float, w: float, eave: float,
               kind: str) -> None:
    """One snowy rooftop in the near row."""
    body = rng.choice(NEAR_COLORS)
    roof = rng.choice(ROOF_COLORS)
    brick = scale_color(body, 0.78)
    thick = rng.uniform(11.0, 16.0)
    cv.rect(body, (x, eave, w, CITY_Y1 - eave))
    cv.rect(scale_color(body, 0.84), (x, eave, w, 7))
    if kind in ("gable", "shed"):
        if kind == "gable":
            rise = w * rng.uniform(0.10, 0.16)
            peak = (x + w / 2, eave - rise)
            cv.poly(body, [(x, eave), peak, (x + w, eave)])
            slopes = (((x - 12, eave + 12 * rise / (w / 2)), peak),
                      (peak, (x + w + 12, eave + 12 * rise / (w / 2))))
            attic = (int(x + w / 2 - 8), int(eave - rise * 0.52), 16, 18)
            cv.rect(NEAR_GLASS, attic)
            wins.append(Win(attic, True, NEAR_GLASS, rng.choice(WINDOW_WARM), rng))
        else:
            rise = w * rng.uniform(0.07, 0.12)
            if rng.random() < 0.5:
                a, b = (x - 12, eave - rise - 12 * rise / w), (x + w + 12, eave + 12 * rise / w)
                cv.poly(body, [(x, eave), (x, eave - rise), (x + w, eave)])
            else:
                a, b = (x - 12, eave + 12 * rise / w), (x + w + 12, eave - rise - 12 * rise / w)
                cv.poly(body, [(x, eave), (x + w, eave - rise), (x + w, eave)])
            slopes = ((a, b),)
        chim_x = x + w * rng.choice((0.24, 0.76))
        cv.rect(brick, (chim_x - 11, eave - 62, 22, 62))
        cv.rect(scale_color(brick, 0.8), (chim_x - 14, eave - 66, 28, 7))
        draw_snow(cv, (chim_x - 13, eave - 66), (chim_x + 13, eave - 66), 5.0, rng)
        for a, b in slopes:
            cv.poly(roof, [a, b, (b[0], b[1] + 10), (a[0], a[1] + 10)])
        for a, b in slopes:
            draw_snow(cv, a, b, thick, rng)
    elif kind == "flat":
        cv.rect(scale_color(body, 0.9), (x - 4, eave - 10, w + 8, 13))
        if rng.random() < 0.6:                                  # roof-access hut
            hx = x + w * rng.uniform(0.15, 0.6)
            cv.rect(scale_color(body, 0.9), (hx, eave - 44, 46, 36))
            draw_snow(cv, (hx - 3, eave - 44), (hx + 49, eave - 44), 7.0, rng)
        draw_snow(cv, (x - 5, eave - 10), (x + w + 5, eave - 10), thick, rng)
    else:                                                       # mansard
        mh, inset = rng.randint(36, 50), 26
        cv.poly(roof, [(x - 6, eave), (x + inset, eave - mh), (x + w - inset, eave - mh),
                       (x + w + 6, eave)])
        n_dormers = max(1, int(w // 120))
        for i in range(n_dormers):
            dx = int(x + w * (i + 0.5) / n_dormers - 13)
            dormer = (dx, int(eave - mh + 14), 26, 22)
            cv.rect(body, (dx - 4, eave - mh + 8, 34, mh - 8))
            cv.rect(NEAR_GLASS, dormer)
            wins.append(Win(dormer, True, NEAR_GLASS, rng.choice(WINDOW_WARM), rng))
            draw_snow(cv, (dx - 6, eave - mh + 8), (dx + 32, eave - mh + 8), 5.0, rng)
        draw_snow(cv, (x + inset - 4, eave - mh), (x + w - inset + 4, eave - mh), thick, rng)
        draw_snow(cv, (x - 8, eave), (x + 8, eave), 6.0, rng)
        draw_snow(cv, (x + w - 8, eave), (x + w + 8, eave), 6.0, rng)
    window_grid(cv, wins, rng, x, eave, w, (22, 28), (48, 52), True, NEAR_GLASS, 0.82,
                first=24, sills=True)


def build_near_city(rng: random.Random, wins: list) -> Canvas:
    """Monorail track, a few mid-rise blocks and the snowy rooftops in front."""
    cv = Canvas(SCREEN_W, SCREEN_H, ss=1)
    dark = scale_color(TRACK_COLOR, 0.72)
    px = WALL_W + 60
    while px < SCREEN_W + 20:
        cv.rect(dark, (px - 5, TRACK_Y + 6, 10, CITY_Y1 - TRACK_Y))
        cv.poly(dark, [(px - 14, TRACK_Y + 6), (px + 14, TRACK_Y + 6), (px + 5, TRACK_Y + 22),
                       (px - 5, TRACK_Y + 22)])
        px += 246
    cv.rect(dark, (WALL_W - 40, TRACK_Y + 5, SCREEN_W, 5))
    cv.rect(TRACK_COLOR, (WALL_W - 40, TRACK_Y, SCREEN_W, 6))

    x = WALL_W + rng.randint(40, 160)
    while x < SCREEN_W:
        w = rng.randint(118, 190)
        if abs(x + w * 0.5 - CITY_TREE_X) > 230:
            top = rng.randint(318, 396)
            col = rng.choice(MID_COLORS)
            cv.rect(col, (x, top, w, CITY_Y1 - top))
            cv.rect(scale_color(col, 0.84), (x + w - int(w * 0.12), top, int(w * 0.12),
                                             CITY_Y1 - top))
            draw_snow(cv, (x - 3, top), (x + w + 3, top), 8.0, rng)
            window_grid(cv, wins, rng, x, top, w - int(w * 0.12), (13, 17), (27, 31), True,
                        NEAR_GLASS, 0.85, first=20)
        x += w + rng.randint(190, 420)

    x = WALL_W - 60
    while x < SCREEN_W + 40:
        w = rng.randint(180, 340)
        eave = rng.randint(404, 522)             # many roofs rise above the railing
        if abs(x + w * 0.5 - CITY_TREE_X) < 260:
            eave = max(eave, 476)
        kind = rng.choices(("gable", "shed", "flat", "mansard"), weights=(40, 20, 22, 18))[0]
        draw_house(cv, wins, rng, x, w, eave, kind)
        x += w - rng.randint(0, 14)
    return cv


def build_stars(w: int, h: int, rs: float, rng: random.Random) -> pygame.Surface:
    surf = pygame.Surface((w, h))
    surf.fill((0, 0, 0))
    for _ in range(320):
        x = rng.randrange(w)
        y = int((h - 1) * 0.86 * rng.random() ** 1.25)
        k = rng.random() ** 2.2
        col = lerp_color((70, 72, 96), (236, 238, 255), k)
        size = 2 if (k > 0.72 and rs >= 0.7) else 1
        surf.fill(col, (x, y, size, size))
    return surf


def build_clouds(rng: random.Random) -> Canvas:
    """Flat-bottomed stylised cloud bands, white with alpha; tinted when re-lit."""
    cv = Canvas(SCREEN_W, 420, ss=1)
    for _ in range(7):
        band = cv.layer()
        base_y = rng.randint(60, 330)
        x = rng.randint(-200, SCREEN_W - 300)
        length = rng.randint(420, 1100)
        cx = x
        while cx < x + length:
            u = (cx - x) / length
            rx = rng.randint(70, 150) * (0.55 + 0.6 * math.sin(u * math.pi))
            ry = rx * rng.uniform(0.3, 0.42)
            band.ellipse((255, 255, 255, 255), (cx - rx, base_y - ry, rx * 2, ry * 2))
            cx += rx * rng.uniform(0.7, 1.1)
        band.surf.fill((0, 0, 0, 0), (0, base_y + 6, SCREEN_W, 420))
        band.rect((255, 255, 255, 255), (x, base_y - 4, length, 10), radius=5)
        band.surf.fill((255, 255, 255, rng.randint(26, 54)), special_flags=pygame.BLEND_RGBA_MULT)
        cv.paste(band)
    return cv


# --------------------------------------------------------- balcony builders

def swag_y(x: float) -> float:
    """Height of the fairy-light wire at scene x."""
    u = ((x - WALL_W) % BULB_SPAN) / BULB_SPAN
    return RAIL_Y + 14 + BULB_SAG * 4 * u * (1 - u)


def build_railing(rng: random.Random):
    """Returns (glass layer, front layer, band top y): glass is baked, front is drawn live."""
    top = RAIL_Y - 18
    w, h = SCREEN_W - WALL_W, FLOOR_Y - top + 2
    ry = RAIL_Y - top
    glass = Canvas(w, h, ss=1)
    glass.surf.fill((176, 200, 228, 20), (0, ry + 10, w, h - ry - 10))
    sheen = glass.layer()
    for px in range(0, w, RAIL_POST_PITCH):
        for off, width in ((36, 30), (86, 10)):
            x0 = px + off
            sheen.poly((255, 255, 255, 13), [(x0 + 56, ry + 10), (x0 + 56 + width, ry + 10),
                                              (x0 + width, h - 10), (x0, h - 10)])
    glass.paste(sheen)
    wire = [(x - WALL_W, swag_y(x) - top) for x in range(WALL_W, SCREEN_W + 6, 6)]
    pygame.draw.lines(glass.surf, (30, 34, 42, 255), False, wire, 2)

    front = Canvas(w, h, ss=1)
    hi = lerp_color(HANDRAIL_COLOR, (255, 255, 255), 0.22)
    for px in range(0, w, RAIL_POST_PITCH):
        front.rect(HANDRAIL_COLOR, (px - 4, ry + 8, 8, h - ry - 8))
        front.rect(hi, (px - 4, ry + 8, 2, h - ry - 8))
    front.rect(HANDRAIL_COLOR, (0, h - 12, w, 6))
    front.rect(HANDRAIL_COLOR, (0, ry, w, 11))
    front.rect(hi, (0, ry, w, 2))
    x = rng.randint(0, 40)
    while x < w:                                   # snow resting on the handrail
        run = rng.randint(110, 380)
        draw_snow(front, (x, ry + 1), (min(w, x + run), ry + 1), 5.6, rng, lumpy=0.5)
        x += run + rng.randint(20, 90)
    return glass, front, top


def build_floor(rng: random.Random) -> Canvas:
    """Timber deck with a woven rug, snow along the open edge and soft contact shadows."""
    h = SCREEN_H - FLOOR_Y
    cv = Canvas(SCREEN_W, h, ss=1)
    edges = (0, 13, 29, 49, 74, 104, h)
    for i in range(len(edges) - 1):
        col = scale_color(DECK_COLOR, rng.uniform(0.92, 1.06))
        cv.rect(col, (0, edges[i], SCREEN_W, edges[i + 1] - edges[i]))
        cv.rect(scale_color(DECK_COLOR, 0.72), (0, edges[i], SCREEN_W, 2))
        x = rng.randint(0, 400)
        while x < SCREEN_W:
            cv.rect(scale_color(DECK_COLOR, 0.74), (x, edges[i], 2, edges[i + 1] - edges[i]))
            x += rng.randint(360, 760)
    floor = FURNITURE_FLOOR_Y - FLOOR_Y
    rug = (176, 86, 54)
    cv.ellipse(lerp_color(rug, (250, 232, 206), 0.75), (CHAIR_X - 330, floor - 40, 880, 84))
    cv.ellipse(rug, (CHAIR_X - 318, floor - 35, 856, 74))
    cv.ellipse(lerp_color(rug, (255, 190, 110), 0.3), (CHAIR_X - 250, floor - 26, 720, 54))
    cv.ellipse(rug, (CHAIR_X - 236, floor - 22, 692, 46))
    shade = cv.layer()
    for cx, rx in ((CHAIR_X, 230), (TABLE_X, 88), (MINI_TREE_X, 62)):
        shade.ellipse((20, 14, 26, 86), (cx - rx, floor - 13, rx * 2, 28))
    shade.surf.fill((14, 12, 22, 60), (0, 0, WALL_W, 10))
    cv.paste(shade)
    draw_snow(cv, (WALL_W - 6, 9), (SCREEN_W + 10, 9), 7.5, rng, lumpy=0.6)
    draw_snow(cv, (WALL_W - 34, 13), (WALL_W + 40, 11), 10.0, rng, lumpy=0.5)
    for _ in range(90):                            # snow blown onto the deck
        x = rng.randint(WALL_W, SCREEN_W)
        y = 14 + int(34 * rng.random() ** 2.4)
        cv.ellipse(SNOW, (x, y, rng.randint(3, 9), rng.randint(2, 3)))
    return cv


def build_wall(rng: random.Random):
    """Apartment wall with the glass doors. Returns (wall, sheen overlay)."""
    cv = Canvas(WALL_W, FLOOR_Y, ss=1)
    cv.rect(WALL_COLOR, (0, 0, WALL_W, FLOOR_Y))
    for y in range(22, FLOOR_Y, 34):
        cv.rect(scale_color(WALL_COLOR, 0.84), (0, y, WALL_W, 2))
        cv.rect(lerp_color(WALL_COLOR, (255, 255, 255), 0.06), (0, y + 2, WALL_W, 1))
    cv.rect(scale_color(WALL_COLOR, 0.74), (WALL_W - 14, 0, 14, FLOOR_Y))
    cv.rect(scale_color(WALL_COLOR, 0.6), (WALL_W - 3, 0, 3, FLOOR_Y))
    cv.rect(FRAME_COLOR, (44, 92, 348, 514))
    cv.rect(lerp_color(FRAME_COLOR, (255, 255, 255), 0.14), (44, 92, 348, 3))
    for pane in DOOR_PANES:
        cv.rect((0, 0, 0), pane)
    cv.rect((176, 140, 84), (215, 330, 4, 52), radius=2)             # brass handle
    cv.rect((118, 122, 138), (40, 594, 356, 12))                      # threshold
    draw_snow(cv, (40, 92), (396, 92), 6.0, rng, lumpy=0.5)
    sx, sy = SCONCE_POS
    cv.rect((40, 42, 52), (sx - 8, sy - 18, 16, 8), radius=2)         # sconce bracket

    sheen = Canvas(WALL_W, FLOOR_Y, ss=1)
    for x, y, w, h in DOOR_PANES:
        band = sheen.layer()
        bottom = y + h
        band.poly((255, 255, 255, 15), [(x + 70, y), (x + 118, y), (x + 40, bottom),
                                        (x - 8, bottom)])
        band.poly((255, 255, 255, 10), [(x + 132, y), (x + 146, y), (x + 68, bottom),
                                        (x + 54, bottom)])
        band.keep([(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        sheen.paste(band)
    return cv, sheen


def build_interior() -> Canvas:
    """The warm room seen through the door glass (only the pane areas are used)."""
    cv = Canvas(WALL_W, FLOOR_Y, ss=1)
    for y in range(100, 600, 4):
        t = (y - 100) / 500
        cv.rect(lerp_color((122, 76, 46), (88, 54, 40), t), (40, y, 360, 4))
    cv.rect((74, 46, 36), (40, 540, 360, 60))                         # floor
    cv.rect((70, 42, 34), (112, 232, 62, 46))                         # picture frame
    cv.rect((196, 150, 98), (117, 237, 52, 36))
    cv.poly((84, 120, 96), [(126, 268), (144, 244), (162, 268)])
    cv.rect((84, 50, 36), (84, 452, 190, 96), radius=18)              # sofa
    cv.rect((104, 62, 42), (94, 438, 170, 44), radius=16)
    cv.rect((176, 84, 50), (150, 446, 46, 34), radius=8)              # cushion
    cv.line((66, 40, 30), (318, 318), (318, 548), 4)                  # floor lamp
    cv.ellipse((66, 40, 30), (300, 542, 36, 10))
    glow = make_glow(190, 210, (214, 150, 78), 1.7)
    cv.surf.blit(glow, (318 - 190, 300 - 210), special_flags=pygame.BLEND_RGB_ADD)
    cv.poly((255, 236, 184), [(296, 270), (340, 270), (350, 320), (286, 320)])
    fold = cv.layer()                                                 # sheer curtain
    for i, x in enumerate(range(60, 116, 8)):
        fold.rect((236, 200, 150, 150 if i % 2 == 0 else 96), (x, 108, 8, 486))
    cv.paste(fold)
    return cv


def build_lightmap() -> pygame.Surface:
    """Warm light falling on the balcony: multiplied into every foreground surface."""
    lm = pygame.Surface((SCREEN_W, SCREEN_H))
    lm.fill((0, 0, 0))

    def add(cx, cy, rx, ry, color, power=1.7):
        lm.blit(make_glow(rx, ry, color, power), (cx - rx, cy - ry),
                special_flags=pygame.BLEND_RGB_ADD)

    add(250, 540, 660, 430, (190, 132, 80))                           # light from the doors
    add(SCONCE_POS[0], SCONCE_POS[1] + 50, 400, 420, (220, 162, 96), 1.4)
    add(CHAIR_X - 20, 462, 430, 340, (176, 122, 76))                  # pool around the chair
    add(MINI_TREE_X, 584, 300, 230, (214, 156, 88))
    for x in range(WALL_W + 60, SCREEN_W, 150):
        add(x, RAIL_Y + 34, 170, 130, (112, 80, 54))
    return lm


def knit(cv: Canvas, base, light, dark, stitch: int = 20, row: int = 13) -> None:
    """Fill a canvas with chunky knit: columns of V stitches."""
    cv.rect(base, (0, 0, cv.w, cv.h))
    for x in range(-stitch, cv.w + stitch, stitch):
        cv.line(dark, (x, 0), (x, cv.h), 3)
        for y in range(-row, cv.h + row, row):
            cv.line(light, (x + 3, y), (x + stitch / 2, y + row - 2), 4.6)
            cv.line(light, (x + stitch - 3, y), (x + stitch / 2, y + row - 2), 4.6)


BLANKET = ((84, 198), (110, 187), (150, 191), (196, 185), (246, 189), (300, 185), (340, 193),
           (352, 214), (346, 246), (318, 254), (300, 262), (292, 300), (282, 318), (240, 311),
           (196, 322), (150, 313), (108, 322), (80, 310), (70, 270), (72, 226))
BLANKET_LIP = ((100, 216), (100, 203), (118, 197), (140, 202), (164, 196), (190, 201), (216, 197),
               (244, 202), (270, 196), (298, 201), (322, 197), (340, 204), (340, 216))
KNIT_BASE, KNIT_LIGHT, KNIT_DARK = (214, 198, 176), (244, 232, 214), (186, 168, 146)


def build_chair(scale: float):
    """Mid-century armchair, front on. Returns (chair, blanket lip drawn over the cat)."""
    cv = Canvas(440, 364, ss=2)
    wood, wood_hi, wood_dk = (134, 88, 58), (176, 122, 80), (92, 58, 40)
    teal, teal_hi, teal_dk = (46, 104, 110), (72, 138, 140), (34, 80, 88)
    floor = 352
    for sx in (-1, 1):                                    # back legs
        x = 220 + sx * 118
        cv.poly(wood_dk, [(x - 7, 262), (x + 7, 262), (x + sx * 8 + 4, floor - 4),
                          (x + sx * 8 - 3, floor - 4)])
    cv.rect(wood, (62, 6, 316, 204), radius=40)           # back frame and cushion
    cv.rect(teal, (70, 14, 300, 196), radius=34)
    cv.rect(teal_hi, (82, 21, 276, 20), radius=10)
    for x in (170, 270):
        cv.line(teal_dk, (x, 44), (x, 200), 3)
    shade = cv.layer()
    shade.ellipse((16, 34, 44, 96), (92, 116, 256, 112))
    cv.paste(shade)
    cv.rect(teal, (58, 190, 324, 66), radius=22)          # seat cushion
    cv.rect(teal_hi, (72, 194, 296, 11), radius=5)
    cv.rect(teal_dk, (62, 238, 316, 18), radius=9)
    cv.rect(wood, (50, 250, 340, 18), radius=5)           # seat rail
    cv.rect(wood_hi, (54, 252, 332, 4), radius=2)
    for sx in (-1, 1):                                    # front legs and arm paddles
        ax = 220 + sx * 178
        cv.poly(wood, [(ax - 9, 150), (ax + 9, 150), (ax + sx * 20 + 6, floor),
                       (ax + sx * 20 - 5, floor)])
        cv.poly(wood_hi, [(ax - 9, 150), (ax - 5, 150), (ax + sx * 20 - 1, floor),
                          (ax + sx * 20 - 5, floor)])
        cv.rect(wood, (ax - 34, 138, 68, 18), radius=9)
        cv.rect(wood_hi, (ax - 29, 140, 58, 5), radius=2)

    blanket = cv.layer()
    knit(blanket, KNIT_BASE, KNIT_LIGHT, KNIT_DARK)
    fold = blanket.layer()
    fold.stroke((120, 100, 84, 120), [(74, 258), (150, 262), (240, 258), (318, 256)], 7)
    fold.stroke((120, 100, 84, 150), [(292, 300), (282, 318), (240, 311), (196, 322), (150, 313),
                                      (108, 322), (80, 310)], 9)
    fold.ellipse((60, 44, 40, 90), (110, 190, 222, 34))   # the cat's shadow
    blanket.paste(fold)
    blanket.keep(BLANKET)
    cv.paste(blanket)

    lip = cv.layer()
    knit(lip, KNIT_BASE, KNIT_LIGHT, KNIT_DARK)
    edge = lip.layer()
    edge.stroke((255, 250, 238, 150), list(BLANKET_LIP[1:-1]), 3)
    lip.paste(edge)
    lip.keep(BLANKET_LIP)
    return cv.finish(scale), lip.finish(scale)


def build_cat(scale: float, override: pygame.Surface | None) -> list[list[pygame.Surface]]:
    """Sleeping ginger cat. Returns [normal, ear-twitch] lists of breathing frames."""
    w, h, ss = 260, 140, 2
    ginger, stripe, light = (236, 138, 58), (196, 96, 34), (250, 178, 100)
    cream, pink, ink = (252, 230, 200), (240, 150, 146), (104, 58, 34)

    if override is not None:
        body = Canvas(w, h, ss)
        img = pygame.transform.smoothscale(override, body.surf.get_size())
        body.surf.blit(img, (0, 0))
        fronts = [None, None]
    else:
        body = Canvas(w, h, ss)
        body.ellipse(ginger, (22, 44, 216, 92))
        detail = body.layer()
        detail.ellipse(light, (46, 46, 168, 46))
        detail.ellipse(ginger, (38, 58, 190, 60))
        for i in range(8):                                 # tabby stripes over the back
            a = math.radians(202 + i * 19)
            dx, dy = math.cos(a), math.sin(a)
            detail.stroke(stripe, [(130 + dx * 62, 92 + dy * 22),
                                   (130 + dx * 118, 92 + dy * 52)], 7)
        detail.ellipse(light, (26, 78, 96, 60))            # folded hind leg
        detail.ellipse(ginger, (34, 86, 92, 56))
        detail.stroke(stripe, [(52, 94), (64, 112)], 6)
        detail.stroke(stripe, [(74, 90), (84, 108)], 6)
        detail.keep_inside(body)
        body.paste(detail)

        fronts = []
        for twitch in (False, True):
            fr = Canvas(w, h, ss)
            tail = [(30, 102), (34, 118), (52, 129), (86, 133), (122, 132), (150, 128)]
            pts = []
            for i in range(len(tail) - 1):                 # tail wrapped round the front
                for k in range(8):
                    u = k / 8
                    pts.append((lerp(tail[i][0], tail[i + 1][0], u),
                                lerp(tail[i][1], tail[i + 1][1], u)))
            pts.append(tail[-1])
            for i, p in enumerate(pts):
                u = i / (len(pts) - 1)
                col = cream if u > 0.86 else (stripe if (i // 4) % 3 == 2 else ginger)
                fr.circle(col, p, lerp(10.5, 7.5, u))
            fr.ellipse(light, (138, 120, 40, 15))          # front paw under the chin
            fr.line(ink, (150, 127), (150, 133), 1.2)
            fr.line(ink, (160, 127), (160, 133), 1.2)
            left = [(152, 86), (156, 52), (180, 72)]
            right = [(190, 72), (214, 54), (214, 88)]
            if twitch:
                right = [(190, 72), (222, 60), (216, 90)]
            for ear in (left, right):
                fr.poly(ginger, ear)
                cxm = sum(p[0] for p in ear) / 3
                cym = sum(p[1] for p in ear) / 3
                fr.poly(pink, [(lerp(cxm, x, 0.55), lerp(cym, y, 0.55) + 2) for x, y in ear])
            fr.ellipse((214, 116, 44), (140, 70, 80, 62))  # shadow that lifts the head
            fr.ellipse(ginger, (146, 68, 74, 60))          # head
            for x0, x1 in ((170, 172), (178, 178), (186, 185)):
                fr.line(stripe, (x0, 70), (x1, 83), 3)
            fr.ellipse(cream, (164, 100, 40, 24))
            for ex in (168, 198):                          # closed eyes
                fr.stroke(ink, [(ex - 7, 96), (ex - 3, 99.5), (ex, 100.5), (ex + 3, 99.5),
                                (ex + 7, 96)], 2.2)
            fr.poly(pink, [(180.5, 105), (187.5, 105), (184, 109.5)])
            fr.stroke(ink, [(180, 115), (184, 112), (188, 115)], 1.3)
            fr.line(ink, (184, 109), (184, 112), 1.3)
            for sx in (-1, 1):                             # whiskers
                for dy in (-3, 3):
                    fr.line((255, 246, 232), (184 + sx * 12, 112), (184 + sx * 36, 112 + dy), 1.0)
            fronts.append(fr)

    out = []
    for front in fronts:
        frames = []
        for i in range(BREATH_FRAMES):
            e = i / (BREATH_FRAMES - 1)
            frame = Canvas(w, h, ss)
            bw, bh = body.surf.get_size()
            sw = int(round(bw * (1 + 0.012 * e)))
            sh = int(round(bh * (1 + CAT_BREATH_AMOUNT * e)))
            puffed = pygame.transform.smoothscale(body.surf, (sw, sh))
            anchor = int(136 * ss)                         # the cat's belly stays put
            frame.surf.blit(puffed, ((bw - sw) // 2, anchor - int(round(anchor * sh / bh))))
            if front is not None:
                frame.surf.blit(front.surf, (0, -int(round(1.6 * e * ss))))
            frames.append(frame.finish(scale))
        out.append(frames)
    return out


def build_table(scale: float) -> pygame.Surface:
    """Small three-legged side table with the mug of hot chocolate."""
    cv = Canvas(180, 260, ss=2)
    wood, wood_hi, wood_dk = (150, 100, 64), (190, 134, 86), (104, 66, 44)
    cv.poly(wood_dk, [(86, 110), (94, 110), (92, 250), (88, 250)])
    cv.poly(wood, [(52, 110), (64, 110), (30, 252), (22, 252)])
    cv.poly(wood, [(116, 110), (128, 110), (158, 252), (150, 252)])
    cv.ellipse(wood_dk, (14, 97, 152, 26))
    cv.ellipse(wood_hi, (14, 90, 152, 26))
    cv.ellipse(wood, (26, 94, 128, 16))
    plate = (236, 228, 214)
    cv.ellipse(plate, (112, 96, 44, 12))                   # plate of gingerbread
    cv.circle((160, 100, 58), (126, 99), 6)
    cv.circle((174, 112, 66), (140, 101), 6)
    red, rim = (188, 54, 52), (244, 232, 214)
    cv.circle(red, (114, 76), 14)                          # handle
    cv.circle((0, 0, 0, 0), (114, 76), 8)
    cv.rect(red, (66, 52, 46, 50), radius=9)               # mug
    cv.rect(scale_color(red, 0.8), (98, 56, 10, 42), radius=5)
    cv.rect(rim, (66, 82, 46, 5))
    cv.poly(rim, [(89, 60), (82, 76), (96, 76)])
    cv.ellipse(rim, (64, 45, 50, 15))
    cv.ellipse((98, 60, 44), (68, 47, 42, 10))             # hot chocolate
    cv.ellipse((252, 248, 240), (76, 47, 11, 6))           # marshmallows
    cv.ellipse((252, 248, 240), (90, 49, 10, 6))
    return cv.finish(scale)


MINI_TREE_BULBS = ((74, 62), (95, 72), (64, 98), (86, 104), (107, 110), (54, 136), (76, 142),
                   (99, 146), (121, 148), (44, 172), (67, 177), (92, 180), (117, 177), (138, 171))


def build_mini_tree(scale: float) -> pygame.Surface:
    """Minimalist tabletop tree: two-tone triangles and geometric ornaments."""
    cv = Canvas(170, 250, ss=2)
    cv.rect((104, 70, 46), (80, 178, 10, 22))
    cv.poly((184, 98, 60), [(56, 200), (114, 200), (106, 244), (64, 244)])
    cv.rect((212, 126, 80), (52, 194, 66, 10), radius=3)
    cv.rect((150, 76, 48), (60, 222, 50, 4))
    light, dark = (50, 132, 104), (30, 96, 80)
    for apex, base, hw in ((126, 190, 70), (90, 156, 57), (54, 120, 44), (22, 84, 30)):
        cv.poly(light, [(85, apex), (85 - hw, base), (85, base)])
        cv.poly(dark, [(85, apex), (85 + hw, base), (85, base)])
    cv.stroke((22, 64, 54), list(MINI_TREE_BULBS), 1.2)
    cream = (252, 240, 214)
    for x, y, shape, col in ((70, 78, "o", BURNT_ORANGE), (100, 96, "d", cream),
                             (60, 114, "t", AMBER), (112, 128, "o", MINT),
                             (82, 126, "d", BURNT_ORANGE), (46, 152, "o", cream),
                             (124, 164, "t", AMBER), (88, 162, "o", BURNT_ORANGE),
                             (60, 184, "d", MINT), (108, 184, "o", cream)):
        if shape == "o":
            cv.circle(col, (x, y), 5)
        elif shape == "d":
            cv.poly(col, [(x, y - 7), (x + 5, y), (x, y + 7), (x - 5, y)])
        else:
            cv.poly(col, [(x, y - 6), (x + 6, y + 5), (x - 6, y + 5)])
    cv.poly((255, 204, 92), star_points(85, 18, 14, 6))
    return cv.finish(scale)


def build_train(scale: float):
    """Sleigh-like monorail heading right. Returns (body, lit windows overlay)."""
    cv = Canvas(*TRAIN_CANVAS, ss=2)
    glow = Canvas(*TRAIN_CANVAS, ss=2)
    red, skirt, cream, gold = (192, 52, 48), (62, 42, 50), (244, 230, 204), (236, 186, 84)
    car_w, gap, n, x0, y0, hgt = 140, 6, 4, 6, 8, 24
    for i in range(n):
        x = x0 + i * (car_w + gap)
        if i == 0:
            cv.poly(red, [(x + 30, y0), (x + car_w, y0), (x + car_w, y0 + hgt), (x + 4, y0 + hgt),
                          (x, y0 + hgt - 6), (x + 8, y0 + 8)])
        elif i == n - 1:
            cv.poly(red, [(x, y0), (x + car_w - 30, y0), (x + car_w - 8, y0 + 8),
                          (x + car_w, y0 + hgt - 6), (x + car_w - 4, y0 + hgt), (x, y0 + hgt)])
        else:
            cv.rect(red, (x, y0, car_w, hgt), radius=5)
        if i:
            cv.rect(skirt, (x - gap, y0 + 6, gap, hgt - 10))
        cv.rect(skirt, (x + 6, y0 + hgt - 5, car_w - 12, 5))
        cv.rect(cream, (x + 12, y0 + 14.5, car_w - 24, 2.5))
        first = x + (34 if i == 0 else 14)
        last = x + car_w - (40 if i == n - 1 else 22)
        for wx in range(first, last, 20):
            cv.rect((40, 44, 62), (wx, y0 + 4, 14, 8), radius=2)
            glow.rect((255, 216, 144, 255), (wx, y0 + 4, 14, 8), radius=2)
    for end, sx in ((x0, -1), (x0 + n * (car_w + gap) - gap, 1)):   # sleigh-runner curls
        cv.stroke(gold, [(end - sx * 26, y0 + hgt + 1), (end + sx * 2, y0 + hgt + 1),
                         (end + sx * 7, y0 + hgt - 5)], 2.2)
    glow.circle((255, 246, 214, 255), (x0 + n * (car_w + gap) - gap - 6, y0 + 15), 3)
    return cv.finish(scale), glow.finish(scale)


def draw_reindeer(cv: Canvas, x: float, y: float, phase: float, body, lead: bool) -> None:
    dark = scale_color(body, 0.7)
    antler = lerp_color(body, (255, 236, 200), 0.6)
    y += 1.6 * math.sin(phase)

    def leg(hx, hy, a, bend, col):
        kx, ky = hx + math.sin(a) * 10, hy + math.cos(a) * 10
        fx, fy = kx + math.sin(a + bend) * 10, ky + math.cos(a + bend) * 10
        cv.stroke(col, [(hx, hy), (kx, ky), (fx, fy)], 3.2)
        cv.circle((44, 32, 30), (fx, fy), 1.9)

    for off, col in ((0.6, dark), (0.0, body)):            # far pair of legs, then near pair
        front = 0.78 * math.sin(phase + off)
        rear = 0.78 * math.sin(phase + off + math.pi)
        leg(x + 14, y + 5, front, -0.35 + 0.5 * math.sin(phase + off + 0.8), col)
        leg(x - 15, y + 5, rear, 0.35 + 0.5 * math.sin(phase + off + 0.8 + math.pi), col)
    cv.ellipse(body, (x - 23, y - 9, 46, 18))
    cv.circle(body, (x + 16, y - 2), 9)
    cv.circle(body, (x - 17, y - 1), 9)
    cv.circle((250, 240, 224), (x - 25, y - 5), 3.5)
    cv.poly(body, [(x + 10, y - 4), (x + 24, y - 24), (x + 33, y - 20), (x + 24, y + 2)])
    cv.ellipse(body, (x + 24, y - 29, 20, 12))
    cv.poly(body, [(x + 27, y - 28), (x + 22, y - 35), (x + 31, y - 30)])
    cv.stroke(antler, [(x + 31, y - 29), (x + 28, y - 40), (x + 23, y - 48)], 2.0)
    cv.stroke(antler, [(x + 28, y - 40), (x + 35, y - 45)], 2.0)
    cv.stroke(antler, [(x + 29, y - 35), (x + 36, y - 38)], 2.0)
    cv.stroke((206, 48, 50), [(x + 13, y - 10), (x + 22, y + 1)], 3.5)
    cv.circle((240, 196, 90), (x + 19, y + 2), 2.2)
    cv.circle((255, 64, 52) if lead else (58, 40, 34), (x + 45, y - 22), 3.2 if lead else 2.6)


def draw_santa(cv: Canvas, phase: float) -> None:
    """Sleigh, Santa and four pairs of reindeer, flying right."""
    deer = ((196, 77), (270, 71), (344, 65), (418, 59))
    brown = (144, 98, 64)
    cv.stroke((70, 44, 30), [(118, 66)] + [(dx + 16, dy - 8) for dx, dy in deer], 1.4)
    for i, (dx, dy) in enumerate(deer):                    # far-side animals first
        draw_reindeer(cv, dx + 7, dy - 6, phase + i * 1.1 + 1.5, scale_color(brown, 0.72), False)
    for i, (dx, dy) in enumerate(deer):
        draw_reindeer(cv, dx, dy, phase + i * 1.1, brown, i == len(deer) - 1)
    gold, red, white = (236, 186, 84), (202, 44, 48), (248, 246, 242)
    cv.stroke(gold, [(16, 110), (118, 110), (134, 102), (140, 90), (134, 82), (126, 85)], 3)
    cv.stroke(gold, [(40, 110), (44, 98)], 2.5)
    cv.stroke(gold, [(100, 110), (98, 98)], 2.5)
    sack = (136, 98, 64)
    cv.circle(sack, (48, 62), 21)
    cv.poly(sack, [(36, 50), (44, 33), (56, 37), (58, 52)])
    cv.ellipse(red, (64, 44, 36, 44))                      # Santa
    cv.rect(white, (64, 78, 36, 8), radius=4)
    cv.rect((40, 34, 40), (66, 68, 32, 5))
    cv.circle((242, 200, 166), (92, 42), 9)
    cv.ellipse(white, (88, 44, 16, 16))
    cv.poly(red, [(84, 38), (100, 36), (72, 22 + 1.5 * math.sin(phase))])
    cv.stroke(white, [(83, 39), (101, 37)], 3.5)
    cv.circle(white, (71, 22 + 1.5 * math.sin(phase)), 4)
    cv.stroke(red, [(88, 58), (104, 66), (118, 64)], 7)
    cv.circle((40, 34, 40), (119, 64), 3.5)
    cv.poly(red, [(18, 72), (30, 100), (112, 100), (132, 74), (120, 72), (108, 86), (44, 86),
                  (36, 70)])
    cv.stroke(gold, [(30, 100), (112, 100)], 2.2)
    cv.stroke(gold, [(18, 72), (36, 70)], 2.5)
    cv.stroke(gold, [(120, 72), (132, 74)], 2.5)


def build_santa_frames(scale: float, override: pygame.Surface | None) -> list[pygame.Surface]:
    if override is not None:
        w = max(1, int(round(SANTA_CANVAS[0] * scale)))
        h = max(1, int(round(w * override.get_height() / max(1, override.get_width()))))
        return [pygame.transform.smoothscale(override, (w, h))]
    frames = []
    for f in range(SANTA_FRAMES):
        cv = Canvas(*SANTA_CANVAS, ss=2)
        draw_santa(cv, math.tau * f / SANTA_FRAMES)
        frames.append(cv.finish(scale))
    return frames


class Piece:
    """A foreground surface painted in daylight colours, plus its re-lit result."""

    __slots__ = ("albedo", "lit", "glow", "pos", "out")

    def __init__(self, albedo: pygame.Surface, pos: tuple[int, int]) -> None:
        self.albedo = albedo
        self.pos = pos
        self.lit = None          # albedo multiplied by the warm lightmap
        self.glow = None         # self-lit overlay (e.g. train windows)
        self.out = albedo


# ------------------------------------------------------------------ the app

class Christmas26:
    def __init__(self, fullscreen: bool, fps_cap: int, dev: bool, win_scale: float,
                 speed: float, detail: str, render_scale: float, seed: int | None,
                 max_frames: int, screenshot: str | None,
                 clock: float | None, clock_speed: float,
                 santa: bool, santa_interval: tuple[float, float], santa_speed: float,
                 santa_size: float, train: bool, train_interval: float,
                 near_snow: bool, far_snow: bool, reflections: bool, steam: bool) -> None:
        pygame.init()
        self.seed = seed if seed is not None else random.randrange(1 << 30)
        self.rng = random.Random(self.seed)
        self.speed = max(0.05, speed)
        self.max_frames = max_frames
        self.screenshot = screenshot
        self.preset = DETAIL_PRESETS[detail]
        self.santa_enabled = santa
        self.santa_interval = santa_interval
        self.santa_speed = max(20.0, santa_speed)
        self.santa_size = clamp(santa_size, 0.3, 3.0)
        self.train_enabled = train
        self.train_interval = max(1.0, train_interval)
        self.near_snow_enabled = near_snow
        self.far_snow_enabled = far_snow
        self.reflections_enabled = reflections
        self.steam_enabled = steam

        rs = clamp(render_scale, 0.3, 1.0)
        self.rs = rs
        self.rw = max(1, int(SCREEN_W * rs))
        self.rh = max(1, int(SCREEN_H * rs))

        if dev:
            win = (max(1, int(SCREEN_W * win_scale)), max(1, int(SCREEN_H * win_scale)))
            self.screen = pygame.display.set_mode(win, pygame.RESIZABLE)
            pygame.display.set_caption("Christmas 2026 (dev - Esc to quit)")
        else:
            flags = pygame.NOFRAME
            if fullscreen:
                flags |= pygame.FULLSCREEN
            self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)
            pygame.display.set_caption("Christmas 2026")
            pygame.mouse.set_visible(False)
        self.smooth = bool(self.preset["smooth"]) or dev

        if self.screen.get_size() == (self.rw, self.rh):
            self.frame = self.screen
        else:
            self.frame = pygame.Surface((self.rw, self.rh))

        self.clock = pygame.time.Clock()
        self.fps_cap = fps_cap
        self.running = True
        self.t = 0.0                         # animation time (scaled by --speed)
        self.real_t = 0.0                    # wall time since start

        # Scene clock: follows the system clock unless pinned or sped up.
        self.follow_system = clock is None and clock_speed == 1.0
        if clock is None:
            now = datetime.datetime.now()
            clock = now.hour + now.minute / 60.0 + now.second / 3600.0
        self.clock_base = clock
        self.clock_speed = clock_speed
        self.hour = clock

        self._solid = pygame.Surface((self.rw, self.rh))
        self._build_scene()

        self.light = lighting_at(self.hour)
        for win in self.windows:
            win.lit = win.wants_light(self.hour)
        self._job = None
        for _ in self._relight_steps(self.light):
            pass

        rng = self.rng
        self.clock_timer = 0.0
        self.window_cursor = 0
        self.santa = None
        self.santa_timer = rng.uniform(*self.santa_interval)
        self.sparkles: list[list[float]] = []
        self.train = None
        self.train_timer = min(6.0, self.train_interval)
        self.train_dir = rng.choice((-1, 1))
        self.twitch_timer = rng.uniform(*CAT_TWITCH_INTERVAL)
        self.twitch_t = -1.0

    # ---------------------------------------------------------------- helpers

    def S(self, v: float) -> int:
        return int(round(v * self.rs))

    def _fit(self, surf: pygame.Surface) -> pygame.Surface:
        """Scale a full-resolution surface to the render resolution."""
        if self.rs == 1.0:
            return surf
        w, h = surf.get_size()
        return pygame.transform.smoothscale(
            surf, (max(1, int(round(w * self.rs))), max(1, int(round(h * self.rs)))))

    def _tint(self, surf: pygame.Surface, color, flag: int = pygame.BLEND_RGB_MULT) -> None:
        """Multiply (or add) a flat colour into a surface, keeping its alpha.

        A blit from a solid surface is roughly 25x faster than Surface.fill
        with a blend flag, which matters for the full-width layers.
        """
        rect = surf.get_rect()
        self._solid.fill(color, rect)
        surf.blit(self._solid, (0, 0), rect, flag)

    def _piece(self, albedo: pygame.Surface, x: float, y: float, gain: float = 1.0) -> Piece:
        """Wrap a render-resolution surface and pre-multiply it by the warm lightmap.

        ``gain`` below 1 weakens the warm light for things further from the lamps.
        """
        piece = Piece(albedo, (self.S(x), self.S(y)))
        lit = albedo.copy()
        lit.blit(self.lightmap, (0, 0), pygame.Rect(piece.pos, albedo.get_size()),
                 pygame.BLEND_RGB_MULT)
        if gain < 1.0:
            v = int(255 * gain)
            self._tint(lit, (v, v, v))
        piece.lit = lit
        return piece

    def _light_piece(self, piece: Piece, light: Light, ambient=None,
                     rle: bool = False) -> pygame.Surface:
        out = piece.albedo.copy()
        self._tint(out, ambient or light.ambient)
        if piece.lit is not None:
            k = int(255 * light.lights)
            if k > 4:
                warm = piece.lit.copy()
                self._tint(warm, (k, k, k))
                out.blit(warm, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        if piece.glow is not None:
            k = int(255 * clamp(0.3 + 0.7 * light.night, 0.0, 1.0))
            glow = piece.glow.copy()
            self._tint(glow, (k, k, k))
            out.blit(glow, (0, 0))
        if rle:
            out.set_alpha(255, pygame.RLEACCEL)
        return out

    # ------------------------------------------------------------ scene build

    def _build_scene(self) -> None:
        S, rs, rng, preset = self.S, self.rs, self.rng, self.preset
        grain_rng = random.Random(self.seed ^ 0x6A1)
        grain_add = make_grain(256, 11, grain_rng)
        grain_sub = make_grain(256, 11, grain_rng)
        self.grain_add = make_grain(256, 6, grain_rng)
        self.grain_sub = make_grain(256, 5, grain_rng)

        def grained(surf: pygame.Surface) -> pygame.Surface:
            tile_blend(surf, grain_add, pygame.BLEND_RGB_ADD)
            tile_blend(surf, grain_sub, pygame.BLEND_RGB_SUB)
            return surf

        # --- City: two baked layers plus the windows that can switch on and off.
        # Each part has its own random stream so --seed gives the same city
        # whatever the detail preset.
        far_wins: list[Win] = []
        near_wins: list[Win] = []
        far_cv, tree_lights, star = build_far_city(random.Random(self.seed ^ 0xC17), far_wins,
                                                   int(preset["tree_lights"]))
        near_cv = build_near_city(random.Random(self.seed ^ 0x4EA), near_wins)
        deco_rng = random.Random(self.seed ^ 0xBA1)
        windows = visible_windows(far_wins, far_cv.surf, near_cv.surf)
        windows += visible_windows(near_wins, near_cv.surf, None)
        band = pygame.Rect(0, CITY_Y0, SCREEN_W, CITY_Y1 - CITY_Y0)
        self.far_albedo = self._fit(grained(far_cv.surf).subsurface(band).copy())
        self.near_albedo = self._fit(grained(near_cv.surf).subsurface(band).copy())
        self.city_pos = (0, S(CITY_Y0))
        self.city_rect = pygame.Rect(self.city_pos, self.far_albedo.get_size())
        del far_cv, near_cv

        sprite_cache: dict = {}
        for win in windows:
            x, y, ww, wh = win.rect
            win.rect = pygame.Rect(S(x), S(y), max(1, S(ww)), max(1, S(wh)))
            if win.near and ww >= 16:
                key = win.rect.size
                if key not in sprite_cache:
                    sprite_cache[key] = build_window_sprites(*key)
                if rng.random() < 0.6:
                    win.sprite = rng.choice(sprite_cache[key])
        self.windows = windows
        tv_pool = [w for w in windows if w.near and w.rect.width >= 4 and w.on_h < w.bed_h]
        self.tv_windows = rng.sample(tv_pool, min(len(tv_pool), int(preset["tv_windows"])))
        for win in self.tv_windows:
            win.tv = True
            win.sprite = None

        # --- Sky pieces.
        hy = S(HORIZON_Y)
        self.stars = build_stars(self.rw, hy, rs, random.Random(self.seed ^ 0x57A))
        self.clouds = self._fit(build_clouds(random.Random(self.seed ^ 0xC10)).surf)
        self.twinklers = []
        for _ in range(int(preset["twinklers"])):
            self.twinklers.append((rng.randrange(S(WALL_W), self.rw), rng.randrange(0, S(190)),
                                   rng.uniform(0.7, 2.4), rng.uniform(0, math.tau),
                                   1 if rs < 0.7 else 2))

        # --- Balcony: wall, floor and railing glass are baked into the background.
        self.lightmap = self._fit(build_lightmap())
        wall_cv, sheen_cv = build_wall(deco_rng)
        self.wall = self._piece(self._fit(grained(wall_cv.surf)).convert(), 0, 0)
        self.pane_sheen = self._fit(sheen_cv.surf)
        self.interior = self._fit(grained(build_interior().surf)).convert()
        self.panes = [pygame.Rect(S(x), S(y), S(w), S(h)) for x, y, w, h in DOOR_PANES]
        self.sconce_glow = make_glow(S(150), S(170), (150, 108, 60), 1.6)
        self.floor = self._piece(self._fit(grained(build_floor(deco_rng).surf)).convert(),
                                 0, FLOOR_Y)
        glass_cv, front_cv, rail_top = build_railing(deco_rng)
        self.rail_glass = Piece(self._fit(glass_cv.surf), (S(WALL_W), S(rail_top)))
        self.rail_glass_rect = pygame.Rect(self.rail_glass.pos, self.rail_glass.albedo.get_size())
        self.rail_front = self._piece(self._fit(grained(front_cv.surf)), WALL_W, rail_top, 0.4)

        # --- Furniture and the cat: drawn every frame, in front of the far snow.
        chair, lip = build_chair(rs)
        chair_xy = (CHAIR_X - 220, FURNITURE_FLOOR_Y - 352)
        self.chair = self._piece(chair, *chair_xy)
        self.lip = self._piece(lip, *chair_xy)
        cat_xy = (CHAIR_X - 124, FURNITURE_FLOOR_Y - 352 + 206 - 136)
        cat_sets = build_cat(rs, load_optional_image("cat.png"))
        self.cat = [[self._piece(f, *cat_xy) for f in frames] for frames in cat_sets]
        self.table = self._piece(build_table(rs), TABLE_X - 90, FURNITURE_FLOOR_Y - 252)
        self.steam_origin = (S(TABLE_X - 1), S(FURNITURE_FLOOR_Y - 252 + 46))
        tree_xy = (MINI_TREE_X - 85, FURNITURE_FLOOR_Y - 244)
        self.mini_tree = self._piece(build_mini_tree(rs), *tree_xy)
        self.live = [self.rail_front, self.chair, self.lip, self.table, self.mini_tree]
        self.live += [p for frames in self.cat for p in frames]

        # --- Monorail.
        body, glow = build_train(rs)
        self.train_piece = Piece(body, (0, S(TRACK_Y - TRAIN_BOTTOM)))
        self.train_piece.glow = glow
        self.train_sprites = [body, body]
        self.headlight = make_glow(S(46), S(22), (150, 132, 96), 1.6)

        # --- Santa.
        santa_scale = SANTA_BASE_SCALE * self.santa_size * rs
        self.santa_albedo = build_santa_frames(santa_scale, load_optional_image("santa.png"))
        self.santa_glow = glow_levels(make_glow(S(130 * self.santa_size), S(56 * self.santa_size),
                                                (64, 50, 28), 1.8))
        self.nose_glow = glow_levels(make_glow(S(13 * self.santa_size), S(13 * self.santa_size),
                                               (255, 70, 50), 1.5))
        self.santa_anchor = (SANTA_NOSE[0] / SANTA_CANVAS[0], SANTA_NOSE[1] / SANTA_CANVAS[1],
                             SANTA_REAR[0] / SANTA_CANVAS[0], SANTA_REAR[1] / SANTA_CANVAS[1])

        # --- Fairy lights: railing string, tabletop tree and the city tree.
        self.bulb_glow = [glow_levels(make_glow(S(26), S(26), scale_color(c, 0.6), 1.9))
                          for c in BULB_COLORS]
        self.tiny_glow = [glow_levels(make_glow(S(15), S(15), scale_color(c, 0.6), 1.8))
                          for c in BULB_COLORS]
        self.bulb_core = [self._bulb_cores(c, 5.0) for c in BULB_COLORS]
        self.tiny_core = [self._bulb_cores(c, 3.4) for c in BULB_COLORS]
        self.bulbs = []
        step = int(preset["bulb_step"])
        for i, x in enumerate(range(WALL_W + 22, SCREEN_W, step)):
            color = i % len(BULB_COLORS)
            self.bulbs.append((S(x), S(swag_y(x) + 5), color, rng.uniform(0, math.tau),
                               rng.uniform(0.5, 1.5)))
        self.mini_bulbs = []
        for i, (bx, by) in enumerate(MINI_TREE_BULBS):
            self.mini_bulbs.append((S(tree_xy[0] + bx), S(tree_xy[1] + by), i % len(BULB_COLORS),
                                    rng.uniform(0, math.tau), rng.uniform(0.6, 1.7)))
        self.tree_dots = [glow_levels(make_glow(max(2, S(6)), max(2, S(6)), c, 1.1), 0.8)
                          for c in TREE_LIGHT_COLORS]
        # Only the lights that are above the railing and not hidden by a nearer roof.
        self.tree_lights = []
        near_w, near_h = self.near_albedo.get_size()
        for x, y, group in tree_lights:
            px = min(near_w - 1, S(x))
            py = min(near_h - 1, max(0, S(y) - self.city_pos[1]))
            if y < RAIL_Y - 24 and self.near_albedo.get_at((px, py))[3] == 0:
                self.tree_lights.append((S(x), S(y), group, rng.uniform(0, math.tau)))
        self.star_pos = (S(star[0]), S(star[1]))
        self.star_glow = glow_levels(make_glow(S(34), S(34), (255, 214, 120), 1.7))
        self.tree_halo = None
        if preset["halo"]:
            self.tree_halo = glow_levels(make_glow(S(170), S(210), (58, 46, 34), 1.6))
        self.tree_center = (S(CITY_TREE_X), S((CITY_TREE_TOP + CITY_TREE_BASE) // 2))

        # --- Reflections drifting on the door glass.
        # Soft colour streaks plus a row of small dots: the fairy-light string
        # mirrored in the panes, swaying slowly.
        self.refl_sprites = []
        for color in (MINT, AMBER, BURNT_ORANGE):
            sizes = []
            for rx, ry in ((30, 110), (44, 150), (22, 76)):
                sizes.append(glow_levels(make_glow(S(rx), S(ry), scale_color(color, 0.5), 1.6)))
            self.refl_sprites.append(sizes)
        self.reflections = []
        for i in range(int(preset["reflections"])):
            pane = self.panes[i % len(self.panes)]
            self.reflections.append({
                "pane": pane, "color": i % 3, "size": rng.randrange(3),
                "x": rng.uniform(pane.left + pane.width * 0.2, pane.right - pane.width * 0.2),
                "y": rng.uniform(pane.top + pane.height * 0.15, pane.bottom - pane.height * 0.25),
                "ax": S(rng.uniform(14, 44)), "ay": S(rng.uniform(20, 70)),
                "wx": rng.uniform(0.13, 0.34), "wy": rng.uniform(0.09, 0.25),
                "px": rng.uniform(0, math.tau), "py": rng.uniform(0, math.tau),
                "rate": rng.uniform(0.35, 0.9), "phase": rng.uniform(0, math.tau),
            })
        self.reflections.sort(key=lambda r: r["pane"].left)
        self.refl_dots = []
        for pane in self.panes:
            n = max(3, int(preset["reflections"]) // 2 + 2)
            for i in range(n):
                u = (i + 0.5) / n
                self.refl_dots.append((
                    pane, pane.left + pane.width * u,
                    pane.top + pane.height * (0.52 + 0.1 * 4 * u * (1 - u)),
                    (i + (1 if pane is self.panes[0] else 3)) % len(BULB_COLORS),
                    rng.uniform(0, math.tau), rng.uniform(0.5, 1.5)))

        # --- Snow: scrolling colour-keyed layers far away, soft sprites up close.
        self.snow_clip = pygame.Rect(S(WALL_W), 0, self.rw - S(WALL_W), S(FLOOR_Y))
        self.snow_layers = []
        for i in range(int(preset["snow_layers"])):
            size, count, fall, sway, bright = SNOW_LAYERS[i]
            tw, th = S(1070 + i * 53), S(520 + i * 41)
            flakes = [(rng.randrange(tw), rng.randrange(th)) for _ in range(count)]
            self.snow_layers.append({
                "flakes": flakes, "px": max(1, S(size)), "size": (tw, th), "bright": bright,
                "tile": None, "fall": fall * rs, "sway": sway * rs,
                "rate": rng.uniform(0.18, 0.4), "phase": rng.uniform(0, math.tau),
                "drift": rng.uniform(-9.0, 9.0) * rs, "x": rng.uniform(0, tw),
                "y": rng.uniform(0, th),
            })
        self.flake_sprites = [make_soft(S(r), S(r), (250, 252, 255), a, 1.3)
                              for r, a in ((7, 150), (10, 132), (14, 112), (18, 96), (23, 82))]
        self.near_flakes = []
        for _ in range(int(preset["near_flakes"])):
            idx = rng.randrange(len(self.flake_sprites))
            self.near_flakes.append([
                rng.uniform(0, self.rw), rng.uniform(-self.rh * 0.1, self.rh),
                rng.uniform(26, 58) * rs * (0.8 + 0.1 * idx), rng.uniform(14, 40) * rs,
                rng.uniform(0.25, 0.7), rng.uniform(0, math.tau), idx,
            ])

        # --- Steam from the mug.
        self.steam_sprites = [make_soft(S(6 + i * 3), S(11 + i * 4), (238, 234, 230), 150, 1.5)
                              for i in range(6)]
        self.steam = []
        n_steam = int(preset["steam"])
        for i in range(n_steam):
            wisp = self._new_wisp()
            wisp[0] = wisp[1] * i / n_steam
            self.steam.append(wisp)

    def _bulb_cores(self, color, radius: float) -> list[pygame.Surface]:
        cores = []
        size = int(radius * 2 + 4)
        for i in range(LEVELS):
            k = i / (LEVELS - 1)
            cv = Canvas(size, size, ss=3)
            cv.circle(scale_color(color, 0.42 + 0.58 * k), (size / 2, size / 2), radius)
            cv.circle(lerp_color(scale_color(color, 0.5), (255, 255, 248), 0.25 + 0.6 * k),
                      (size / 2, size / 2), radius * 0.52)
            cores.append(cv.finish(self.rs))
        return cores

    def _new_wisp(self) -> list[float]:
        rng = self.rng
        # age, life, rise px/s, sway px, sway rate, phase, x drift px/s
        return [0.0, rng.uniform(3.2, 4.8), rng.uniform(26, 38) * self.rs,
                rng.uniform(8, 20) * self.rs, rng.uniform(1.0, 1.9), rng.uniform(0, math.tau),
                rng.uniform(-3, 5) * self.rs]

    def _unlock(self, *surfaces: pygame.Surface | None) -> None:
        """Defensively clear any outstanding SDL locks before blitting.

        Some Linux / Wayland pygame paths can leave a surface locked across
        frames. Unlocking here is harmless when the surface is already free
        and avoids ``pygame.error: Surfaces must not be locked during blit``.
        """
        for surf in surfaces:
            while surf is not None and surf.get_locked():
                surf.unlock()

    # --------------------------------------------------------------- lighting

    def _glass_color(self, win: Win, light: Light) -> tuple[int, int, int]:
        if win.near:
            return mul_color(win.glass, light.ambient)
        return add_color(mul_color(win.glass, scale_color(light.ambient, 1 - FAR_HAZE)),
                         scale_color(light.hor, FAR_HAZE))

    def _draw_window(self, win: Win, surf: pygame.Surface, rect: pygame.Rect,
                     light: Light) -> None:
        if not win.lit:
            surf.fill(self._glass_color(win, light), rect)
        elif win.tv:
            surf.fill(win.tv_color, rect)
        elif win.sprite is not None:
            surf.blit(win.sprite, rect)
        else:
            surf.fill(win.color, rect)

    def _paint_window(self, win: Win) -> None:
        """Repaint one window into the baked layers after it changes state."""
        light = self.light
        local = win.rect.move(-self.city_pos[0], -self.city_pos[1])
        self._draw_window(win, self.city_out, local, light)
        if win.near:
            self._draw_window(win, self.near_out, local, light)
        self._draw_window(win, self.bg, win.rect, light)
        over = win.rect.clip(self.rail_glass_rect)
        if over.width and over.height:           # put the railing glass back on top
            self.bg.blit(self.rail_glass_out, over.topleft,
                         over.move(-self.rail_glass_rect.left, -self.rail_glass_rect.top))

    def _paint_sky(self, bg: pygame.Surface, light: Light) -> None:
        hy = self.S(HORIZON_Y)
        mid_y = max(1, int(hy * 0.55))
        w = self.rw
        for y in range(hy):
            if y < mid_y:
                c = lerp_color(light.top, light.mid, y / mid_y)
            else:
                c = lerp_color(light.mid, light.hor, (y - mid_y) / max(1, hy - mid_y))
            bg.fill(c, (0, y, w, 1))
        bg.fill(light.hor, (0, hy, w, self.rh - hy))

    def _paint_sky_detail(self, bg: pygame.Surface, light: Light) -> None:
        if light.night > 0.08:
            stars = self.stars.copy()
            v = int(255 * light.night ** 2)
            self._tint(stars, (v, v, v))
            bg.blit(stars, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
        clouds = self.clouds.copy()
        self._tint(clouds, lerp_color(lerp_color(light.mid, light.hor, 0.6), (255, 255, 255), 0.12))
        bg.blit(clouds, (0, 0))

    def _paint_door(self, wall: pygame.Surface, light: Light) -> None:
        """Room behind the glass, sky reflection, sheen and the wall sconce."""
        S = self.S
        room = self.interior.copy()
        v = int(255 * clamp(light.interior, 0.0, 1.0))
        self._tint(room, (v, v, v))
        reflection = scale_color(light.mid, lerp(0.42, 0.18, light.night))   # sky in the glass
        for pane in self.panes:
            wall.blit(room, pane.topleft, pane)
            self._solid.fill(reflection, pane)
            wall.blit(self._solid, pane.topleft, pane, pygame.BLEND_RGB_ADD)
        wall.blit(self.pane_sheen, (0, 0))
        k = clamp(0.2 + 0.8 * light.night, 0.0, 1.0)
        sx, sy = SCONCE_POS
        glow = dimmed(self.sconce_glow, k)
        wall.blit(glow, glow.get_rect(center=(S(sx), S(sy))), special_flags=pygame.BLEND_RGB_ADD)
        shade = lerp_color(mul_color((226, 220, 208), light.ambient), SCONCE_COLOR, k)
        pygame.draw.polygon(wall, shade, [(S(sx - 11), S(sy - 10)), (S(sx + 11), S(sy - 10)),
                                          (S(sx + 7), S(sy + 12)), (S(sx - 7), S(sy + 12))])

    def _render_snow_tiles(self, light: Light) -> None:
        day = 1.0 - light.night
        for layer in self.snow_layers:
            tile = pygame.Surface(layer["size"])
            tile.fill((255, 0, 255))
            color = scale_color((232, 238, 250), layer["bright"] * lerp(0.9, 1.0, day))
            px = layer["px"]
            for x, y in layer["flakes"]:
                tile.fill(color, (x, y, px, px))
            tile.set_colorkey((255, 0, 255), pygame.RLEACCEL)
            layer["tile"] = tile

    def _relight_steps(self, light: Light):
        """Re-light every baked surface for ``light``, one cheap step per frame.

        Nothing visible changes until the final step swaps the new surfaces in,
        so a re-light never shows a half-updated scene.
        """
        ambient = light.ambient
        bg = pygame.Surface((self.rw, self.rh))
        self._paint_sky(bg, light)
        yield
        self._paint_sky_detail(bg, light)
        yield

        far = self.far_albedo.copy()
        self._tint(far, scale_color(ambient, 1 - FAR_HAZE))
        self._tint(far, scale_color(light.hor, FAR_HAZE), pygame.BLEND_RGB_ADD)
        yield
        near = self.near_albedo.copy()
        self._tint(near, ambient)
        yield

        snapshot = []
        ox, oy = self.city_pos
        for win in self.windows:
            snapshot.append(win.lit)
            if win.lit:
                self._draw_window(win, near if win.near else far, win.rect.move(-ox, -oy), light)
        yield
        far.blit(near, (0, 0))                   # "far" now holds the whole city
        yield
        bg.blit(far, self.city_pos)
        yield

        wall = self._light_piece(self.wall, light)
        self._paint_door(wall, light)
        bg.blit(wall, (0, 0))
        yield
        bg.blit(self._light_piece(self.floor, light), self.floor.pos)
        rail_glass = self.rail_glass.albedo.copy()
        self._tint(rail_glass, ambient)
        bg.blit(rail_glass, self.rail_glass.pos)
        tile_blend(bg, self.grain_add, pygame.BLEND_RGB_ADD)
        tile_blend(bg, self.grain_sub, pygame.BLEND_RGB_SUB)
        yield

        outs = []
        for i, piece in enumerate(self.live):
            outs.append(self._light_piece(piece, light, rle=True))
            if i % 8 == 7:
                yield
        train_light = lerp_color(ambient, (255, 255, 255), 0.18)
        train = self._light_piece(self.train_piece, light, train_light, rle=True)
        train_flip = pygame.transform.flip(train, True, False)
        train_flip.set_alpha(255, pygame.RLEACCEL)
        yield

        # Commit: swap everything in at once.
        self.bg = bg
        self.city_out = far
        self.near_out = near
        self.rail_glass_out = rail_glass
        for piece, out in zip(self.live, outs):
            piece.out = out
        self.train_sprites = [train, train_flip]
        self.light = light
        self._render_snow_tiles(light)
        for win, was_lit in zip(self.windows, snapshot):
            if win.lit != was_lit:               # switched while the re-light was running
                self._paint_window(win)

    # ---------------------------------------------------------------- update

    def _scene_hour(self) -> float:
        if self.follow_system:
            now = datetime.datetime.now()
            return now.hour + now.minute / 60.0 + now.second / 3600.0
        return (self.clock_base + self.real_t * self.clock_speed / 3600.0) % 24.0

    def _tick_clock(self) -> None:
        """Advance the scene clock: switch windows, start a re-light if needed."""
        self.hour = self._scene_hour()
        hour = self.hour
        wins = self.windows
        n = len(wins)
        if n:
            # A quarter of the windows per tick; at most a few changes at once
            # so lights go out one by one rather than in blocks.
            budget = 3 if abs(self.clock_speed) <= 60 else 40
            for _ in range(max(1, n // 4)):
                win = wins[self.window_cursor]
                self.window_cursor = (self.window_cursor + 1) % n
                want = win.wants_light(hour)
                if want != win.lit:
                    win.lit = want
                    self._paint_window(win)
                    budget -= 1
                    if budget <= 0:
                        break
        if self._job is None:
            target = lighting_at(hour)
            old, new = self.light.signature(), target.signature()
            if max(abs(a - b) for a, b in zip(old, new)) >= RELIGHT_THRESHOLD:
                self._job = self._relight_steps(target)

    def _start_santa(self) -> None:
        rng = self.rng
        light = self.light
        direction = rng.choice((-1, 1))
        tint = lerp_color(light.ambient, (255, 240, 214), 0.55)
        frames = []
        for albedo in self.santa_albedo:
            frame = albedo.copy()
            self._tint(frame, tint)
            if direction < 0:
                frame = pygame.transform.flip(frame, True, False)
            frame.set_alpha(255, pygame.RLEACCEL)
            frames.append(frame)
        w, h = frames[0].get_size()
        lo = max(h * 0.5 + 4, self.S(SANTA_ALTITUDE[0]))
        hi = max(lo, self.S(SANTA_ALTITUDE[1]))
        y0 = rng.uniform(lo, hi)
        self.santa = {
            "dir": direction, "frames": frames, "w": w, "h": h,
            "x": float(-w if direction > 0 else self.rw),
            "y0": y0, "y": y0, "arc": rng.uniform(-1.0, 1.0) * self.S(44),
            "wob": rng.uniform(0, math.tau), "t": 0.0, "emit": 0.0,
        }

    def _update_santa(self, dt: float) -> None:
        if self.santa is None:
            if not self.santa_enabled:
                return
            self.santa_timer -= dt
            if self.santa_timer <= 0:
                self._start_santa()
            return
        s = self.santa
        s["t"] += dt
        s["x"] += s["dir"] * self.santa_speed * self.rs * dt
        total = self.rw + s["w"]
        prog = (s["x"] + s["w"]) / total if s["dir"] > 0 else (self.rw - s["x"]) / total
        s["y"] = (s["y0"] + s["arc"] * math.sin(math.pi * clamp(prog, 0.0, 1.0))
                  + self.S(5) * math.sin(s["t"] * 1.3 + s["wob"]))
        limit = int(self.preset["sparkles"])
        s["emit"] += dt * 16.0
        while s["emit"] >= 1.0:
            s["emit"] -= 1.0
            if len(self.sparkles) < limit:
                ax, ay = self.santa_anchor[2], self.santa_anchor[3]
                if s["dir"] < 0:
                    ax = 1.0 - ax
                rng = self.rng
                self.sparkles.append([
                    s["x"] + ax * s["w"], s["y"] - s["h"] * 0.5 + ay * s["h"],
                    -s["dir"] * rng.uniform(8, 30) * self.rs, rng.uniform(6, 26) * self.rs,
                    0.0, rng.uniform(0.7, 1.4)])
        if prog >= 1.0:
            self.santa = None
            self.santa_timer = self.rng.uniform(*self.santa_interval)

    def _update_train(self, dt: float) -> None:
        if not self.train_enabled:
            return
        self.train_timer -= dt
        if self.train is None:
            if self.train_timer <= 0:
                self.train_timer += self.train_interval
                if self.train_timer < 0:
                    self.train_timer = self.train_interval
                self.train_dir = -self.train_dir
                w = self.train_sprites[0].get_width()
                self.train = {"dir": self.train_dir,
                              "x": float(-w if self.train_dir > 0 else self.rw)}
            return
        tr = self.train
        tr["x"] += tr["dir"] * TRAIN_SPEED * self.rs * dt
        w = self.train_sprites[0].get_width()
        if tr["x"] > self.rw or tr["x"] < -w:
            self.train = None

    def update(self, dt: float) -> None:
        self.real_t += dt
        self.clock_timer -= dt
        if self.clock_timer <= 0:
            self.clock_timer = CLOCK_TICK
            self._tick_clock()
        if self._job is not None:
            try:
                next(self._job)
            except StopIteration:
                self._job = None

        dt *= self.speed
        self.t += dt
        rng = self.rng
        t = self.t

        for win in self.tv_windows:              # televisions flicker now and then
            if win.lit and t >= win.tv_next:
                win.tv_next = t + rng.uniform(0.12, 0.7)
                win.tv_color = scale_color(rng.choice(TV_COLORS), rng.uniform(0.55, 1.0))
                self._paint_window(win)

        self._update_santa(dt)
        self._update_train(dt)
        if self.sparkles:
            for sp in self.sparkles:
                sp[0] += sp[2] * dt
                sp[1] += sp[3] * dt
                sp[4] += dt
            self.sparkles = [sp for sp in self.sparkles if sp[4] < sp[5]]

        for layer in self.snow_layers:
            layer["y"] += layer["fall"] * dt
            layer["x"] += layer["drift"] * dt

        w, h = self.rw, self.rh
        margin = self.S(30)
        for fl in self.near_flakes:
            fl[1] += fl[2] * dt
            if fl[1] > h + margin:
                fl[1] = -margin
                fl[0] = rng.uniform(0, w)

        for i, wisp in enumerate(self.steam):
            wisp[0] += dt
            if wisp[0] >= wisp[1]:
                self.steam[i] = self._new_wisp()

        if self.twitch_t >= 0:
            self.twitch_t += dt
            if self.twitch_t > 0.34:
                self.twitch_t = -1.0
                self.twitch_timer = rng.uniform(*CAT_TWITCH_INTERVAL)
        else:
            self.twitch_timer -= dt
            if self.twitch_timer <= 0:
                self.twitch_t = 0.0

    # ------------------------------------------------------------------ draw

    def _draw_santa(self, f: pygame.Surface) -> None:
        light = self.light
        dirty = None
        s = self.santa
        if s is not None:
            frame = s["frames"][int(s["t"] * 11) % len(s["frames"])]
            rect = frame.get_rect(midleft=(int(s["x"]), int(s["y"])))
            glow = self.santa_glow[int(clamp(0.35 + 0.65 * light.night, 0, 1) * (LEVELS - 1))]
            sleigh = 0.14 if s["dir"] > 0 else 0.86
            grect = glow.get_rect(center=(rect.left + int(s["w"] * sleigh), rect.centery))
            f.blit(glow, grect, special_flags=pygame.BLEND_RGB_ADD)
            f.blit(frame, rect)
            if len(s["frames"]) > 1:
                ax = self.santa_anchor[0] if s["dir"] > 0 else 1.0 - self.santa_anchor[0]
                pulse = 0.7 + 0.3 * math.sin(s["t"] * 5.0)
                nose = self.nose_glow[int(pulse * (LEVELS - 1))]
                f.blit(nose, nose.get_rect(center=(rect.left + int(ax * s["w"]),
                                                   rect.top + int(self.santa_anchor[1] * s["h"]))),
                       special_flags=pygame.BLEND_RGB_ADD)
            dirty = rect.union(grect)
        if self.sparkles:
            size = max(1, self.S(3))
            for sp in self.sparkles:
                k = 1.0 - sp[4] / sp[5]
                twinkle = 0.55 + 0.45 * math.sin(sp[4] * 22.0 + sp[0])
                r = pygame.Rect(int(sp[0]), int(sp[1]), size, size)
                f.fill(scale_color((255, 226, 150), k * twinkle), r, pygame.BLEND_RGB_ADD)
                dirty = r if dirty is None else dirty.union(r)
        if dirty is not None:                    # the skyline goes back in front
            dirty = dirty.clip(self.city_rect)
            if dirty.width and dirty.height:
                f.blit(self.city_out, dirty.topleft,
                       dirty.move(-self.city_rect.left, -self.city_rect.top))

    def _draw_city_tree(self, f: pygame.Surface) -> None:
        t = self.t
        k = self.light.lights
        top = LEVELS - 1
        if self.tree_halo is not None:
            halo = self.tree_halo[int((0.6 + 0.4 * math.sin(t * 0.45)) * k * top + 0.5)]
            f.blit(halo, halo.get_rect(center=self.tree_center), special_flags=pygame.BLEND_RGB_ADD)
        groups = [0.5 + 0.5 * math.sin(t * 0.8 + g * math.tau / 4) for g in range(4)]
        dots = self.tree_dots
        half = dots[0][0].get_width() // 2
        for x, y, g, phase in self.tree_lights:
            level = int((0.25 + 0.6 * groups[g] + 0.15 * math.sin(t * 2.3 + phase)) * k * top + 0.5)
            if level > 0:
                f.blit(dots[g][min(top, level)], (x - half, y - half),
                       special_flags=pygame.BLEND_RGB_ADD)
        star = self.star_glow[int((0.72 + 0.28 * math.sin(t * 1.1)) * k * top + 0.5)]
        f.blit(star, star.get_rect(center=self.star_pos), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_train(self, f: pygame.Surface) -> None:
        tr = self.train
        if tr is None:
            return
        sprite = self.train_sprites[0 if tr["dir"] > 0 else 1]
        rect = sprite.get_rect(topleft=(int(tr["x"]), self.train_piece.pos[1]))
        f.blit(sprite, rect)
        if self.light.night > 0.25:
            nose = rect.right if tr["dir"] > 0 else rect.left
            lamp = self.headlight.get_rect(center=(nose, rect.centery))
            f.blit(self.headlight, lamp, special_flags=pygame.BLEND_RGB_ADD)
            rect = rect.union(lamp)
        rect = rect.clip(self.city_rect)
        if rect.width and rect.height:           # nearer buildings hide the train
            f.blit(self.near_out, rect.topleft,
                   rect.move(-self.city_rect.left, -self.city_rect.top))

    def _draw_far_snow(self, f: pygame.Surface) -> None:
        clip = self.snow_clip                    # already set as the clip by draw()
        t = self.t
        for layer in self.snow_layers:
            tile = layer["tile"]
            tw, th = layer["size"]
            sway = layer["sway"] * math.sin(t * layer["rate"] + layer["phase"])
            x0 = clip.left + int((layer["x"] + sway) % tw) - tw
            y0 = int(layer["y"] % th) - th
            x = x0
            while x < clip.right:
                y = y0
                while y < clip.bottom:
                    f.blit(tile, (x, y))
                    y += th
                x += tw

    def _draw_bulbs(self, f: pygame.Surface, bulbs, glows, cores) -> None:
        t = self.t
        k = self.light.lights
        top = LEVELS - 1
        g_half = glows[0][0].get_width() // 2
        c_half = cores[0][0].get_width() // 2
        add = pygame.BLEND_RGB_ADD
        sin = math.sin
        for x, y, color, phase, rate in bulbs:
            b = 0.62 + 0.28 * sin(t * rate + phase) + 0.1 * sin(t * rate * 3.7 + phase * 2.0)
            level = int(b * k * top + 0.5)
            if level > 0:
                f.blit(glows[color][level], (x - g_half, y - g_half), special_flags=add)
            f.blit(cores[color][int(b * top + 0.5)], (x - c_half, y - c_half))

    def _draw_steam(self, f: pygame.Surface) -> None:
        ox, oy = self.steam_origin
        sprites = self.steam_sprites
        for age, life, rise, sway, rate, phase, drift in self.steam:
            u = age / life
            alpha = int(215 * math.sin(math.pi * u) ** 0.8 * (1.0 - 0.45 * u))
            if alpha < 6:
                continue
            sprite = sprites[min(len(sprites) - 1, int(u * len(sprites)))]
            x = ox + drift * age + sway * u * math.sin(rate * age + phase)
            y = oy - rise * age
            sprite.set_alpha(alpha)
            f.blit(sprite, sprite.get_rect(center=(int(x), int(y))))

    def _draw_reflections(self, f: pygame.Surface) -> None:
        t = self.t
        k = 0.1 + 0.9 * self.light.night         # the lights barely show in daylight
        top = LEVELS - 1
        current = None
        for r in self.reflections:
            level = int((0.55 + 0.45 * math.sin(t * r["rate"] + r["phase"])) * k * top + 0.5)
            if level <= 0:
                continue
            if r["pane"] is not current:
                current = r["pane"]
                f.set_clip(current)
            sprite = self.refl_sprites[r["color"]][r["size"]][level]
            x = r["x"] + r["ax"] * math.sin(t * r["wx"] + r["px"])
            y = r["y"] + r["ay"] * math.sin(t * r["wy"] + r["py"])
            f.blit(sprite, sprite.get_rect(center=(int(x), int(y))),
                   special_flags=pygame.BLEND_RGB_ADD)
        glows = self.tiny_glow
        half = glows[0][0].get_width() // 2
        sway_x = self.S(9) * math.sin(t * 0.31)
        sway_y = self.S(6) * math.sin(t * 0.23 + 1.0)
        for pane, x, y, color, phase, rate in self.refl_dots:
            b = 0.62 + 0.28 * math.sin(t * rate + phase) + 0.1 * math.sin(t * rate * 3.7 + phase)
            level = int(b * k * top + 0.5)
            if level <= 0:
                continue
            if pane is not current:
                current = pane
                f.set_clip(current)
            f.blit(glows[color][level], (int(x + sway_x) - half, int(y + sway_y) - half),
                   special_flags=pygame.BLEND_RGB_ADD)
        f.set_clip(None)

    def draw(self) -> None:
        f = self.frame
        t = self.t
        light = self.light
        self._unlock(f, self.bg, self.screen)
        f.blit(self.bg, (0, 0))

        if light.night > 0.4:
            for x, y, rate, phase, size in self.twinklers:
                k = (0.5 + 0.5 * math.sin(t * rate + phase)) ** 2 * light.night
                f.fill(scale_color((120, 124, 150), k), (x, y, size, size), pygame.BLEND_RGB_ADD)

        # Everything out in the open air is clipped to the view beside the wall
        # and above the floor, so Santa and the train never cross the balcony.
        f.set_clip(self.snow_clip)
        if self.santa is not None or self.sparkles:
            self._draw_santa(f)
        self._draw_city_tree(f)
        self._draw_train(f)
        if self.far_snow_enabled:
            self._draw_far_snow(f)
        f.set_clip(None)

        f.blit(self.rail_front.out, self.rail_front.pos)
        self._draw_bulbs(f, self.bulbs, self.bulb_glow, self.bulb_core)

        f.blit(self.chair.out, self.chair.pos)
        breath = 0.5 - 0.5 * math.cos(math.tau * t / CAT_BREATH_SECONDS)
        cat = self.cat[1 if (self.twitch_t >= 0 and len(self.cat) > 1) else 0]
        frame = cat[min(BREATH_FRAMES - 1, int(breath * (BREATH_FRAMES - 1) + 0.5))]
        f.blit(frame.out, frame.pos)
        f.blit(self.lip.out, self.lip.pos)
        f.blit(self.table.out, self.table.pos)
        f.blit(self.mini_tree.out, self.mini_tree.pos)
        self._draw_bulbs(f, self.mini_bulbs, self.tiny_glow, self.tiny_core)

        if self.steam_enabled:
            self._draw_steam(f)
        if self.reflections_enabled:
            self._draw_reflections(f)

        if self.near_snow_enabled:
            sprites = self.flake_sprites
            sin = math.sin
            for x, y, _vy, sway, rate, phase, idx in self.near_flakes:
                sprite = sprites[idx]
                half = sprite.get_width() // 2
                f.blit(sprite, (int(x + sway * sin(t * rate + phase)) - half, int(y) - half))

        if f is not self.screen:
            size = self.screen.get_size()
            if size == f.get_size():
                self.screen.blit(f, (0, 0))
            elif self.smooth:
                self.screen.blit(pygame.transform.smoothscale(f, size), (0, 0))
            else:
                pygame.transform.scale(f, size, self.screen)
        self._unlock(f, self.screen)
        pygame.display.flip()

    # ------------------------------------------------------------------ loop

    def run(self) -> None:
        frames = 0
        elapsed = 0.0
        while self.running:
            dt = self.clock.tick(self.fps_cap) / 1000.0
            if dt > 0.1:
                dt = 0.1
            elapsed += dt

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key in (pygame.K_ESCAPE, pygame.K_q):
                        self.running = False
                    elif event.key == pygame.K_s and self.santa is None:
                        self._start_santa()
                elif event.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.get_surface()

            self.update(dt)
            self.draw()

            frames += 1
            if self.max_frames and frames >= self.max_frames:
                self.running = False

        if self.screenshot:
            pygame.image.save(self.frame, self.screenshot)
            print(f"Saved {self.screenshot}")
        if self.max_frames and elapsed > 0:
            print(f"Rendered {frames} frames in {elapsed:.2f}s "
                  f"({frames / elapsed:.1f} fps average)")
        pygame.quit()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Christmas 2026 screensaver for the HX-C149HAX01.1 display (2560x720)")
    parser.add_argument("--dev", action="store_true",
                        help="Development mode: resizable scaled preview (Esc to quit)")
    parser.add_argument("--scale", type=float, default=0.5,
                        help="Window scale in --dev mode (default: 0.5)")
    parser.add_argument("--fullscreen", action="store_true",
                        help="Fullscreen borderless (recommended on Raspberry Pi)")
    parser.add_argument("--fps", type=int, default=30,
                        help="Frame rate cap (default: 30; use 60 on a Pi 5 or a PC)")
    parser.add_argument("--speed", type=float, default=ANIM_SPEED,
                        help=f"Animation speed multiplier (default: {ANIM_SPEED:g})")
    parser.add_argument("--detail", choices=sorted(DETAIL_PRESETS), default="low",
                        help="Detail preset: low / medium / high (default: low)")
    parser.add_argument("--render-scale", type=float, default=1.0,
                        help="Internal render resolution, 0.3..1.0 "
                             "(0.5 renders 1280x360 and scales up; default: 1.0)")
    parser.add_argument("--clock", type=parse_clock, metavar="HH:MM", default=None,
                        help="Start the scene at this time of day instead of the system clock")
    parser.add_argument("--clock-speed", type=float, default=1.0,
                        help="Scene clock multiplier; 0 freezes the time of day, "
                             "600 runs a full day in 2.4 minutes (default: 1)")
    parser.add_argument("--no-santa", dest="santa", action="store_false",
                        default=SANTA_ENABLED, help="Disable the Santa flyby")
    parser.add_argument("--santa-interval", type=float, nargs=2, metavar=("MIN", "MAX"),
                        default=list(SANTA_INTERVAL),
                        help="Seconds between Santa flybys, picked at random in this range "
                             f"(default: {SANTA_INTERVAL[0]:g} {SANTA_INTERVAL[1]:g})")
    parser.add_argument("--santa-speed", type=float, default=SANTA_SPEED,
                        help=f"Santa's speed in pixels per second (default: {SANTA_SPEED:g})")
    parser.add_argument("--santa-size", type=float, default=SANTA_SIZE,
                        help=f"Santa size multiplier, 0.3..3.0 (default: {SANTA_SIZE:g})")
    parser.add_argument("--no-train", dest="train", action="store_false",
                        default=TRAIN_ENABLED, help="Disable the monorail")
    parser.add_argument("--train-interval", type=float, default=TRAIN_INTERVAL,
                        help=f"Seconds between monorail departures (default: {TRAIN_INTERVAL:g})")
    parser.add_argument("--no-far-snow", dest="far_snow", action="store_false",
                        help="Disable the small background snowflakes")
    parser.add_argument("--no-near-snow", dest="near_snow", action="store_false",
                        help="Disable the large soft foreground snowflakes")
    parser.add_argument("--no-reflections", dest="reflections", action="store_false",
                        help="Disable the light reflections on the glass doors")
    parser.add_argument("--no-steam", dest="steam", action="store_false",
                        help="Disable the steam from the mug")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed for a repeatable city layout")
    parser.add_argument("--frames", type=int, default=0,
                        help="Exit after N frames and print average FPS (benchmarking)")
    parser.add_argument("--screenshot", metavar="PATH", default=None,
                        help="Save the final frame to PATH on exit (use with --frames)")
    return parser.parse_args()


def main() -> int:
    verify_runtime()
    args = parse_args()
    Christmas26(
        fullscreen=args.fullscreen,
        fps_cap=args.fps,
        dev=args.dev,
        win_scale=args.scale if args.dev else 1.0,
        speed=args.speed,
        detail=args.detail,
        render_scale=args.render_scale,
        seed=args.seed,
        max_frames=args.frames,
        screenshot=args.screenshot,
        clock=args.clock,
        clock_speed=args.clock_speed,
        santa=args.santa,
        santa_interval=(min(args.santa_interval), max(args.santa_interval)),
        santa_speed=args.santa_speed,
        santa_size=args.santa_size,
        train=args.train,
        train_interval=args.train_interval,
        near_snow=args.near_snow,
        far_snow=args.far_snow,
        reflections=args.reflections,
        steam=args.steam,
    ).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
