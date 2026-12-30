"""Shared clean-room procedural UI drawing helpers for Episode I stages (#13 menus, #14 battle)."""

from __future__ import annotations

import functools
import math
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFont

from .canvas import Brush, ButtonVariant, Canvas, DEFAULT_THEME, ROUND
from .manifest import default_repo_root

if TYPE_CHECKING:
    pass

# Shared accent colors complementing canvas.DEFAULT_THEME
AMBER: tuple[int, int, int] = DEFAULT_THEME.amber
BAR_CYAN: tuple[int, int, int] = (84, 188, 222)
TAB_EDGE: tuple[int, int, int] = (72, 150, 190)

# Vivid face-button palette per symbol name (consistent across menus, field, and battle)
PS_SYMBOL_COLORS: dict[str, tuple[int, int, int]] = {
    "circle": (255, 92, 92),
    "square": (240, 130, 220),
    "triangle": (84, 224, 176),
    "cross": (120, 168, 255),
}

XBOX_SYMBOL_COLORS: dict[str, tuple[int, int, int]] = {
    "B": (255, 92, 92),
    "X": (96, 168, 255),
    "Y": (255, 208, 72),
    "A": (104, 220, 112),
}

ALL_BUTTON_VARIANTS: tuple[ButtonVariant, ...] = (
    ButtonVariant.PS,
    ButtonVariant.XBOX,
    ButtonVariant.PS_SWAP,
    ButtonVariant.XBOX_SWAP,
)

# 16-point starburst polygon in 18x46 event card coordinates
_BURST_OUTER: list[tuple[float, float]] = [
    (
        9.0 + math.cos(math.pi * i / 8.0) * (7.0 if i % 2 == 0 else 3.3),
        16.0 + math.sin(math.pi * i / 8.0) * (10.2 if i % 2 == 0 else 4.5),
    )
    for i in range(16)
]
_BURST_INNER: list[tuple[float, float]] = [
    (9.0 + (px - 9.0) * 0.54, 16.0 + (py - 16.0) * 0.54) for px, py in _BURST_OUTER
]


