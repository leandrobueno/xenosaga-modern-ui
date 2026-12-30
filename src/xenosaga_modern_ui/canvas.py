"""Clean-room supersampled 2D drawing primitives and button-variant definitions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

# Episode I's 512x448 framebuffer displays at 4:3, so horizontal coordinates stretch by 7/6.
# Multiplying circular artwork widths by ROUND (= 6/7) keeps circles visually round on screen.
ROUND: float = (512.0 / 448.0) / (4.0 / 3.0)


class ButtonVariant(str, Enum):
    """Project Zohar's 4 runtime button-prompt twin modes (x1_battle_ui.c:340)."""

    PS = ""
    XBOX = "#xbox"
    PS_SWAP = "#swap"
    XBOX_SWAP = "#xbox-swap"

    @property
    def suffix(self) -> str:
        return self.value

    @property
    def is_xbox(self) -> bool:
        return self in (ButtonVariant.XBOX, ButtonVariant.XBOX_SWAP)

    @property
    def is_swapped(self) -> bool:
        return self in (ButtonVariant.PS_SWAP, ButtonVariant.XBOX_SWAP)

    def face_order(self) -> tuple[str, str, str, str]:
        """Face button symbols in Episode I atlas cell order (cols 0..3: Circle, Square, Triangle, Cross)."""
        if self is ButtonVariant.PS:
            return ("circle", "square", "triangle", "cross")
        if self is ButtonVariant.PS_SWAP:
            return ("cross", "square", "triangle", "circle")
        if self is ButtonVariant.XBOX:
            return ("B", "X", "Y", "A")
        return ("A", "X", "Y", "B")

    def shoulder_names(self) -> tuple[str, str, str, str]:
        """Shoulder button labels in (R1, R2, L1, L2) / (RB, RT, LB, LT) order."""
        if self.is_xbox:
            return ("RB", "RT", "LB", "LT")
        return ("R1", "R2", "L1", "L2")

    def select_name(self) -> str:
        return "BACK" if self.is_xbox else "SELECT"


@dataclass(frozen=True)
class Theme:
    """Shared color tokens for Xenosaga Modern UI procedural artwork."""

    ink: tuple[int, int, int] = (8, 14, 28)
    navy: tuple[int, int, int] = (14, 26, 48)
    line: tuple[int, int, int] = (96, 208, 240)
    white: tuple[int, int, int] = (238, 244, 250)
    amber: tuple[int, int, int] = (255, 184, 84)
    num: tuple[int, int, int] = (190, 196, 204)
    tile: tuple[int, int, int] = (24, 40, 66)
    edge: tuple[int, int, int] = (62, 104, 142)


DEFAULT_THEME = Theme()


class Brush:
    """Supersampled vector-style painter operating in 1x console-pixel coordinates."""

    def __init__(self, layer: Image.Image, k: int) -> None:
        self.layer = layer
        self.k = k
        self.draw = ImageDraw.Draw(layer)

    def poly(
        self,
        points: list[tuple[float, float]],
        fill: tuple[int, ...],
    ) -> None:
        k = self.k
        self.draw.polygon([(x * k, y * k) for x, y in points], fill=fill)

    def rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        fill: tuple[int, ...] | None = None,
        line: tuple[int, ...] | None = None,
        width: float = 0.8,
        radius: float = 0.0,
    ) -> None:
        k = self.k
        self.draw.rounded_rectangle(
            (x0 * k, y0 * k, x1 * k - 1, y1 * k - 1),
            radius=radius * k,
            fill=fill,
            outline=line,
            width=max(1, round(width * k)) if line is not None else 0,
        )

    def ring(
        self,
        cx: float,
        cy: float,
        r: float,
        width: float,
        fill: tuple[int, ...],
        inside: tuple[int, ...] | None = None,
    ) -> None:
        k = self.k
        self.draw.ellipse(
            ((cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k),
            fill=inside,
            outline=fill,
            width=max(1, round(width * k)),
        )

    def path(
        self,
        points: list[tuple[float, float]],
        width: float,
        fill: tuple[int, ...],
    ) -> None:
        k = self.k
        self.draw.line([(x * k, y * k) for x, y in points], fill=fill, width=max(1, round(width * k)), joint="curve")
        r = width / 2.0
        for x, y in points:
            self.draw.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), fill=fill)

    def text(
        self,
        s: str,
        font: ImageFont.FreeTypeFont,
        fill: tuple[int, int, int],
        base: float,
        *,
        cx: float | None = None,
        x: float | None = None,
        room: float | None = None,
        wide: float = 1.0,
    ) -> None:
        k = self.k
        bbox = font.getbbox(s, anchor="ls")
        w = bbox[2] - bbox[0]
        if w <= 0:
            return
        mask = Image.new("L", (w, self.layer.height), 0)
        ImageDraw.Draw(mask).text((-bbox[0], round(base * k)), s, fill=255, font=font, anchor="ls")
        target_w = round(w * wide)
        if room is not None:
            target_w = min(target_w, round(room * k))
        target_w = max(1, target_w)
        if target_w != w:
            mask = mask.resize((target_w, mask.height), Image.Resampling.LANCZOS)
        if cx is not None:
            left = round(cx * k - target_w / 2.0)
        elif x is not None:
            left = round(x * k)
        else:
            left = 0
        self.layer.paste(Image.new("RGBA", mask.size, fill + (255,)), (left, 0), mask)


