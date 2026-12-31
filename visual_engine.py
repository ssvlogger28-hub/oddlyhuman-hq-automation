"""Dark-Spotlight Minimalist 2D Stickman & Animated Explainer Visual Engine."""

from __future__ import annotations

import math
import re
import tempfile
import subprocess
from pathlib import Path
from typing import List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Brand Palette
BG_CHARCOAL = (20, 21, 24)       # #141518
CHALK = (242, 235, 217)          # #F2EBD9
AMBER = (245, 166, 35)           # #F5A623
AMBER_SOFT = (180, 120, 28)
MUTED = (125, 128, 136)
_SPOT_CACHE: dict = {}

FONT_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
FONT_REG_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = FONT_BOLD_CANDIDATES if bold else FONT_REG_CANDIDATES
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def make_spotlight_bg(
    width: int,
    height: int,
    cx_ratio: float = 0.5,
    cy_ratio: float = 0.45,
    amber_boost: float = 0.0,
) -> Image.Image:
    """Create a quiet dark matte charcoal background with warm radial spotlight."""
    y, x = np.ogrid[:height, :width]
    cx, cy = width * cx_ratio, height * cy_ratio
    max_r = math.hypot(width, height) * 0.52
    dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / max_r
    glow = np.clip(1.0 - dist, 0.0, 1.0) ** 2.0

    arr = np.zeros((height, width, 3), dtype=np.uint8)
    r_gain = 38.0 + 36.0 * amber_boost
    g_gain = 33.0 + 22.0 * amber_boost
    b_gain = 26.0 + 4.0 * amber_boost
    arr[:, :, 0] = np.clip(BG_CHARCOAL[0] + glow * r_gain, 0, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip(BG_CHARCOAL[1] + glow * g_gain, 0, 255).astype(np.uint8)
    arr[:, :, 2] = np.clip(BG_CHARCOAL[2] + glow * b_gain, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _get_spotlight_tile(width: int, height: int, slot: int) -> Image.Image:
    key = (width, height, slot)
    if key in _SPOT_CACHE:
        return _SPOT_CACHE[key]
    if slot == 4:
        img = make_spotlight_bg(width, height, cx_ratio=0.50, cy_ratio=0.45, amber_boost=0.85)
    else:
        cx_map = {0: 0.30, 1: 0.50, 2: 0.70, 3: 0.50}
        cy_map = {0: 0.48, 1: 0.42, 2: 0.48, 3: 0.56}
        img = make_spotlight_bg(width, height, cx_ratio=cx_map[slot], cy_ratio=cy_map[slot], amber_boost=0.12)
    _SPOT_CACHE[key] = img
    return img


def _ease_out_cubic(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def infer_prop_from_text(text: str, caption: str, fallback: str) -> str:
    blob = f"{caption} {text}".lower()
    keyword_map = [
        ("phone", (r"\bphone\b", r"\bscreen\b", r"\bscroll\w*\b", r"\bnotification\w*\b", r"\bsmartphone\b", r"\brectangle\b", r"\bvibrat\w*\b")),
        ("mic", (r"\bvoice\b", r"\bsound\w*\b", r"\baudio\b", r"\bquiet\w*\b", r"\bdecibel\w*\b", r"\bmicrophone\b", r"\becho\w*\b", r"\bsilence\b", r"\bhear\b", r"\bhearing\b")),
        ("brain", (r"\bbrain\b", r"\bneuron\w*\b", r"\bmind\b", r"\bskull\b", r"\bcortex\b", r"\bdopamine\b", r"\bmemory\b", r"\bmemories\b", r"\bprefrontal\b")),
        ("eye", (r"\beye\b", r"\beyes\b", r"\bvision\b", r"\bhallucinat\w*\b", r"\bshadow\w*\b", r"\bblink\w*\b", r"\bstare\b")),
        ("heart", (r"\bheart\w*\b", r"\bstress\b", r"\banxiety\b", r"\bpulse\b", r"\bpanic\b", r"\bfear\b", r"\badrenaline\b", r"\bamygdala\b", r"\balarm\b")),
        ("door", (r"\bdoor\w*\b", r"\bforget\w*\b", r"\bdelete\w*\b", r"\bthreshold\b", r"\bwalk into\b")),
        ("clock", (r"\bhour\w*\b", r"\bminute\w*\b", r"\bmidnight\b", r"\bsleep\w*\b", r"\b2 am\b", r"\bmorning\b", r"\ball-nighter\b")),
        ("calendar", (r"\bdays?\b", r"\bweeks?\b", r"\byears?\b", r"\b1964\b", r"\bcentur\w*\b", r"\bhistor\w*\b", r"\bancient\b")),
        ("campfire", (r"\bfire\b", r"\bcampfire\b", r"\bcaffeine\b", r"\bcoffee\b")),
        ("bars", (r"\bpercent\b", r"%", r"\bstudy\b", r"\bscore\w*\b", r"\bbac\b", r"\bdata\b")),
        ("crowd", (r"\bcrowd\b", r"\bsociety\b", r"\btribe\b", r"\bstranger\w*\b", r"\bsocial\b")),
    ]
    for prop, patterns in keyword_map:
        if any(re.search(p, blob) for p in patterns):
            return prop
    return fallback if fallback in DIAGRAMS else "question"


def wrap_text_safe(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> Tuple[List[str], bool]:
    """Wrap text cleanly inside max_width. Returns (lines, overflow_flag)."""
    lines: List[str] = []
    overflow = False
    for para in text.split("\n"):
        words = para.split()
        if not words:
            continue
        cur = words[0]
        for w in words[1:]:
            candidate = f"{cur} {w}"
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if bbox[2] - bbox[0] <= max_width:
                cur = candidate
            else:
                lines.append(cur)
                cur = w
        bbox = draw.textbbox((0, 0), cur, font=font)
        if bbox[2] - bbox[0] > max_width:
            overflow = True
        lines.append(cur)
    return lines, overflow


def draw_stickman(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    pose: str,
    t: float,
) -> None:
    """Draw animated minimalist chalk stickman with breathing and expressive pose."""
    bob = math.sin(t * 2.4) * 5 * scale
    head_r = 26 * scale
    head_y = cy - 72 * scale + bob
    neck_y = head_y + head_r + 3 * scale
    hip_y = cy + 16 * scale + bob * 0.35
    lw = max(3, int(6 * scale))

    # Subtle shadow floor
    draw.ellipse(
        (cx - 46 * scale, cy + 84 * scale, cx + 46 * scale, cy + 98 * scale),
        fill=(12, 13, 15),
    )

    # Head
    draw.ellipse(
        (cx - head_r, head_y - head_r, cx + head_r, head_y + head_r),
        outline=CHALK,
        width=lw,
    )
    # Eyes (blink occasionally)
    blink = (int(t * 2.0) % 7 == 0) and (t % 0.5 < 0.12)
    eye_dx = 9 * scale
    eye_y = head_y - 3 * scale
    if blink:
        draw.line((cx - eye_dx - 4 * scale, eye_y, cx - eye_dx + 4 * scale, eye_y), fill=CHALK, width=max(2, lw - 2))
        draw.line((cx + eye_dx - 4 * scale, eye_y, cx + eye_dx + 4 * scale, eye_y), fill=CHALK, width=max(2, lw - 2))
    else:
        r = 3.2 * scale
        draw.ellipse((cx - eye_dx - r, eye_y - r, cx - eye_dx + r, eye_y + r), fill=CHALK)
        draw.ellipse((cx + eye_dx - r, eye_y - r, cx + eye_dx + r, eye_y + r), fill=CHALK)

    # Torso
    draw.line((cx, neck_y, cx, hip_y), fill=CHALK, width=lw)

    # Arms by pose
    sh_y = neck_y + 12 * scale
    wave = math.sin(t * 3.8) * 10 * scale
    if pose == "pointing":
        draw.line((cx, sh_y, cx - 38 * scale, sh_y + 34 * scale), fill=CHALK, width=lw)
        draw.line((cx, sh_y, cx + 56 * scale, sh_y - 18 * scale + wave * 0.4), fill=CHALK, width=lw)
    elif pose == "startled":
        draw.line((cx, sh_y, cx - 42 * scale, sh_y - 26 * scale + wave * 0.3), fill=CHALK, width=lw)
        draw.line((cx, sh_y, cx + 42 * scale, sh_y - 26 * scale - wave * 0.3), fill=CHALK, width=lw)
        # Surprise ticks near head
        for ang in (-0.8, 0.0, 0.8):
            ax = cx + math.sin(ang) * 44 * scale
            ay = head_y - 34 * scale + abs(ang) * 8 * scale
            draw.line((ax, ay, ax + math.sin(ang) * 12 * scale, ay - 12 * scale), fill=AMBER, width=max(2, lw - 2))
    elif pose == "walking":
        swing = math.sin(t * 4.5) * 24 * scale
        draw.line((cx, sh_y, cx - swing, sh_y + 38 * scale), fill=CHALK, width=lw)
        draw.line((cx, sh_y, cx + swing, sh_y + 38 * scale), fill=CHALK, width=lw)
    else:  # thinking
        draw.line((cx, sh_y, cx - 30 * scale, sh_y + 36 * scale), fill=CHALK, width=lw)
        draw.line((cx, sh_y, cx + 28 * scale, sh_y + 10 * scale), fill=CHALK, width=lw)
        draw.line((cx + 28 * scale, sh_y + 10 * scale, cx + 10 * scale, head_y + 12 * scale), fill=CHALK, width=lw)

    # Legs
    if pose == "walking":
        lswing = math.sin(t * 4.5) * 26 * scale
        draw.line((cx, hip_y, cx - lswing, hip_y + 72 * scale), fill=CHALK, width=lw)
        draw.line((cx, hip_y, cx + lswing, hip_y + 72 * scale), fill=CHALK, width=lw)
    else:
        draw.line((cx, hip_y, cx - 24 * scale, hip_y + 72 * scale), fill=CHALK, width=lw)
        draw.line((cx, hip_y, cx + 24 * scale, hip_y + 72 * scale), fill=CHALK, width=lw)


def draw_diagram(
    draw: ImageDraw.ImageDraw,
    diagram: str,
    cx: float,
    cy: float,
    scale: float,
    t: float,
) -> None:
    """Draw animated minimalist chalk/amber explainer diagram."""
    pulse = 1.0 + 0.06 * math.sin(t * 3.0)
    lw = max(3, int(5 * scale))

    if diagram == "brain":
        r = 56 * scale * pulse
        draw.ellipse((cx - r * 1.15, cy - r * 0.85, cx + r * 0.15, cy + r * 0.85), outline=AMBER, width=lw)
        draw.ellipse((cx - r * 0.15, cy - r * 0.85, cx + r * 1.15, cy + r * 0.85), outline=AMBER, width=lw)
        for i in range(-2, 3):
            ox = i * 18 * scale
            oy = math.sin(t * 3.0 + i) * 7 * scale
            draw.arc((cx + ox - 14 * scale, cy + oy - 22 * scale, cx + ox + 14 * scale, cy + oy + 22 * scale), 0, 180, fill=CHALK, width=max(2, lw - 2))
    elif diagram == "clock":
        r = 66 * scale
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=CHALK, width=lw)
        ang_h = t * 0.9
        ang_m = t * 3.8
        draw.line((cx, cy, cx + math.sin(ang_h) * r * 0.52, cy - math.cos(ang_h) * r * 0.52), fill=AMBER, width=lw + 1)
        draw.line((cx, cy, cx + math.sin(ang_m) * r * 0.78, cy - math.cos(ang_m) * r * 0.78), fill=CHALK, width=max(2, lw - 1))
        draw.ellipse((cx - 5 * scale, cy - 5 * scale, cx + 5 * scale, cy + 5 * scale), fill=AMBER)
    elif diagram == "wave":
        pts = []
        span = 140 * scale
        for i in range(29):
            px = cx - span / 2 + (span * i / 28)
            py = cy + math.sin(t * 5.0 + i * 0.55) * 32 * scale * (0.4 + 0.6 * math.sin(math.pi * i / 28))
            pts.append((px, py))
        draw.line(pts, fill=AMBER, width=lw)
    elif diagram == "campfire":
        draw.line((cx - 38 * scale, cy + 44 * scale, cx + 38 * scale, cy + 28 * scale), fill=CHALK, width=lw + 2)
        draw.line((cx - 38 * scale, cy + 28 * scale, cx + 38 * scale, cy + 44 * scale), fill=CHALK, width=lw + 2)
        flick = math.sin(t * 8.0) * 8 * scale
        flame = [
            (cx, cy - 58 * scale + flick),
            (cx + 28 * scale, cy + 16 * scale),
            (cx, cy + 30 * scale),
            (cx - 28 * scale, cy + 16 * scale),
        ]
        draw.polygon(flame, outline=AMBER, fill=(75, 48, 14), width=lw)
    elif diagram == "bars":
        h1 = (38 + 20 * abs(math.sin(t * 1.6))) * scale
        h2 = (88 + 22 * abs(math.sin(t * 1.6 + 0.6))) * scale
        bw = 38 * scale
        base = cy + 62 * scale
        draw.rectangle((cx - 58 * scale, base - h1, cx - 58 * scale + bw, base), outline=CHALK, width=lw)
        draw.rectangle((cx + 20 * scale, base - h2, cx + 20 * scale + bw, base), outline=AMBER, fill=(72, 46, 12), width=lw)
        draw.line((cx - 78 * scale, base, cx + 78 * scale, base), fill=MUTED, width=max(2, lw - 2))
    elif diagram == "calendar":
        w, h = 112 * scale, 108 * scale
        draw.rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), outline=CHALK, width=lw)
        draw.rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy - h / 2 + 26 * scale), fill=AMBER)
        font = load_font(max(16, int(24 * scale)), bold=True)
        day_num = 1 + (int(t * 1.4) % 11)
        draw.text((cx, cy + 10 * scale), f"DAY {day_num}", font=font, fill=CHALK, anchor="mm")
    elif diagram == "phone":
        w, h = 76 * scale, 130 * scale
        draw.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), radius=int(12 * scale), outline=CHALK, fill=(28, 30, 36), width=lw)
        scroll = (t * 28) % 34
        for idx in range(3):
            yy = cy - 34 * scale + ((idx * 26 + scroll) % 72 - 10) * scale
            if cy - h / 2 + 16 * scale <= yy <= cy + h / 2 - 20 * scale:
                draw.line((cx - 22 * scale, yy, cx + 22 * scale, yy), fill=AMBER if idx == 0 else MUTED, width=max(2, int(4 * scale)))
        nr = (7 + 2 * math.sin(t * 6.0)) * scale
        draw.ellipse((cx + w / 2 - 8 * scale - nr, cy - h / 2 + 8 * scale - nr, cx + w / 2 - 8 * scale + nr, cy - h / 2 + 8 * scale + nr), fill=AMBER)
    elif diagram == "eye":
        w, h = 78 * scale, 40 * scale * (0.9 + 0.1 * math.sin(t * 2.2))
        draw.ellipse((cx - w, cy - h, cx + w, cy + h), outline=CHALK, width=lw)
        ir = 24 * scale * pulse
        shift_x = math.sin(t * 2.4) * 12 * scale
        draw.ellipse((cx + shift_x - ir, cy - ir, cx + shift_x + ir, cy + ir), outline=AMBER, width=lw)
        pr = 10 * scale
        draw.ellipse((cx + shift_x - pr, cy - pr, cx + shift_x + pr, cy + pr), fill=AMBER)
    elif diagram == "mic":
        draw.rounded_rectangle((cx - 20 * scale, cy - 52 * scale, cx + 20 * scale, cy + 6 * scale), radius=int(18 * scale), outline=CHALK, fill=(32, 34, 40), width=lw)
        draw.arc((cx - 34 * scale, cy - 28 * scale, cx + 34 * scale, cy + 28 * scale), 0, 180, fill=AMBER, width=lw)
        draw.line((cx, cy + 28 * scale, cx, cy + 56 * scale), fill=CHALK, width=lw)
        draw.line((cx - 24 * scale, cy + 56 * scale, cx + 24 * scale, cy + 56 * scale), fill=CHALK, width=lw)
        for ring in range(2):
            off = 44 * scale + ((t * 48 + ring * 26) % 44) * scale
            draw.arc((cx - off, cy - 42 * scale, cx + off, cy + 16 * scale), -45, 45, fill=AMBER_SOFT, width=max(2, lw - 2))
            draw.arc((cx - off, cy - 42 * scale, cx + off, cy + 16 * scale), 135, 225, fill=AMBER_SOFT, width=max(2, lw - 2))
    elif diagram == "heart":
        r = 60 * scale * pulse
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=AMBER_SOFT, width=max(2, lw - 1))
        pts = []
        span = 110 * scale
        phase = (t * 2.2) % 1.0
        for i in range(25):
            u = i / 24
            px = cx - span / 2 + u * span
            d = abs(u - phase)
            spike = -42 * scale * math.exp(-((d * 14) ** 2)) + 16 * scale * math.exp(-(((u - (phase + 0.08)) * 18) ** 2))
            pts.append((px, cy + spike))
        draw.line(pts, fill=AMBER, width=lw)
    elif diagram == "crowd":
        for idx, ox in enumerate((-50, 0, 50)):
            col = AMBER if idx == 1 else MUTED
            sc = 0.85 if idx != 1 else 1.05
            sx = cx + ox * scale
            sy = cy + (12 if idx != 1 else 0) * scale + math.sin(t * 2.6 + idx) * 4 * scale
            draw.ellipse((sx - 14 * sc * scale, sy - 42 * sc * scale, sx + 14 * sc * scale, sy - 14 * sc * scale), outline=col, width=max(2, lw - 1))
            draw.arc((sx - 24 * sc * scale, sy - 10 * sc * scale, sx + 24 * sc * scale, sy + 56 * sc * scale), 180, 360, fill=col, width=max(2, lw - 1))
    elif diagram == "door":
        w, h = 84 * scale, 132 * scale
        glow_w = int(6 + 10 * abs(math.sin(t * 2.2)))
        draw.rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), outline=CHALK, fill=(38, 34, 24), width=lw)
        draw.rectangle((cx - w / 2 + glow_w, cy - h / 2 + 6, cx + w / 2 - glow_w, cy + h / 2 - 4), fill=(95, 68, 22))
        draw.ellipse((cx + w / 2 - 18 * scale, cy + 4 * scale, cx + w / 2 - 10 * scale, cy + 12 * scale), fill=AMBER)
    else:  # glowing question mark
        r = 62 * scale * pulse
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=AMBER_SOFT, width=max(2, lw - 1))
        font = load_font(max(24, int(92 * scale)), bold=True)
        draw.text((cx, cy - 2 * scale), "?", font=font, fill=AMBER, anchor="mm")


