"""Stage: 4x window frames, borders, menus, cursors, lettering, radar, and help bar (Issue #13).

Clean-room procedural outputs (`--mode procedural` and `--mode hybrid`):
- `data/endou/cfwin.xtx/00` (`""`, `#xbox`, `#swap`, `#xbox-swap`): field dialogue windows,
  borders, animated cursors, and face buttons.
- `data/endou/cfwin.xtx/01`: Inter SemiBold small-caps `tag_uv[0..51]` & `num_uv[0..9]` lettering.
- `data/endou/cfwin.xtx/03` (`""`, `#xbox`, `#swap`, `#xbox-swap`): inline battle-message face
  buttons (`btl_msg_uv2[0..3]`) and event-slot badges (`btl_msg_uv2[4..7]`).
- `data/endou/menu01.xtx/00` (`""`, `#xbox`, `#swap`, `#xbox-swap`): menu windows, borders,
  cursors, face buttons, shoulder page tabs, back/stat arrows, selection pointer, and header strip.
- `data/endou/menu01.xtx/01`: Inter SemiBold `tag_uv`, `num_uv`, and `"KOS-MOS"` (`name_uv[0]`).
- `data/endou/menu02.xtx/02`: sleek help bar (`others2_uv[0..2]`) and clean-room vector U.M.N.
  mail icons (`umn2_uv[0..3]`).
- `data/yajima/cf_rader00.xtx/00` & `01`: 4x tactical field radar grid and glowing side brackets.

Hybrid-mode-only outputs (`--mode hybrid`, composited onto user-extracted `menu01.xtx/02`):
- `data/endou/menu01.xtx/02` (`""`, `#xbox`, `#xbox-swap`): procedural `pad2_uv[0..21]` button
  tiles, empty equipment slot, L/R hand markers, and equipped checkmark (leaving `icom_uv` icons
  intact for Stage #16).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PIL import Image

from ..canvas import Brush, ButtonVariant, Canvas, ROUND
from ..ui_draw import (
    ALL_BUTTON_VARIANTS,
    AMBER,
    BAR_CYAN,
    TAB_EDGE,
    draw_event_card,
    draw_face_symbol,
    draw_fitted_glyph,
    face_button_specs,
    inter_font,
    shade,
)

if TYPE_CHECKING:
    from ..pipeline import BuildContext

CFWIN_PATH = "data/endou/cfwin.xtx"
MENU01_PATH = "data/endou/menu01.xtx"
MENU02_PATH = "data/endou/menu02.xtx"
RADAR_PATH = "data/yajima/cf_rader00.xtx"

# Exact `tag_uv[0..51]` cell widths from games/x1/src/main/end_print.c:409-424
TAG_UPPER_WIDTHS: tuple[int, ...] = (
    10, 10, 10, 10, 9, 9, 10, 10, 6, 8, 10, 9, 13, 12, 10, 9, 10, 10, 10, 10, 10, 10, 13, 10, 10, 11
)
TAG_LOWER_WIDTHS: tuple[int, ...] = (
    8, 8, 8, 8, 7, 7, 8, 8, 5, 6, 8, 7, 10, 9, 8, 8, 8, 8, 8, 7, 8, 9, 11, 9, 8, 8
)

# Exact `tag_uv` / `num_uv` shared baseline (13.6 in 16px screen space):
# - UPPER (h=16, y+0) -> 13.6
# - LOWER (h=11, y+5) -> 5 + 8.6 = 13.6 (extra clearance below Q tail)
# - BIG DIGITS (h=16, y+0) -> 13.6
# - SMALL DIGITS (h=13, y+3) -> 3 + 10.6 = 13.6
# - COLON (h=13, drawn at y+2 in clock, y+3 in tag) -> centered around y=6.4 (2+6.4 = 8.4 = big digit mid)
TAG_UPPER_CAP = 10.4
TAG_UPPER_BASE = 13.6
TAG_LOWER_CAP = 7.4
TAG_LOWER_BASE = 8.6
NUM_BIG_CAP = 10.4
NUM_BIG_BASE = 13.6
NUM_SMALL_CAP = 8.4
NUM_SMALL_BASE = 10.6

# Window frame palette tokens
CFWIN_FILL = (10, 20, 38)
CFWIN_SOFT = (30, 66, 96)
# Menu windows are tinted from warm grey to blue at runtime; a cool medium-blue base stays crisp.
MENU_FILL = (46, 72, 116)
MENU_SOFT = (70, 120, 160)


def _draw_window_frame(
    canvas: Canvas,
    fill: tuple[int, int, int],
    line: tuple[int, int, int],
    soft: tuple[int, int, int],
) -> None:
    """Paint the 128x128 window interior and 142..146 borders.

    Hard invariant:
    - Interior occupies exactly `(0, 0, 128, 128)`.
    - `ew_sprt_set_cursor_uv.c` (`frameUV[0..7]`) samples 16px field dialogue borders across
      `128..160`, while `end_print.c` (`win_uv[0..7]`) samples 3px menu borders across `141..147`.
    - Everything in `128..142` and `146..160` stays transparent with RGB=`line` so linear
      filtering never creates a dark edge halo, while `142..146` straddles the shared seam `144`.
    """
    s = canvas.scale

    def fill_box(x0: float, y0: float, x1: float, y1: float, rgba: tuple[int, int, int, int]) -> None:
        box = (round(x0 * s), round(y0 * s), round(x1 * s), round(y1 * s))
        canvas.image.paste(rgba, box)

    # 1. Clear the entire 128..160 border zone to transparent `line` RGB for clean linear filtering
    for bx0, by0, bx1, by1 in (
        (128, 0, 160, 128),
        (0, 128, 128, 160),
        (128, 128, 160, 160),
    ):
        fill_box(bx0, by0, bx1, by1, line + (0,))

    # 2. Solid interior tile (clean at any non-integer resolution, zero scanline shimmer)
    fill_box(0, 0, 128, 128, fill + (255,))

    # 3. Crisp layered border at 142..146 (0.75px bright rim -> 0.50px soft bevel -> interior match)
    for inset, color in ((0.0, line), (0.75, soft), (1.25, fill)):
        a = 142.0 + inset
        b = 146.0 - inset
        fill_box(a, 0, b, 128, color + (255,))
        fill_box(0, a, 128, b, color + (255,))
        fill_box(a, a, b, b, color + (255,))


def _draw_cursors(canvas: Canvas) -> None:
    """Paint animated dialogue/menu scroll arrows and 8-frame rotating selection pointer."""
    tones = (1.0, 0.90, 0.78, 0.90)
    gaps = (0.0, 2.0, 4.0, 2.0)

    for i in range(4):
        c = shade(AMBER, tones[i])
        gap = gaps[i]

        # More-text-below (0..64, 176): top bar + downward triangle
        def draw_more(b: Brush, col: tuple[int, int, int] = c, g: float = gap) -> None:
            b.rect(1.4, 4.0 - g, 12.6, 5.2 - g, col, radius=0.4)
            b.poly([(1.6, 7.0), (12.4, 7.0), (7.0, 13.1)], col)

        canvas.paint_cell(i * 16, 176, 16, 16, draw_more, outline=0.7, cut=False)

        # Scroll up (64..128, 160): upward triangle + bottom bar
        def draw_up(b: Brush, col: tuple[int, int, int] = c, g: float = gap) -> None:
            b.poly([(7.0, 0.8), (12.4, 6.7), (1.6, 6.7)], col)
            b.rect(1.4, 8.0 + g, 12.6, 9.2 + g, col, radius=0.4)

        canvas.paint_cell(64 + i * 16, 160, 16, 16, draw_up, outline=0.7, cut=False)

        # Scroll down (64..128, 176): bobbing downward triangle + fixed bottom bar
        def draw_down(b: Brush, col: tuple[int, int, int] = c, g: float = gap) -> None:
            b.poly([(1.0, 5.4 - g), (13.4, 5.4 - g), (7.2, 12.1 - g)], col)
            b.rect(1.0, 13.3, 13.4, 14.5, col, radius=0.4)

        canvas.paint_cell(64 + i * 16, 176, 16, 16, draw_down, outline=0.7, cut=False)

    # 8-frame rotating selection chevron (0..128, 192): upper and lower facets catch light in turn
    facet_shades = (
        (1.00, 0.96),
        (1.00, 0.88),
        (0.92, 0.82),
        (0.84, 0.76),
        (1.00, 0.62),
        (1.00, 0.54),
        (1.00, 0.62),
        (1.00, 0.80),
    )
    for i, (up_s, dn_s) in enumerate(facet_shades):
        def draw_hand(b: Brush, u: float = up_s, d: float = dn_s) -> None:
            b.poly([(1.2, 1.8), (13.8, 7.6), (1.2, 7.6)], shade(AMBER, u))
            b.poly([(1.2, 7.5), (13.8, 7.6), (1.2, 13.4)], shade(AMBER, d))

        canvas.paint_cell(i * 16, 192, 16, 16, draw_hand, outline=0.8, cut=False)


def _draw_menu_face_buttons(canvas: Canvas, variant: ButtonVariant) -> None:
    """Paint the 4x2 lit/dim circular face buttons (`pad_uv[0..3]`) at `(0..88, 208..256)`."""
    navy = canvas.theme.navy
    for i, (sym_name, color) in enumerate(face_button_specs(variant)):
        rows = (
            (208, color, (84, 118, 154)),
            (232, (112, 124, 140), (52, 64, 82)),
        )
        for y, sym_col, rim_col in rows:
            def draw_btn(
                b: Brush,
                name: str = sym_name,
                c: tuple[int, int, int] = sym_col,
                rim: tuple[int, int, int] = rim_col,
            ) -> None:
                b.ring(11.0, 11.6, 9.8, 0.95, rim, navy)
                draw_face_symbol(b, name, c, cx=11.0, cy=11.6, scale=0.96, stroke=1.85, letter_cap=8.8)

            canvas.paint_cell(i * 22, y, 22, 24, draw_btn, outline=0.6, cut=False, squeeze=ROUND)


def _draw_shoulder_tabs(canvas: Canvas, variant: ButtonVariant) -> None:
    """Paint `menu01.xtx/00` shoulder page tabs (`others_uv[9,10,13,16,18,20,22]`)."""
    r1, r2, l1, l2 = variant.shoulder_names()
    navy = canvas.theme.navy
    white = canvas.theme.white

    right_poly = [(1.0, 1.0), (20.5, 1.0), (27.8, 10.0), (20.5, 19.0), (1.0, 19.0)]
    right_chevron = [(20.3, 5.6), (24.1, 10.0), (20.3, 14.4)]

    def mirror(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return [(29.0 - px, py) for px, py in pts]

    def paint_plate(b: Brush, pts: list[tuple[float, float]]) -> None:
        b.poly(pts, navy)
        b.path(pts + pts[:2], 1.0, TAB_EDGE)

    # Right-pointing shoulder tabs: R1/RB (160, 20) & R2/RT (189, 20)
    for i, label in enumerate((r1, r2)):
        def draw_r(b: Brush, txt: str = label) -> None:
            paint_plate(b, right_poly)
            b.path(right_chevron, 1.6, AMBER)
            f = inter_font("semibold", 8.2, b.k)
            draw_fitted_glyph(b, txt, f, white, 14.1, cx=10.4, max_width=14.2)

        canvas.paint_cell(160 + i * 29, 20, 29, 20, draw_r, outline=0.0, cut=False)

    # Left-pointing shoulder tabs: L1/LB (160, 60) & L2/LT (189, 60)
    left_poly = mirror(right_poly)
    left_chevron = mirror(right_chevron)
    for i, label in enumerate((l1, l2)):
        def draw_l(b: Brush, txt: str = label) -> None:
            paint_plate(b, left_poly)
            b.path(left_chevron, 1.6, AMBER)
            f = inter_font("semibold", 8.2, b.k)
            draw_fitted_glyph(b, txt, f, white, 14.1, cx=18.6, max_width=14.2)

        canvas.paint_cell(160 + i * 29, 60, 29, 20, draw_l, outline=0.0, cut=False)

    # Plain page arrows: left (218, 0) & right (218, 20)
    canvas.paint_cell(
        218,
        0,
        29,
        20,
        lambda b: (paint_plate(b, left_poly), b.path(left_chevron, 1.6, AMBER)),
        outline=0.0,
        cut=False,
    )
    canvas.paint_cell(
        218,
        20,
        29,
        20,
        lambda b: (paint_plate(b, right_poly), b.path(right_chevron, 1.6, AMBER)),
        outline=0.0,
        cut=False,
    )

    # Square R2/RT down-chevron button tab (218, 40, 22x22, others_uv[13])
    def draw_r2_down(b: Brush) -> None:
        b.rect(0.7, 0.7, 21.3, 21.3, navy, TAB_EDGE, 1.0, 1.4)
        f = inter_font("semibold", 7.8, b.k)
        draw_fitted_glyph(b, r2, f, white, 11.4, cx=11.0, max_width=15.0)
        b.path([(6.6, 14.4), (11.0, 17.5), (15.4, 14.4)], 1.5, AMBER)

    canvas.paint_cell(218, 40, 22, 22, draw_r2_down, outline=0.0, cut=False)


def _draw_menu01_accents(canvas: Canvas) -> None:
    """Clean-room vector replacements for small menu01/00 decorative indicators & header strip."""
    white = canvas.theme.white
    line = canvas.theme.line

    # others_uv[12] (160, 80, 16x16): crisp left-pointing back arrow
    def draw_back_arrow(b: Brush) -> None:
        b.poly(
            [(2.0, 8.0), (8.2, 2.0), (8.2, 5.4), (14.2, 5.4), (14.2, 10.6), (8.2, 10.6), (8.2, 14.0)],
            white,
        )
        b.path([(2.6, 8.0), (7.8, 2.8)], 0.9, line)
        b.path([(2.6, 8.0), (7.8, 13.2)], 0.9, line)

    canvas.paint_cell(160, 80, 16, 16, draw_back_arrow, outline=0.75, cut=False)

    # others_uv[24] (176, 80, 8x8): small right-pointing stat/submenu arrow
    def draw_small_arrow(b: Brush) -> None:
        b.poly([(1.6, 1.0), (6.8, 4.0), (1.6, 7.0)], white)

    canvas.paint_cell(176, 80, 8, 8, draw_small_arrow, outline=0.55, cut=False)

    # icom_uv[43] (209, 232, 32x24): sleek faceted golden-amber selection pointer
    def draw_badge_pointer(b: Brush) -> None:
        # Upper and lower faceted spearhead pointing up-right with luminous cyan-gold tail node
        b.poly([(8.5, 16.5), (15.5, 5.0), (29.5, 3.2), (18.5, 13.5)], shade(AMBER, 1.0))
        b.poly([(8.5, 16.5), (18.5, 13.5), (29.5, 3.2), (24.5, 17.0)], shade(AMBER, 0.78))
        b.path([(15.5, 5.0), (29.5, 3.2), (24.5, 17.0), (12.0, 19.0)], 0.9, (255, 224, 152))
        b.ring(7.2, 18.0, 4.2, 1.0, line, (245, 194, 108))

    canvas.paint_cell(209, 232, 32, 24, draw_badge_pointer, outline=0.8, cut=False)

    # win_uv[11] (512, 186, 165x24): translucent menu/tech header strip
    def draw_header_strip(b: Brush) -> None:
        b.rect(0.4, 0.4, 164.6, 23.6, (40, 66, 104, 140), TAB_EDGE, 0.95, 1.5)
        b.rect(1.4, 1.4, 163.6, 2.5, (124, 210, 240, 120))

    canvas.paint_cell(512, 186, 165, 24, draw_header_strip, outline=0.0, cut=False)


def _draw_lettering_sheet(canvas: Canvas, *, include_kosmos_name: bool) -> None:
    """Paint `tag_uv[0..51]` and `num_uv[0..9]` in unified Inter SemiBold with zero clipping.

    Every glyph uses exact rendered ink bounds centered inside its cell with generous horizontal
    margin (`>= 2.2` console px total, leaving `>= 1.1` console px = 4.4 HD px on each side for
    rounded curves like C, O, G, Q, 0 and their dark outline). All baselines align strictly to
    `y_screen + 13.8`.
    """
    white = canvas.theme.white

    def draw_tag_row(
        widths: tuple[int, ...],
        y: int,
        h: int,
        cap: float,
        base: float,
        outline: float,
    ) -> None:
        x = 253
        for i, w in enumerate(widths):
            ch = chr(ord("A") + i)
            # Reserve at least 2.2 console px horizontally for outline + curve clearance
            # (or 1.6 on ultra-narrow 'I' cells where w <= 6)
            margin = 1.6 if w <= 6 else 2.2
            room = max(2.2, w - margin)

            def paint_ch(
                b: Brush,
                c: str = ch,
                cw: int = w,
                cp: float = cap,
                bs: float = base,
                rm: float = room,
            ) -> None:
                f = inter_font("semibold", cp, b.k)
                draw_fitted_glyph(b, c, f, white, bs, cx=cw / 2.0, max_width=rm)

            canvas.paint_cell(x, y, w, h, paint_ch, outline=outline, cut=False)
            x += w

    # Small-caps tag alphabet: uppercase (y=0, h=16) and small-caps lowercase (y=16, h=11)
    draw_tag_row(TAG_UPPER_WIDTHS, 0, 16, TAG_UPPER_CAP, TAG_UPPER_BASE, outline=0.68)
    draw_tag_row(TAG_LOWER_WIDTHS, 16, 11, TAG_LOWER_CAP, TAG_LOWER_BASE, outline=0.60)

    def draw_num_cell(
        ch: str,
        x: int,
        y: int,
        w: int,
        h: int,
        cap: float,
        base: float,
        outline: float = 0.72,
    ) -> None:
        room = max(2.4, w - 2.3)

        def paint_n(
            b: Brush,
            c: str = ch,
            cw: int = w,
            cp: float = cap,
            bs: float = base,
            rm: float = room,
        ) -> None:
            f = inter_font("semibold", cp, b.k)
            draw_fitted_glyph(b, c, f, white, bs, cx=cw / 2.0, max_width=rm)

        canvas.paint_cell(x, y, w, h, paint_n, outline=outline, cut=False)

    # Big digits 0..9 (11x16 at y=227) and small digits 0..9 (10x13 at y=243)
    for d in range(10):
        s = str(d)
        draw_num_cell(s, 88 + d * 11, 227, 11, 16, NUM_BIG_CAP, NUM_BIG_BASE, outline=0.72)
        draw_num_cell(s, 88 + d * 10, 243, 10, 13, NUM_SMALL_CAP, NUM_SMALL_BASE, outline=0.64)

    # Slashes: big `/` (199, 227, 8x16) and small `/` (200, 243, 7x13)
    canvas.paint_cell(
        199,
        227,
        8,
        16,
        lambda b: b.path([(2.2, 13.4), (5.8, 3.0)], 1.45, white),
        outline=0.68,
        cut=False,
    )
    canvas.paint_cell(
        200,
        243,
        7,
        13,
        lambda b: b.path([(2.0, 10.6), (5.0, 2.2)], 1.25, white),
        outline=0.60,
        cut=False,
    )

    # Colon `:` (188, 243, 10x13): centered at y=6.4 so clock (y+2 -> 8.4) matches big digit center!
    def draw_colon(b: Brush) -> None:
        b.ring(5.0, 4.1, 1.05, 0.2, white, white)
        b.ring(5.0, 8.7, 1.05, 0.2, white, white)

    canvas.paint_cell(188, 243, 10, 13, draw_colon, outline=0.65, cut=False)

    # Signs row (y=211, h=16): `+ - % ( )` at x=88, 99, 110, 121, 132
    # Optically centered vertically on big-digit midpoint (y = 8.4)
    sign_specs = (
        ("+", 9.4, 12.2),
        ("-", 9.4, 12.2),
        ("%", 9.6, 13.2),
        ("(", 9.0, 11.8),
        (")", 9.0, 11.8),
    )
    for idx, (sym, cap, base) in enumerate(sign_specs):
        draw_num_cell(sym, 88 + idx * 11, 211, 11, 16, cap, base, outline=0.70)

    # Period `.` (143, 211, 4x4, num_uv[9] — missed in v0.7)
    canvas.paint_cell(
        143,
        211,
        4,
        4,
        lambda b: b.ring(2.0, 2.0, 1.05, 0.2, white, white),
        outline=0.45,
        cut=False,
    )

    # Name graphic `name_uv[0]` ("KOS-MOS") on menu01.xtx/01 at (256, 210, 105x24)
    if include_kosmos_name:
        def draw_kosmos(b: Brush) -> None:
            f = inter_font("semibold", 13.4, b.k)
            draw_fitted_glyph(b, "KOS-MOS", f, white, 19.6, cx=52.5, max_width=97.0, wide=1.18)

        canvas.paint_cell(256, 210, 105, 24, draw_kosmos, outline=0.80, cut=False)


def _draw_cfwin_battle_msg_faces(canvas: Canvas, variant: ButtonVariant) -> None:
    """Paint the 4 inline battle-message face buttons (`btl_msg_uv2[0..3]`) on `cfwin.xtx/03`."""
    navy = canvas.theme.navy
    for idx, (sym_name, color) in enumerate(face_button_specs(variant)):
        rim = shade(color, 0.72)

        def draw_tile(
            b: Brush,
            name: str = sym_name,
            c: tuple[int, int, int] = color,
            edge: tuple[int, int, int] = rim,
        ) -> None:
            b.rect(0.9, 1.1, 21.1, 22.9, navy, edge, 1.1, 2.2)
            draw_face_symbol(b, name, c, cx=11.0, cy=12.0, scale=0.92, stroke=1.85, letter_cap=8.6)

        canvas.paint_cell(353 + idx * 22, 143, 22, 24, draw_tile, outline=0.55, cut=False, squeeze=ROUND)


def _draw_menu01_pad2_overlays(canvas: Canvas, variant: ButtonVariant) -> None:
    """Paint procedural `pad2_uv[0..21]`, empty slot, L/R markers, and checkmark on `menu01.xtx/02`."""
    tile = canvas.theme.tile
    edge = canvas.theme.edge
    white = canvas.theme.white
    dim_edge = (44, 62, 86)

    def make_key(label: str, lit: bool):
        ink = white if lit else (104, 116, 134)
        cap = 7.4 if len(label) < 3 else (5.0 if len(label) >= 5 else 5.5)

        def draw_k(b: Brush) -> None:
            b.rect(0.5, 0.5, 21.5, 23.5, tile, edge if lit else dim_edge, 0.85, 1.6)
            b.rect(3.0, 3.8, 19.0, 8.8, (150, 206, 232) if lit else (52, 68, 92), None, 0.0, 1.6)
            f = inter_font("semibold", cap, b.k)
            draw_fitted_glyph(b, label, f, ink, 19.1, cx=11.0, max_width=17.4)

        return draw_k

    def make_dpad(arms: str):
        plain = (70, 88, 114)

        def draw_d(b: Brush) -> None:
            b.rect(0.5, 0.5, 21.5, 23.5, tile, edge if arms else dim_edge, 0.85, 1.6)
            b.rect(8.0, 9.0, 14.0, 15.0, plain)
            for arm, box in (
                ("l", (2.6, 9.2, 8.2, 14.8)),
                ("r", (13.8, 9.2, 19.4, 14.8)),
                ("u", (8.2, 3.0, 13.8, 9.2)),
                ("d", (8.2, 14.8, 13.8, 21.0)),
            ):
                b.rect(*box, white if arm in arms else plain, None, 0.0, 1.0)

        return draw_d

    r1, r2, l1, l2 = variant.shoulder_names()
    select = variant.select_name()

    rows = (
        (67, [make_key(select, True), make_key("START", True)] + [make_dpad(a) for a in "lrud"]),
        (91, [make_key(select, False), make_key("START", False)] + [make_dpad("")] * 4),
        (
            115,
            [
                make_key(r1, True),
                make_key(l1, True),
                make_key(r1, False),
                make_key(l1, False),
                make_dpad(""),
                make_dpad("lrud"),
            ],
        ),
        (139, [make_key(r2, True), make_key(l2, True), make_key(r2, False), make_key(l2, False)]),
    )
    for y, row in rows:
        for i, painter in enumerate(row):
            canvas.paint_cell(256 + i * 22, y, 22, 24, painter, outline=0.0, cut=False)

    # Empty equipment slot (388, 211, 20x24)
    canvas.paint_cell(
        388,
        211,
        20,
        24,
        lambda b: (
            b.rect(0.5, 0.5, 19.5, 23.5, tile, edge, 0.85, 1.6),
            b.path([(5.0, 18.0), (15.0, 6.0)], 1.15, edge),
        ),
        outline=0.0,
        cut=False,
    )

    # L / R hand markers (468, 187) & (484, 187)
    for x, ch in ((468, "L"), (484, "R")):
        def draw_hand_letter(b: Brush, c: str = ch) -> None:
            f = inter_font("semibold", 7.4, b.k)
            draw_fitted_glyph(b, c, f, AMBER, 10.2, cx=5.2, max_width=10.0)

        canvas.paint_cell(x, 187, 16, 16, draw_hand_letter, outline=0.75, cut=False)

    # Equipped checkmark `win_uv[10]` (316, 187, 20x24)
    canvas.paint_cell(
        316,
        187,
        20,
        24,
        lambda b: b.path([(4.0, 10.5), (8.4, 16.0), (16.8, 4.6)], 3.0, AMBER),
        outline=0.85,
        cut=False,
    )


def _draw_menu02_sheet(canvas: Canvas) -> None:
    """Paint clean-room `menu02.xtx/02`: sleek help bar (`others2_uv`) + vector U.M.N. icons (`umn2_uv`)."""
    # Help bar: thin glowing cyan top rule (0, 201, 500x7), left accent (230, 56, 10x72), clean bg
    def draw_top_rule(b: Brush) -> None:
        b.rect(0.0, 2.8, 500.0, 5.6, (84, 188, 222, 60))
        b.rect(0.0, 3.5, 500.0, 4.9, BAR_CYAN + (255,))

    def draw_left_bar(b: Brush) -> None:
        b.rect(0.0, 0.0, 2.6, 72.0, (84, 188, 222, 60))
        b.rect(0.0, 0.0, 1.8, 72.0, BAR_CYAN + (255,))

    canvas.paint_cell(0, 201, 500, 7, draw_top_rule, outline=0.0, cut=False)
    canvas.paint_cell(230, 56, 10, 72, draw_left_bar, outline=0.0, cut=False)
    canvas.clear_rect(0, 208, 384, 48, (0, 0, 0, 0))

    # Clean-room vector U.M.N. mail UI icons (`umn2_uv[0..3]`) so nothing on menu02/02 is invisible
    white = canvas.theme.white
    navy = canvas.theme.navy
    soft_paper = (196, 212, 228)
    paper_edge = (96, 134, 170)

    # umn2_uv[0] (370, 0, 38x40): open envelope + curved reply arrow
    def draw_umn_reply(b: Brush) -> None:
        b.rect(4.0, 4.5, 34.0, 21.5, soft_paper, paper_edge, 1.0, 1.5)
        b.path([(5.0, 5.5), (19.0, 14.5), (33.0, 5.5)], 1.2, paper_edge)
        b.path([(14.0, 34.0), (22.0, 30.0), (24.5, 22.0), (22.0, 18.0)], 2.8, BAR_CYAN)
        b.poly([(22.0, 14.5), (27.5, 21.0), (17.5, 21.0)], BAR_CYAN)

    canvas.paint_cell(370, 0, 38, 40, draw_umn_reply, outline=0.75, cut=False)

    # umn2_uv[1] (408, 0, 40x40): stacked mail letters
    def draw_umn_stack(b: Brush) -> None:
        for ox, oy in ((9.0, 16.0), (6.0, 10.5), (3.0, 5.0)):
            b.rect(ox, oy, ox + 26.0, oy + 17.5, soft_paper, paper_edge, 1.0, 1.4)
            b.path([(ox + 1.0, oy + 1.0), (ox + 13.0, oy + 9.5), (ox + 25.0, oy + 1.0)], 1.1, paper_edge)

    canvas.paint_cell(408, 0, 40, 40, draw_umn_stack, outline=0.75, cut=False)

    # umn2_uv[2] (370, 40, 38x40): mail document page with text lines
    def draw_umn_doc(b: Brush) -> None:
        b.rect(6.5, 3.5, 31.5, 34.5, soft_paper, paper_edge, 1.1, 1.8)
        b.rect(10.5, 8.5, 21.5, 11.2, (218, 92, 92), None, 0.0, 0.6)
        for ly in (15.5, 20.5, 25.5, 30.0):
            b.rect(10.5, ly, 27.5 if ly < 29.0 else 22.0, ly + 2.0, navy, None, 0.0, 0.5)

    canvas.paint_cell(370, 40, 38, 40, draw_umn_doc, outline=0.75, cut=False)

    # umn2_uv[3] (408, 40, 38x40): sleek metallic paperclip attachment icon
    def draw_umn_clip(b: Brush) -> None:
        pts = [
            (25.5, 9.5),
            (13.5, 21.5),
            (10.5, 25.5),
            (11.5, 29.5),
            (15.5, 30.5),
            (19.5, 28.0),
            (29.0, 18.5),
            (30.5, 13.5),
            (27.5, 9.5),
            (22.5, 9.0),
            (12.0, 19.5),
        ]
        b.path(pts, 2.2, white)

    canvas.paint_cell(408, 40, 38, 40, draw_umn_clip, outline=0.8, cut=False)


def _draw_field_radar_grid(canvas: Canvas) -> None:
    """Paint clean-room 4x field radar grid (`data/yajima/cf_rader00.xtx/00`, `(0, 0, 128x128)`).

    Note: `game_radar.c` applies runtime fade via vertex alpha (`origin->alpha * radarShownRate >> 7`),
    so the grid texture itself stays fully opaque (`alpha = 255`) just like the original PS2 sheet.
    """
    def paint_grid(b: Brush) -> None:
        # Deep tactical navy background (opaque, tinted/faded by engine at draw time)
        b.rect(0.0, 0.0, 128.0, 128.0, (24, 34, 68, 255))

        # Subtle 8x8 coordinate grid (16px intervals)
        grid_col = (52, 74, 126, 255)
        for pos in range(16, 128, 16):
            if pos == 64:
                continue
            b.rect(pos - 0.35, 2.0, pos + 0.35, 126.0, grid_col)
            b.rect(2.0, pos - 0.35, 126.0, pos + 0.35, grid_col)

        # Brighter primary crosshair axes through player center (64, 64)
        axis_col = (74, 108, 168, 255)
        b.rect(63.5, 2.0, 64.5, 126.0, axis_col)
        b.rect(2.0, 63.5, 126.0, 64.5, axis_col)

        # Concentric circular range rings + subtle orbital ellipses evoking Xenosaga's radar aesthetic
        b.ring(64.0, 64.0, 56.0, 1.0, (78, 120, 184, 255))
        b.ring(64.0, 64.0, 36.0, 0.85, (64, 98, 158, 255))
        b.ring(64.0, 64.0, 18.0, 0.75, (58, 90, 146, 255))

        # Subtle horizontal & vertical scanning ellipses
        k = b.k
        b.draw.ellipse(
            (8.0 * k, 44.0 * k, 120.0 * k, 84.0 * k),
            outline=(70, 114, 178, 255),
            width=max(1, round(0.75 * k)),
        )
        b.draw.ellipse(
            (44.0 * k, 8.0 * k, 84.0 * k, 120.0 * k),
            outline=(70, 114, 178, 255),
            width=max(1, round(0.75 * k)),
        )

        # Crisp tactical outer frame
        b.rect(0.5, 0.5, 127.5, 127.5, None, (86, 156, 212, 255), 1.0, 0.0)

    canvas.paint_cell(0, 0, 128, 128, paint_grid, outline=0.0, cut=False)


def _draw_field_radar_bars(canvas: Canvas) -> None:
    """Paint clean-room 4x field radar side bars (`data/yajima/cf_rader00.xtx/01`, `(128,0)` & `(136,0)`)."""
    s = canvas.scale
    w = 8 * s
    h = 144 * s

    def make_bar(mirror_right: bool) -> Image.Image:
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        px = img.load()
        assert px is not None
        # Smooth glowing tapered vertical rail with bright cyan-white luminous core
        cx = (w - 1) * (0.42 if not mirror_right else 0.58)
        half_w = w * 0.44
        for y in range(h):
            ny = (y + 0.5) / h
            # Vertical taper at top and bottom 8% of the 144px bar
            if ny < 0.075:
                v_env = max(0.0, (ny - 0.025) / 0.05)
            elif ny > 0.925:
                v_env = max(0.0, (0.975 - ny) / 0.05)
            else:
                v_env = 1.0
            if v_env <= 0.0:
                continue
            # Subtle decorative notch/segment highlights at 25% & 75% height
            seg_boost = 0.85 if (0.24 < ny < 0.26 or 0.74 < ny < 0.76) else 1.0
            for x in range(w):
                dx = abs(x - cx) / half_w
                if dx >= 1.0:
                    continue
                core = max(0.0, 1.0 - dx * dx)
                glow = (core ** 0.75) * v_env * seg_boost
                hot = (core ** 2.6) * v_env * seg_boost
                r = round(70 + 165 * hot)
                g = round(140 + 108 * hot)
                b = round(215 + 40 * hot)
                a = max(0, min(255, round(240 * glow)))
                px[x, y] = (min(255, r), min(255, g), min(255, b), a)
        return img

    canvas.paste_cell(make_bar(mirror_right=False), 128, 0, 8, 144)
    canvas.paste_cell(make_bar(mirror_right=True), 136, 0, 8, 144)


def _clone_canvas(src: Canvas) -> Canvas:
    return Canvas(
        src.image.copy(),
        src.base_size,
        scale=src.scale,
        supersample=src.supersample,
        clean_room=src.clean_room,
        theme=src.theme,
    )


def build_menus(ctx: BuildContext) -> None:
    """Emit all Episode I menus, windows, borders, cursors, lettering, help bar, and field radar."""
    line = ctx.theme.line

    # 1. `cfwin.xtx/00` (all 4 button variants; share identical window + cursor base)
    cfwin_base = ctx.blank_canvas(CFWIN_PATH, 0)
    _draw_window_frame(cfwin_base, CFWIN_FILL, line, CFWIN_SOFT)
    _draw_cursors(cfwin_base)
    for variant in ALL_BUTTON_VARIANTS:
        c = _clone_canvas(cfwin_base)
        _draw_menu_face_buttons(c, variant)
        ctx.emit_picture(CFWIN_PATH, 0, c, variant=variant)

    # 2. `cfwin.xtx/01` & `menu01.xtx/01` (Inter SemiBold tag_uv + num_uv; menu01 adds KOS-MOS)
    c_cfwin_text = ctx.blank_canvas(CFWIN_PATH, 1)
    _draw_lettering_sheet(c_cfwin_text, include_kosmos_name=False)
    ctx.emit_picture(CFWIN_PATH, 1, c_cfwin_text)

    c_menu_text = _clone_canvas(c_cfwin_text)
    def draw_kosmos(b: Brush) -> None:
        f = inter_font("semibold", 13.4, b.k)
        draw_fitted_glyph(b, "KOS-MOS", f, c_menu_text.theme.white, 19.6, cx=52.5, max_width=97.0, wide=1.18)

    c_menu_text.paint_cell(256, 210, 105, 24, draw_kosmos, outline=0.80, cut=False)
    ctx.emit_picture(MENU01_PATH, 1, c_menu_text)

    # 3. `cfwin.xtx/03` (all 4 button variants: shared event cards + variant face buttons)
    cfwin03_base = ctx.blank_canvas(CFWIN_PATH, 3)
    for idx, kind in enumerate(("burst", "ring", "coin", "empty")):
        draw_event_card(cfwin03_base, 281 + idx * 18, 143, kind, cut=False)
    for variant in ALL_BUTTON_VARIANTS:
        c = _clone_canvas(cfwin03_base)
        _draw_cfwin_battle_msg_faces(c, variant)
        ctx.emit_picture(CFWIN_PATH, 3, c, variant=variant)

    # 4. `menu01.xtx/00` (all 4 button variants; share window + cursors + accents base)
    menu01_base = ctx.blank_canvas(MENU01_PATH, 0)
    _draw_window_frame(menu01_base, MENU_FILL, line, MENU_SOFT)
    _draw_cursors(menu01_base)
    _draw_menu01_accents(menu01_base)
    for variant in ALL_BUTTON_VARIANTS:
        c = _clone_canvas(menu01_base)
        _draw_menu_face_buttons(c, variant)
        _draw_shoulder_tabs(c, variant)
        ctx.emit_picture(MENU01_PATH, 0, c, variant=variant)

    # 5. `menu01.xtx/02` (HYBRID MODE ONLY: procedural pad2_uv + empty/L/R/check over extracted icons)
    # Must emit `""`, `#xbox`, AND `#xbox-swap` (identical to `#xbox` for mode==3 runtime lookup).
    if ctx.is_hybrid:
        base_extracted = ctx.extracted_canvas(MENU01_PATH, 2)
        c_ps = _clone_canvas(base_extracted)
        _draw_menu01_pad2_overlays(c_ps, ButtonVariant.PS)
        ctx.emit_picture(MENU01_PATH, 2, c_ps, variant=ButtonVariant.PS)

        c_xbox = _clone_canvas(base_extracted)
        _draw_menu01_pad2_overlays(c_xbox, ButtonVariant.XBOX)
        ctx.emit_picture(MENU01_PATH, 2, c_xbox, variant=ButtonVariant.XBOX)
        ctx.emit_picture(MENU01_PATH, 2, c_xbox, variant=ButtonVariant.XBOX_SWAP)

    # 6. `menu02.xtx/02` (clean-room help bar + clean-room vector U.M.N. mail icons)
    c_menu02 = ctx.blank_canvas(MENU02_PATH, 2)
    _draw_menu02_sheet(c_menu02)
    ctx.emit_picture(MENU02_PATH, 2, c_menu02)

    # 7. `cf_rader00.xtx/00` & `01` (clean-room 4x field radar grid + glowing side bars)
    c_radar0 = ctx.blank_canvas(RADAR_PATH, 0)
    _draw_field_radar_grid(c_radar0)
    ctx.emit_picture(RADAR_PATH, 0, c_radar0)

    c_radar1 = ctx.blank_canvas(RADAR_PATH, 1)
    _draw_field_radar_bars(c_radar1)
    ctx.emit_picture(RADAR_PATH, 1, c_radar1)