class Canvas:
    """Target HD texture sheet supporting strict clean-room vs hybrid initialization."""

    def __init__(
        self,
        image: Image.Image,
        base_size: tuple[int, int],
        scale: int = 4,
        supersample: int = 4,
        *,
        clean_room: bool = True,
        theme: Theme = DEFAULT_THEME,
    ) -> None:
        if image.mode != "RGBA":
            image = image.convert("RGBA")
        expected = (base_size[0] * scale, base_size[1] * scale)
        if image.size != expected:
            raise ValueError(f"Canvas image size {image.size} does not match expected {expected}")
        self.image = image
        self.base_size = base_size
        self.scale = scale
        self.supersample = supersample
        self.k = scale * supersample
        self.clean_room = clean_room
        self.theme = theme

    @classmethod
    def blank(
        cls,
        width: int,
        height: int,
        scale: int = 4,
        supersample: int = 4,
        *,
        fill: tuple[int, int, int, int] = (0, 0, 0, 0),
        theme: Theme = DEFAULT_THEME,
    ) -> Canvas:
        """Create a 100% clean-room blank RGBA canvas (zero extracted game pixels)."""
        im = Image.new("RGBA", (width * scale, height * scale), fill)
        return cls(im, (width, height), scale=scale, supersample=supersample, clean_room=True, theme=theme)

    @classmethod
    def from_extracted(
        cls,
        source_path: Path,
        expected_size: tuple[int, int],
        scale: int = 4,
        supersample: int = 4,
        *,
        allow_hybrid: bool,
        theme: Theme = DEFAULT_THEME,
    ) -> Canvas:
        """Load a user-extracted PS2 texture as base canvas (hybrid mode ONLY)."""
        if not allow_hybrid:
            raise PermissionError(
                f"Refusing to read extracted asset {source_path} during clean-room procedural build"
            )
        src = Image.open(source_path).convert("RGBA")
        if src.size != expected_size:
            raise ValueError(
                f"Extracted texture {source_path} has size {src.size}, expected {expected_size}"
            )
        resized = src.resize(
            (expected_size[0] * scale, expected_size[1] * scale),
            Image.Resampling.NEAREST,
        )
        return cls(resized, expected_size, scale=scale, supersample=supersample, clean_room=False, theme=theme)

    def clear_rect(self, x: int, y: int, w: int, h: int, fill: tuple[int, int, int, int] = (0, 0, 0, 0)) -> None:
        s = self.scale
        self.image.paste(fill, (x * s, y * s, (x + w) * s, (y + h) * s))

    def paste_cell(self, cell_image: Image.Image, x: int, y: int, w: int, h: int) -> None:
        """Paste an externally generated (AI-upscaled or restored portrait) cell at exact scaled coords."""
        s = self.scale
        expected = (w * s, h * s)
        rgba = cell_image.convert("RGBA") if cell_image.mode != "RGBA" else cell_image
        if rgba.size != expected:
            raise ValueError(
                f"Cell image size {rgba.size} does not match expected {expected} for ({x},{y},{w}x{h}) @ {s}x"
            )
        self.image.paste(rgba, (x * s, y * s))

    def paint_cell(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        paint: Callable[[Brush], None],
        *,
        outline: float = 0.0,
        cut: bool = False,
        squeeze: float = 1.0,
        ink: tuple[int, int, int] | None = None,
    ) -> None:
        """Supersample-draw a single cell cleanly with premultiplied downsampling and optional dark rim."""
        s = self.scale
        k = self.k
        rim_color = ink if ink is not None else self.theme.ink
        layer = Image.new("RGBA", (round(w * k), round(h * k)), rim_color + (0,))
        paint(Brush(layer, k))
        alpha = layer.getchannel("A")
        if outline > 0.0:
            rim = alpha.filter(ImageFilter.GaussianBlur(outline * k * 0.55)).point(
                lambda v: 255 if v > 28 else 0
            )
            under = Image.new("RGBA", layer.size, rim_color + (0,))
            under.putalpha(ImageChops.lighter(rim, alpha))
            layer = Image.alpha_composite(under, layer)
        else:
            layer = Image.alpha_composite(Image.new("RGBA", layer.size, rim_color + (0,)), layer)
        if squeeze != 1.0:
            narrow_w = max(1, round(layer.width * squeeze))
            narrow = layer.convert("RGBa").resize((narrow_w, layer.height), Image.Resampling.LANCZOS)
            centered = Image.new("RGBa", layer.size, (0, 0, 0, 0))
            centered.paste(narrow, ((layer.width - narrow_w) // 2, 0))
            layer = centered.convert("RGBA")
        small = layer.convert("RGBa").resize((round(w * s), round(h * s)), Image.Resampling.BOX).convert("RGBA")
        if cut:
            solid = Image.new("RGBA", small.size, rim_color + (255,))
            solid.alpha_composite(small)
            solid.putalpha(small.getchannel("A").point(lambda v: 255 if v >= 128 else 0))
            small = solid
        self.image.paste(small, (round(x * s), round(y * s)))

    def to_rgba8(self) -> Image.Image:
        """Return a verified 8-bit RGBA Pillow Image ready for Project Zohar PNG or DDS export."""
        return self.image.convert("RGBA") if self.image.mode != "RGBA" else self.image