POSES = ["thinking", "pointing", "walking", "startled"]
DIAGRAMS = ["brain", "clock", "wave", "campfire", "bars", "calendar", "phone", "eye", "mic", "heart", "crowd", "door", "question"]


def _split_subtitle_chunks(text: str, words_per_chunk: int = 4) -> List[str]:
    words = text.split()
    if not words:
        return []
    return [" ".join(words[i:i + words_per_chunk]).upper() for i in range(0, len(words), words_per_chunk)]


def render_frame(
    bg: Image.Image,
    *,
    width: int,
    height: int,
    pose: str,
    diagram: str,
    caption: str,
    local_t: float,
    progress: float,
    is_vertical: bool = False,
    beat_dur: float = 5.0,
    beat_text: str = "",
) -> Tuple[Image.Image, bool]:
    """Render one dynamic animated frame with sub-shot camera cuts & kinetic captions."""
    frame = bg.copy()
    draw = ImageDraw.Draw(frame)

    sub_dur = 2.4 if is_vertical else 4.5
    sub_idx = int(local_t // sub_dur)
    sub_phase = (local_t % sub_dur) / sub_dur
    zoom = 1.0 + 0.07 * sub_phase

    # Rotate pose/diagram cleanly every sub-shot so visuals never stall
    base_p = POSES.index(pose) if pose in POSES else 0
    base_d = DIAGRAMS.index(diagram) if diagram in DIAGRAMS else 0
    active_pose = POSES[(base_p + sub_idx) % len(POSES)] if sub_idx > 0 else pose
    active_diagram = DIAGRAMS[(base_d + (sub_idx // 2)) % len(DIAGRAMS)] if sub_idx >= 2 else diagram
    flip_layout = (sub_idx % 2 == 1)

    # Ambient drifting dust motes (keeps dark spotlight room alive)
    for m in range(10):
        mx = (width * ((m * 0.137 + 0.05) % 1.0) + math.sin(local_t * 0.7 + m * 1.9) * 18) % width
        my = (height * ((m * 0.213 + 0.08) % 1.0) - (local_t * (10 + (m % 4) * 5))) % height
        r = 1.5 + (m % 2)
        draw.ellipse((mx - r, my - r, mx + r, my + r), fill=(68, 66, 62))

    # Kinetic live subtitle chunking (changes every few seconds with narration)
    chunks = _split_subtitle_chunks(beat_text, 3 if is_vertical else 5)
    if chunks:
        c_idx = min(len(chunks) - 1, int((local_t / max(beat_dur, 0.01)) * len(chunks)))
        active_sub = chunks[c_idx]
    else:
        active_sub = ""

    overflow = False
    if is_vertical:
        # 9:16 Short (720x1280) - resets every 2.4s
        cap_font = load_font(38, bold=True)
        lines, ov1 = wrap_text_safe(draw, caption, cap_font, width - 90)
        overflow = overflow or ov1
        y_cap = 185
        for line in lines:
            draw.text((width // 2, y_cap), line, font=cap_font, fill=AMBER, anchor="mm")
            y_cap += 48

        diag_y = height * (0.40 if not flip_layout else 0.43)
        man_y = height * (0.71 if not flip_layout else 0.69)
        draw_diagram(draw, active_diagram, width * 0.5, diag_y, 1.32 * zoom, local_t)
        draw_stickman(draw, width * 0.5, man_y, 1.32 * zoom, active_pose, local_t)

        if active_sub:
            sub_font = load_font(34, bold=True)
            slines, ov2 = wrap_text_safe(draw, active_sub, sub_font, width - 96)
            overflow = overflow or ov2
            ys = height - 210
            for sline in slines[:2]:
                draw.text((width // 2, ys), sline, font=sub_font, fill=CHALK, anchor="mm")
                ys += 42

        draw.rectangle((48, height - 110, width - 48, height - 102), fill=(48, 50, 56))
        draw.rectangle((48, height - 110, 48 + int((width - 96) * max(0.0, min(1.0, progress))), height - 102), fill=AMBER)
    else:
        # 16:9 Long-Form (1280x720) - resets every 4.5s
        cap_font = load_font(36, bold=True)
        lines, ov1 = wrap_text_safe(draw, caption, cap_font, width - 160)
        overflow = overflow or ov1
        y_cap = 76
        for line in lines:
            draw.text((width // 2, y_cap), line, font=cap_font, fill=AMBER, anchor="mm")
            y_cap += 44

        man_x = width * (0.70 if flip_layout else 0.30)
        diag_x = width * (0.30 if flip_layout else 0.70)
        draw_stickman(draw, man_x, height * 0.56, 1.32 * zoom, active_pose, local_t)
        draw_diagram(draw, active_diagram, diag_x, height * 0.48, 1.40 * zoom, local_t)

        # Subtle connecting dotted arrow line between stickman and diagram
        x_start, x_end = int(width * 0.42), int(width * 0.58)
        ym = int(height * 0.48)
        shift = int((local_t * 28) % 18)
        for dx in range(x_start + shift, x_end, 18):
            draw.line((dx, ym, min(dx + 8, x_end), ym), fill=MUTED, width=3)

        # Kinetic lower-third subtitle
        if active_sub:
            sub_font = load_font(28, bold=True)
            slines, ov2 = wrap_text_safe(draw, active_sub, sub_font, width - 220)
            overflow = overflow or ov2
            ys = height - 88
            for sline in slines[:2]:
                draw.text((width // 2, ys), sline, font=sub_font, fill=CHALK, anchor="mm")
                ys += 36

        badge_font = load_font(18, bold=True)
        draw.text((44, height - 36), "oddlyHuman HQ", font=badge_font, fill=MUTED, anchor="lm")
        draw.rectangle((44, height - 18, width - 44, height - 12), fill=(44, 46, 52))
        draw.rectangle((44, height - 18, 44 + int((width - 88) * max(0.0, min(1.0, progress))), height - 12), fill=AMBER)

    return frame, overflow


def generate_thumbnail_v3(
    out_path: str | Path,
    *,
    words: str,
    visual_focus: str = "brain_question",
    size: Tuple[int, int] = (1280, 720),
) -> Path:
    """Thumbnail v3: quiet dark spotlight, 1 focal point, 1 bold amber arrow, 2-4 words."""
    width, height = size
    img = make_spotlight_bg(width, height, cx_ratio=0.34, cy_ratio=0.52)
    draw = ImageDraw.Draw(img)

    # 1 main focal point on left
    if visual_focus == "campfire_question":
        draw_diagram(draw, "campfire", width * 0.30, height * 0.56, 2.2, 0.5)
    elif visual_focus == "wave_question":
        draw_diagram(draw, "wave", width * 0.30, height * 0.52, 2.1, 0.8)
    elif visual_focus == "stickman_question":
        draw_stickman(draw, width * 0.28, height * 0.56, 2.0, "thinking", 0.3)
    else:
        draw_diagram(draw, "brain", width * 0.29, height * 0.53, 2.25, 0.4)

    # Glowing '?' target at top-center
    q_font = load_font(180 if width > height else 150, bold=True)
    draw.text((width * 0.56, height * 0.30), "?", font=q_font, fill=AMBER, anchor="mm")

    # 1 bold directional amber arrow pointing toward '?'
    draw.line((width * 0.39, height * 0.48, width * 0.50, height * 0.36), fill=AMBER, width=18)
    arrow_head = [
        (width * 0.52, height * 0.33),
        (width * 0.45, height * 0.35),
        (width * 0.50, height * 0.42),
    ]
    draw.polygon(arrow_head, fill=AMBER)

    # 2-4 huge high-contrast words on right (auto-shrink so text never overflows)
    words_str = " ".join(str(w) for w in words) if isinstance(words, (list, tuple)) else str(words)
    safe_words = " ".join(words_str.upper().split()[:4])
    max_text_w = int(width * 0.42)
    font_size = 104 if width > height else 86
    t_font = load_font(font_size, bold=True)
    lines, overflow = wrap_text_safe(draw, safe_words, t_font, max_text_w)
    while (overflow or len(lines) > 2) and font_size > 44:
        font_size -= 6
        t_font = load_font(font_size, bold=True)
        lines, overflow = wrap_text_safe(draw, safe_words, t_font, max_text_w)
    y = int(height * 0.58)
    line_step = int(font_size * 1.1)
    for idx, line in enumerate(lines[:2]):
        color = AMBER if idx == len(lines[:2]) - 1 else CHALK
        draw.text((width * 0.74, y), line, font=t_font, fill=color, anchor="mm")
        y += line_step

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    return out

def mix_voice_with_sfx(
    voice_audio: Path,
    beat_durations: List[float],
    out_audio: Path,
) -> Path:
    """Mix copyright-free dark ambient bed + subtle beat-cut ticks + ~88% twist hit under voiceover."""
    total_dur = max(0.5, sum(beat_durations))
    reveal_t = total_dur * 0.86
    try:
        filter_parts = [
            f"sine=frequency=58:duration={total_dur:.2f}[pad1]",
            f"sine=frequency=87:duration={total_dur:.2f}[pad2]",
            "[pad1][pad2]amix=inputs=2:normalize=0,lowpass=f=220,volume=0.035[amb]",
            f"sine=frequency=110:duration=0.45,afade=t=in:st=0:d=0.03,afade=t=out:st=0.12:d=0.33,volume=0.14,adelay={int(reveal_t*1000)}|{int(reveal_t*1000)}[hit]",
            "[0:a]volume=1.0[vox]",
            "[vox][amb][hit]amix=inputs=3:duration=first:normalize=0,alimiter=limit=0.95[outa]",
        ]
        elapsed = 0.0
        tick_labels = []
        extra_inputs = []
        for idx, dur in enumerate(beat_durations[:-1][:16]):
            elapsed += dur
            ms = max(10, int(elapsed * 1000))
            lbl = f"t{idx}"
            tick_labels.append(f"[{lbl}]")
            extra_inputs.append(
                f"sine=frequency=520:duration=0.08,afade=t=out:st=0.01:d=0.07,volume=0.045,adelay={ms}|{ms}[{lbl}]"
            )
        if tick_labels:
            all_mix = "[vox][amb][hit]" + "".join(tick_labels)
            n_in = 3 + len(tick_labels)
            fc = ";".join(filter_parts[:-1] + extra_inputs + [f"{all_mix}amix=inputs={n_in}:duration=first:normalize=0,alimiter=limit=0.95[outa]"])
        else:
            fc = ";".join(filter_parts)

        res = subprocess.run(
            [
                "ffmpeg", "-y", "-nostats", "-loglevel", "error",
                "-i", str(voice_audio),
                "-filter_complex", fc,
                "-map", "[outa]",
                "-c:a", "aac", "-b:a", "128k",
                str(out_audio),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(res.stderr[-500:] if res.stderr else f"ffmpeg exit {res.returncode}")
        return out_audio
    except Exception as exc:
        print(f"[WARN] Ambient/SFX mix fallback to clean voiceover: {exc}")
        return voice_audio



def encode_frames_to_mp4(
    *,
    beats: List[dict],
    beat_durations: List[float],
    audio_path: Path,
    out_mp4: Path,
    width: int,
    height: int,
    fps: int,
    is_vertical: bool = False,
) -> Tuple[int, bool]:
    """Pipe raw RGB frames directly into FFmpeg (CRF 23, AAC 128k) with 0ms drift."""
    total_dur = sum(beat_durations)
    bg = make_spotlight_bg(width, height, cx_ratio=0.5, cy_ratio=0.45)

    cmd = [
        "ffmpeg",
        "-y",
        "-nostats",
        "-loglevel", "error",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
        "-i", str(audio_path),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    err_fh = tempfile.TemporaryFile()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err_fh)
    assert proc.stdin is not None
    frames_written = 0
    overflow_any = False
    elapsed = 0.0

    for beat, dur in zip(beats, beat_durations):
        target_end_frames = int(round((elapsed + dur) * fps))
        n_frames = max(1, target_end_frames - frames_written)
        for i in range(n_frames):
            local_t = i / fps
            progress = (elapsed + local_t) / max(total_dur, 0.01)
            frame, ov = render_frame(
                bg,
                width=width,
                height=height,
                pose=beat.get("pose", "thinking"),
                diagram=beat.get("diagram", "question"),
                caption=beat.get("caption", ""),
                local_t=local_t,
                progress=progress,
                is_vertical=is_vertical,
                beat_dur=dur,
                beat_text=beat.get("text", ""),
            )
            if ov:
                overflow_any = True
            try:
                proc.stdin.write(frame.tobytes())
            except BrokenPipeError:
                break
            frames_written += 1
        elapsed += dur

    try:
        proc.stdin.close()
    except BrokenPipeError:
        pass
    ret = proc.wait()
    err_fh.seek(0)
    stderr_out = err_fh.read().decode("utf-8", errors="ignore")
    err_fh.close()
    if ret != 0:
        raise RuntimeError(f"FFmpeg failed ({ret}): {stderr_out[-600:]}")
    return frames_written, overflow_any
