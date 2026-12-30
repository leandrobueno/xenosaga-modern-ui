"""Stage: 4x HD font atlases & inline button glyphs (tracked in Issue #12)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..pipeline import BuildContext


def build_fonts(ctx: BuildContext) -> None:
    """Placeholder stage for Issue #12 (font0.tex, font1.tex, and #xbox glyph strips)."""
    _ = ctx
