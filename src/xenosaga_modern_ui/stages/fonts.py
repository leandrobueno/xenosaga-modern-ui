"""Stage: 4x HD font atlases & inline button glyphs (Issue #12).

Typography pairing (OFL 1.1, bundled under assets/fonts/inter/):
- Dialogue & story (`data/font0.tex/03.png`): Inter Regular (400)
- Menus, battle & U.M.N. (`data/font1.tex/03.png`): Inter Medium (500)
- Inline Xbox button glyph strips (`data/font{0,1}.tex#xbox/00.png`): Inter SemiBold (600)
  inside 4:3 aspect-corrected circular rings (ROUND = 6/7).
- Hybrid mode (`--mode hybrid`) also upgrades the 4 inline PlayStation face-button shapes
  (Cross, Circle, Square, Triangle) on `data/font{0,1}.tex/00.png`.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PIL import Image, ImageDraw, ImageFont

from ..canvas import ROUND
from ..manifest import default_repo_root

if TYPE_CHECKING:
    from ..pipeline import BuildContext

CELL_W = 20
CELL_H = 24
GRID_COLS = 32
GRID_ROWS = 32
PROPORTIONAL_FIRST_CELL = 704

# Coverage noise floor: snaps ultra-faint Lanczos ringing (< 16/255) to 0 so
# Project Zohar's alpha_test (> 0) and 12-direction HD outline never draw stray halo dots.
ALPHA_NOISE_FLOOR = 16
# RGB edge shading gamma for Episode I's ZR_BLEND_NONE / ZR_BLEND_DEST_ALPHA text passes.
RGB_COVERAGE_GAMMA = 0.55

# Sheet 0 cell indices for inline PlayStation face-button symbols (xgl_font.c:2117):
#   glyph = (low + high * 94 - 0xA1 + 0xC4E2) & 0xFFFF
PS2_BUTTON_SHEET0_CELLS: tuple[tuple[str, int], ...] = (
    ("cross", 62),      # 0xA1DF
    ("circle", 90),     # 0xA1FB
    ("square", 95),     # 0xA2A2
    ("triangle", 97),   # 0xA2A4
)

# Exact Episode I ascii2euc[96] table (games/x1/src/main/xgl_font.c:329).
_ASCII2EUC: tuple[int, ...] = (
    41377, 53685, 53698, 53733, 53929, 53734, 53928, 53696, 53707, 53708, 53684, 53758, 53690, 53757, 53689, 53716,
    41904, 41905, 41906, 41907, 41908, 41909, 41910, 41911, 41912, 41913, 53692, 53691, 53703, 53756, 53704, 53687,
    53677, 41921, 41922, 41923, 41924, 41925, 41926, 41927, 41928, 41929, 41930, 41931, 41932, 41933, 41934, 41935,
    41936, 41937, 41938, 41939, 41940, 41941, 41942, 41943, 41944, 41945, 41946, 53709, 53669, 53710, 53720, 53715,
    53722, 41953, 41954, 41955, 41956, 41957, 41958, 41959, 41960, 41961, 41962, 41963, 41964, 41965, 41966, 41967,
    41968, 41969, 41970, 41971, 41972, 41973, 41974, 41975, 41976, 41977, 41978, 53711, 53713, 53712, 53736, 41377,
)
_TBL_7: tuple[int, int, int] = (-16, 10, 37)


def _check_proportional(high: int, low: int) -> int:
    """Exact mirror of x1_xglFontCheckProportional (xgl_font.c:2288)."""
    if high == 0xA7:
        return {0xA3: 0x41, 0xA1: 0x40, 0xA6: 0x42}.get(low, -1)
    if high == 0xA1:
        if low == 0xA1:
            return 0x25
        if low == 0xA5:
            return 0x0A
    if high == 0xA3:
        if low < 0xA0:
            return -1
        return _TBL_7[(low - 0xA0) >> 5] + (low & 0x1F)
    if high >= 0xD0:
        glyph = (low + high * 94 - 0x4D21) & 0xFFFF
        row = (~(glyph >> 5)) & 7
        if row < 2:
            row ^= 1
        return (row << 5) + (glyph & 0x1F)
    return -1


def cell_for_prop(prop: int) -> int:
    """Convert Episode I proportional index (0..255) to sheet-3 cell index (704..959)."""
    row = prop >> 5
    if row >= 2:
        row = 1 - row
    return (28 + row) * GRID_COLS + (prop & 31)


def prop_for_slot(slot: int) -> int:
    """Invert sheet-3 proportional slot (cell - 704, 0..255) back to proportional width table index."""
    sheet_row = 22 + (slot >> 5)
    col = slot & 31
    if sheet_row == 28:
        row = 0
    elif sheet_row == 29:
        row = 1
    else:
        row = 29 - sheet_row
    return (row << 5) | col


def _build_proportional_slots() -> dict[int, str]:
    """Build the complete verified sheet-3 proportional slot -> Unicode character table."""
    slots: dict[int, str] = {}

    # 1. Accented uppercase & lowercase Latin + fi/fl ligatures (exact x1_text_forms.cpp kEscapeChars[0..63])
    upper_latin = "ÆÀÂÄÁÅÃÇÉÊËÈÍÎÏÌÐÑŒÓÔÖÒÕØÚÛÜÙÝŸ"
    for i, ch in enumerate(upper_latin):
        slots[i] = ch
    lower_latin_pre = "æàâäáåãçéêëè"
    for i, ch in enumerate(lower_latin_pre):
        slots[32 + i] = ch
    # Inter implements fi/fl via OpenType liga rather than legacy U+FB01/U+FB02 codepoints,
    # so render them cleanly as two-character strings.
    slots[44] = "fi"
    slots[45] = "fl"
    lower_latin_post = "íîïìñœóôöòõøúûüùýÿ"
    for i, ch in enumerate(lower_latin_post):
        slots[46 + i] = ch

    # 2. Typographic punctuation, inverted marks, curly quotes, em-dash, and special slots
    extras: dict[int, str] = {
        83: "¡",
        85: "¿",
        90: "’",
        91: "”",
        92: "‘",
        94: "“",
        134: "—",  # #86 long em-dash (x1_text_forms.cpp:176)
        160: "-",  # 0xA7A1 -> prop 0x40
        161: "ê",  # 0xA7A3 -> prop 0x41
        162: "é",  # 0xA7A6 -> prop 0x42
        202: ".",  # 0xA1A5 -> prop 0x0A
    }
    slots.update(extras)

    # 3. All 95 printable ASCII characters (0x20..0x7E) via exact ascii2euc[96] -> x1_xglFontCheckProportional
    for code in range(33, 127):
        ch = chr(code)
        euc = _ASCII2EUC[code - 32]
        prop = _check_proportional(euc >> 8, euc & 0xFF)
        if prop >= 0:
            slot = cell_for_prop(prop) - PROPORTIONAL_FIRST_CELL
            slots[slot] = ch

    return slots


EP1_PROPORTIONAL_SLOTS: dict[int, str] = _build_proportional_slots()


@dataclass(frozen=True)
class FontStyleSpec:
    """Parameters governing one Episode I font atlas."""

    game_path: str
    metrics_key: str
    ttf_filename: str
    cap_top: float
    baseline: float
    target_gap: float
    min_gap: float
    # Bounded optical horizontal adjustment around global_wx (keeps curves pure without distortion)
    optical_min: float = 0.88
    optical_max: float = 1.12


EP1_FONT_SPECS: tuple[FontStyleSpec, ...] = (
    FontStyleSpec(
        game_path="data/font0.tex",
        metrics_key="font0.tex",
        ttf_filename="Inter-Regular.ttf",
        cap_top=7.0,
        baseline=20.0,
        target_gap=2.2,
        min_gap=1.6,
    ),
    FontStyleSpec(
        game_path="data/font1.tex",
        metrics_key="font1.tex",
        ttf_filename="Inter-Medium.ttf",
        cap_top=6.0,
        baseline=20.0,
        target_gap=1.6,
        min_gap=1.1,
    ),
)

XBOX_GLYPH_FONT_FILENAME = "Inter-SemiBold.ttf"


def default_fonts_dir() -> Path:
    return default_repo_root() / "assets" / "fonts" / "inter"


def load_ep1_font_metrics() -> dict:
    metrics_path = Path(__file__).resolve().parents[1] / "data" / "ep1_font_metrics.json"
    return json.loads(metrics_path.read_text(encoding="utf-8"))


def decode_width_entry(entry: list[int], default_width: int = 4) -> tuple[int, int]:
    """Decode a 2-byte FONT_IMAGE_WIDTHS entry exactly like x1_xglFontGetProportionalSize."""
    raw_val = ((entry[0] | (entry[1] << 8)) + 0xFF) & 0xFFFF
    if (raw_val & 0xFF) == 0xFF:
        return (0, default_width)
    return (raw_val & 0xFF, (raw_val >> 8) & 0xFF)


def _load_sized_font(ttf_path: Path, cap_height_px: float) -> ImageFont.FreeTypeFont:
    probe = ImageFont.truetype(str(ttf_path), 200)
    bbox = probe.getbbox("H", anchor="ls")
    size = max(1, round(200 * cap_height_px / -bbox[1]))
    return ImageFont.truetype(str(ttf_path), size)


def _render_glyph_ink(
    font: ImageFont.FreeTypeFont,
    ch: str,
    baseline_px: int,
    cell_height_px: int,
) -> Image.Image | None:
    """Render `ch` onto an oversized alpha strip and crop horizontally to its exact ink."""
    w = max(round(font.size * 2.5), cell_height_px * 2)
    im = Image.new("L", (w, cell_height_px), 0)
    ImageDraw.Draw(im).text((round(font.size * 0.75), baseline_px), ch, font=font, fill=255, anchor="ls")
    bbox = im.getbbox()
    if bbox is None:
        return None
    return im.crop((bbox[0], 0, bbox[2], cell_height_px))


def _coverage_to_rgba(cover: Image.Image) -> Image.Image:
    """Convert an 8-bit coverage mask into Episode I's shaded RGBA encoding."""
    cleaned = cover.point(lambda v: 0 if v < ALPHA_NOISE_FLOOR else v)
    shade = cleaned.point(lambda v: 0 if v == 0 else round(255 * (v / 255.0) ** RGB_COVERAGE_GAMMA))
    return Image.merge("RGBA", (shade, shade, shade, cleaned))