def shade(color: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    """Scale an RGB color by `factor`, clamped to [0, 255]."""
    return (
        max(0, min(255, round(color[0] * factor))),
        max(0, min(255, round(color[1] * factor))),
        max(0, min(255, round(color[2] * factor))),
    )


def dim_color(
    color: tuple[int, int, int],
    factor: float = 0.38,
    base: tuple[int, int, int] = DEFAULT_THEME.navy,
) -> tuple[int, int, int]:
    """Blend an RGB accent color toward navy for disabled/dim UI states."""
    return (
        round(color[0] * factor + base[0] * (1.0 - factor) * 0.8),
        round(color[1] * factor + base[1] * (1.0 - factor) * 0.8),
        round(color[2] * factor + base[2] * (1.0 - factor) * 0.8),
    )


def face_button_specs(variant: ButtonVariant) -> tuple[tuple[str, tuple[int, int, int]], ...]:
    """Return the 4 `(symbol_name, rgb)` tuples in Episode I atlas order (cols 0..3) for `variant`."""
    palette = XBOX_SYMBOL_COLORS if variant.is_xbox else PS_SYMBOL_COLORS
    return tuple((sym, palette[sym]) for sym in variant.face_order())


def default_inter_dir() -> Path:
    return default_repo_root() / "assets" / "fonts" / "inter"


@functools.lru_cache(maxsize=128)
def inter_font(
    weight: str,
    cap_px: float,
    k: int,
    fonts_dir: str | None = None,
) -> ImageFont.FreeTypeFont:
    """Load a bundled Inter TrueType font sized so capital 'H' is `cap_px * k` pixels tall."""
    filename = {
        "regular": "Inter-Regular.ttf",
        "medium": "Inter-Medium.ttf",
        "semibold": "Inter-SemiBold.ttf",
    }[weight.lower()]
    root = Path(fonts_dir) if fonts_dir is not None else default_inter_dir()
    ttf_path = root / filename
    if not ttf_path.exists():
        raise FileNotFoundError(f"Bundled Inter font not found: {ttf_path}")
    probe = ImageFont.truetype(str(ttf_path), 200)
    h_height = -probe.getbbox("H", anchor="ls")[1]
    size = max(1, round(200.0 * cap_px * k / h_height))
    return ImageFont.truetype(str(ttf_path), size)


def draw_fitted_glyph(
    brush: Brush,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    baseline: float,
    *,
    cx: float,
    max_width: float,
    wide: float = 1.0,
) -> None:
    """Render `text` using true rendered ink bounds so rounded letters never overflow or clip."""
    k = brush.k
    pad = max(k * 2, round(font.size * 0.5))
    probe_w = max(round(font.size * (len(text) + 2)), brush.layer.width) + pad * 2
    mask = Image.new("L", (probe_w, brush.layer.height), 0)
    ImageDraw.Draw(mask).text((pad, round(baseline * k)), text, fill=255, font=font, anchor="ls")
    bbox = mask.getbbox()
    if bbox is None:
        return
    ink = mask.crop((bbox[0], 0, bbox[2], brush.layer.height))
    target_w = max(1, round(ink.width * wide))
    room_k = max(1, round(max_width * k))
    if target_w > room_k:
        target_w = room_k
    if target_w != ink.width:
        ink = ink.resize((target_w, ink.height), Image.Resampling.LANCZOS)
    left = round(cx * k - target_w / 2.0)
    # Clamp strictly inside the supersampled layer bounds
    left = max(0, min(brush.layer.width - target_w, left))
    brush.layer.paste(Image.new("RGBA", ink.size, fill + (255,)), (left, 0), ink)


def draw_face_symbol(
    brush: Brush,
    name: str,
    color: tuple[int, int, int],
    *,
    cx: float = 12.0,
    cy: float = 12.0,
    scale: float = 1.0,
    stroke: float = 1.9,
    letter_cap: float = 8.8,
) -> None:
    """Draw a PlayStation geometric symbol or Xbox A/B/X/Y Inter SemiBold glyph centered at `(cx, cy)`."""
    w = stroke * scale
    if name == "circle":
        brush.ring(cx, cy, 5.1 * scale, w, color)
    elif name == "square":
        half = 4.65 * scale
        brush.rect(cx - half, cy - half, cx + half, cy + half, None, color, w, 0.7 * scale)
    elif name == "triangle":
        pts = [
            (cx, cy - 5.1 * scale),
            (cx + 5.0 * scale, cy + 3.9 * scale),
            (cx - 5.0 * scale, cy + 3.9 * scale),
            (cx, cy - 5.1 * scale),
            (cx + 5.0 * scale, cy + 3.9 * scale),
        ]
        brush.path(pts, w, color)
    elif name == "cross":
        d = 4.15 * scale
        brush.path([(cx - d, cy - d), (cx + d, cy + d)], w, color)
        brush.path([(cx + d, cy - d), (cx - d, cy + d)], w, color)
    else:
        font = inter_font("semibold", letter_cap * scale, brush.k)
        # Optically center capital letter on cy (cap midpoint sits at baseline - cap/2)
        baseline = cy + (letter_cap * scale) * 0.50
        draw_fitted_glyph(
            brush,
            name,
            font,
            color,
            baseline,
            cx=cx,
            max_width=13.0 * scale,
        )


def draw_event_card(
    canvas: Canvas,
    x: int,
    y: int,
    kind: str,
    *,
    cut: bool = False,
) -> None:
    """Paint one 18x46 battle Event Slot card (`burst`, `ring`, `coin`, or `empty`).

    Shared by `cfwin.xtx/03` (`btl_msg_uv2[4..7]`) and `stat.xtx/03` (`event_card_0..3`).
    """
    styles: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
        "burst": ((60, 22, 48), (232, 92, 170)),
        "ring": ((16, 52, 48), (72, 208, 170)),
        "coin": ((24, 40, 78), (96, 150, 255)),
        "empty": ((30, 38, 54), (110, 130, 154)),
    }
    if kind not in styles:
        raise ValueError(f"Unknown event card kind: {kind!r}")
    back, border = styles[kind]

    def paint(b: Brush) -> None:
        b.rect(0.0, 0.0, 18.0, 46.0, back)
        b.rect(1.2, 3.8, 16.8, 42.2, None, border, 0.95, 1.2)
        if kind == "burst":
            b.poly(_BURST_OUTER, (255, 150, 60))
            b.poly(_BURST_INNER, (255, 236, 150))
            font = inter_font("semibold", 7.2, b.k)
            draw_fitted_glyph(b, "UP", font, canvas.theme.white, 38.0, cx=9.0, max_width=13.2)
        elif kind == "ring":
            b.ring(9.0, 16.0, 6.2, 2.3, (255, 208, 72))
            font = inter_font("semibold", 7.2, b.k)
            draw_fitted_glyph(b, "UP", font, canvas.theme.white, 38.0, cx=9.0, max_width=13.2)
        elif kind == "coin":
            b.ring(9.0, 15.0, 6.4, 1.4, (255, 226, 130), (214, 168, 48))
            b.rect(5.0, 32.0, 13.0, 34.4, canvas.theme.white)
            b.rect(7.8, 29.2, 10.2, 37.2, canvas.theme.white)

    canvas.paint_cell(x, y, 18, 46, paint, outline=0.0, cut=cut)