def generate_proportional_sheet(
    spec: FontStyleSpec,
    *,
    scale: int = 4,
    supersample: int = 4,
    fonts_dir: Path | None = None,
    metrics: dict | None = None,
) -> Image.Image:
    """Render a clean-room 4x sheet `03.png` (640*S x 768*S) for `font0.tex` or `font1.tex`."""
    fdir = fonts_dir or default_fonts_dir()
    ttf_path = fdir / spec.ttf_filename
    if not ttf_path.exists():
        raise FileNotFoundError(f"Bundled font not found: {ttf_path}")

    all_metrics = metrics or load_ep1_font_metrics()
    width_table: list[list[int]] = all_metrics["fonts"][spec.metrics_key]["raw_width_table"]

    k = scale * supersample
    cell_w_k = CELL_W * k
    cell_h_k = CELL_H * k
    base_k = round(spec.baseline * k)

    font = _load_sized_font(ttf_path, (spec.baseline - spec.cap_top) * k)

    # Calibrate a single clean global horizontal aspect ratio from standard lowercase letters
    # so the entire typeface fits Episode I's fixed FONT_IMAGE_WIDTHS slots uniformly.
    ratios: list[float] = []
    for sample_ch in "abcdehnopsu":
        euc = _ASCII2EUC[ord(sample_ch) - 32]
        prop = _check_proportional(euc >> 8, euc & 0xFF)
        left_col, right_col = decode_width_entry(width_table[prop])
        slot_w = right_col - left_col + 1
        ink = _render_glyph_ink(font, sample_ch, base_k, cell_h_k)
        if ink is not None and ink.width > 0:
            ratios.append(((slot_w - spec.target_gap) * k) / ink.width)
    global_wx = statistics.median(ratios) if ratios else 1.0
    global_wx = max(0.72, min(1.18, global_wx))

    sheet_cover = Image.new("L", (GRID_COLS * CELL_W * scale, GRID_ROWS * CELL_H * scale), 0)

    for slot, ch in sorted(EP1_PROPORTIONAL_SLOTS.items()):
        if not (0 <= slot < 256):
            continue
        prop = prop_for_slot(slot)
        left_col, right_col = decode_width_entry(width_table[prop])
        slot_w = max(1, right_col - left_col + 1)

        # Render glyph (for tall accented capitals, trim size gently if diacritic hits y=0)
        ink = _render_glyph_ink(font, ch, base_k, cell_h_k)
        if ink is None:
            continue

        # Special clean handling for em-dash (#86): span cleanly across its full cell
        # (raw_width_table[102] is [0, 19], so span 1.0..19.0 regardless of default_width).
        if ch == "—":
            bar_h = max(1, round(1.35 * k))
            bar_y = round((spec.baseline - (spec.baseline - spec.cap_top) * 0.44) * k)
            out_k = Image.new("L", (cell_w_k, cell_h_k), 0)
            bx0 = round(1.0 * k)
            bx1 = round(19.0 * k)
            ImageDraw.Draw(out_k).rectangle((bx0, bar_y, bx1, bar_y + bar_h), fill=255)
        else:
            desired_k = max(k, round((slot_w - spec.target_gap) * k))
            max_clean_k = max(k, round((slot_w - spec.min_gap) * k))
            nat_k = round(ink.width * global_wx)

            if ch in "ilI1!|.,:;`'\"‘’“”¡":
                # Keep thin stems & punctuation sharp and undistorted
                target_k = min(round(ink.width * min(global_wx, 1.0)), max_clean_k)
            elif ch.isalnum() or ch in ("fi", "fl"):
                lo = round(nat_k * spec.optical_min)
                hi = round(nat_k * spec.optical_max)
                target_k = min(max(lo, min(hi, desired_k)), max_clean_k)
            else:
                target_k = min(nat_k, max_clean_k)

            target_k = max(1, min(target_k, cell_w_k))
            if target_k != ink.width:
                ink = ink.resize((target_k, cell_h_k), Image.Resampling.LANCZOS)

            out_k = Image.new("L", (cell_w_k, cell_h_k), 0)
            slot_center_k = (left_col + slot_w / 2.0) * k
            paste_x = round(slot_center_k - ink.width / 2.0)
            # Keep ink strictly inside [left_col .. right_col + 1] (and inside cell 0..CELL_W)
            min_x = max(0, round(left_col * k))
            max_x = min(cell_w_k - ink.width, round((right_col + 1) * k) - ink.width)
            if max_x >= min_x:
                paste_x = max(min_x, min(max_x, paste_x))
            else:
                paste_x = max(0, min(cell_w_k - ink.width, paste_x))
            out_k.paste(ink, (paste_x, 0))

        cell_s = out_k.resize((CELL_W * scale, CELL_H * scale), Image.Resampling.LANCZOS)
        cell_idx = PROPORTIONAL_FIRST_CELL + slot
        cx = (cell_idx % GRID_COLS) * CELL_W * scale
        cy = (cell_idx // GRID_COLS) * CELL_H * scale
        sheet_cover.paste(cell_s, (cx, cy))

    return _coverage_to_rgba(sheet_cover)


def generate_xbox_button_strip(
    *,
    scale: int = 4,
    supersample: int = 4,
    fonts_dir: Path | None = None,
) -> Image.Image:
    """Render the clean-room 4-cell inline Xbox glyph strip (`[A, B, X, Y]`, 80*S x 24*S).

    Output is white/greyscale coverage RGBA because Project Zohar tints the glyph
    via vertex color modulation (green A, red B, blue X, yellow Y).
    """
    fdir = fonts_dir or default_fonts_dir()
    ttf_path = fdir / XBOX_GLYPH_FONT_FILENAME
    if not ttf_path.exists():
        raise FileNotFoundError(f"Bundled Xbox glyph font not found: {ttf_path}")

    k = scale * supersample
    strip_k = Image.new("L", (4 * CELL_W * k, CELL_H * k), 0)
    letter_font = _load_sized_font(ttf_path, 7.8 * k)

    rx = 7.9 * ROUND * k
    ry = 7.9 * k
    ring_stroke = max(1, round(1.45 * k))
    cy = 12.2 * k

    for idx, label in enumerate(("A", "B", "X", "Y")):
        cell_k = Image.new("L", (CELL_W * k, CELL_H * k), 0)
        d = ImageDraw.Draw(cell_k)
        cx = 10.0 * k
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=255, width=ring_stroke)

        # Render letter at full height, scale horizontally by ROUND so it looks optically round at 4:3
        ink = _render_glyph_ink(letter_font, label, round(16.8 * k), CELL_H * k)
        if ink is not None:
            lw = max(1, round(ink.width * ROUND))
            ink_r = ink.resize((lw, CELL_H * k), Image.Resampling.LANCZOS)
            # Center ink optically inside the ring
            bb = ink_r.getbbox()
            if bb:
                glyph_h = bb[3] - bb[1]
                cropped = ink_r.crop((0, bb[1], lw, bb[3]))
                px = round(cx - lw / 2.0)
                py = round(cy - glyph_h / 2.0)
                cell_k.paste(cropped, (px, py), cropped)

        strip_k.paste(cell_k, (idx * CELL_W * k, 0))

    cover = strip_k.resize((4 * CELL_W * scale, CELL_H * scale), Image.Resampling.LANCZOS)
    return _coverage_to_rgba(cover)


def _draw_ps2_symbol_cell(name: str, *, scale: int, supersample: int) -> Image.Image:
    """Render one clean 4x vector PlayStation inline button glyph (`20*S x 24*S`, greyscale coverage RGBA)."""
    k = scale * supersample
    cell_k = Image.new("L", (CELL_W * k, CELL_H * k), 0)
    d = ImageDraw.Draw(cell_k)
    cx, cy = 10.0 * k, 12.2 * k
    stroke = max(1, round(1.85 * k))
    r_y = 6.8 * k
    r_x = r_y * ROUND

    if name == "circle":
        d.ellipse((cx - r_x, cy - r_y, cx + r_x, cy + r_y), outline=255, width=stroke)
    elif name == "square":
        hw, hh = 6.1 * ROUND * k, 6.1 * k
        d.rounded_rectangle((cx - hw, cy - hh, cx + hw, cy + hh), radius=round(0.7 * k), outline=255, width=stroke)
    elif name == "triangle":
        pts = [
            (cx, cy - 6.6 * k),
            (cx + 6.9 * ROUND * k, cy + 5.6 * k),
            (cx - 6.9 * ROUND * k, cy + 5.6 * k),
            (cx, cy - 6.6 * k),
        ]
        d.line(pts, fill=255, width=stroke, joint="curve")
        for px, py in pts[:3]:
            hr = stroke / 2.0
            d.ellipse((px - hr, py - hr, px + hr, py + hr), fill=255)
    elif name == "cross":
        dx, dy = 5.8 * ROUND * k, 5.8 * k
        d.line([(cx - dx, cy - dy), (cx + dx, cy + dy)], fill=255, width=stroke)
        d.line([(cx + dx, cy - dy), (cx - dx, cy + dy)], fill=255, width=stroke)
        hr = stroke / 2.0
        for px, py in ((cx - dx, cy - dy), (cx + dx, cy + dy), (cx + dx, cy - dy), (cx - dx, cy + dy)):
            d.ellipse((px - hr, py - hr, px + hr, py + hr), fill=255)

    cover = cell_k.resize((CELL_W * scale, CELL_H * scale), Image.Resampling.LANCZOS)
    return _coverage_to_rgba(cover)


def build_fonts(ctx: BuildContext) -> None:
    """Emit 4x Inter HD font atlases (`font0.tex`, `font1.tex`) and `#xbox` inline glyph strips."""
    scale = ctx.options.scale
    ss = ctx.options.supersample
    metrics = load_ep1_font_metrics()

    # 1. Clean-room proportional English & Latin sheets (`03.png`)
    for spec in EP1_FONT_SPECS:
        sheet3 = generate_proportional_sheet(spec, scale=scale, supersample=ss, metrics=metrics)
        ctx.emit_picture(spec.game_path, 3, sheet3)

    # 2. Clean-room inline Xbox [A, B, X, Y] glyph strips (`#xbox/00.png`)
    xbox_strip = generate_xbox_button_strip(scale=scale, supersample=ss)
    ctx.emit_picture("data/font0.tex#xbox", 0, xbox_strip)
    ctx.emit_picture("data/font1.tex#xbox", 0, xbox_strip)

    # 3. Hybrid mode: overlay sharp 4x vector PS2 face-button glyphs onto extracted sheet 00.png
    if ctx.is_hybrid:
        for spec in EP1_FONT_SPECS:
            canvas0 = ctx.extracted_canvas(spec.game_path, 0)
            for sym_name, cell_idx in PS2_BUTTON_SHEET0_CELLS:
                cx = (cell_idx % GRID_COLS) * CELL_W
                cy = (cell_idx // GRID_COLS) * CELL_H
                glyph = _draw_ps2_symbol_cell(sym_name, scale=scale, supersample=ss)
                canvas0.paste_cell(glyph, cx, cy, CELL_W, CELL_H)
            ctx.emit_picture(spec.game_path, 0, canvas0)
