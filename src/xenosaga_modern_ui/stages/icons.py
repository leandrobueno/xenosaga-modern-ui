"""Stage: Local user-run AI-upscaled UI icon & emblem reassembly (tracked in Issues #15-#16)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..pipeline import BuildContext


def build_icons(ctx: BuildContext) -> None:
    """Placeholder stage for Issues #15-#16 (hybrid-mode only per-cell upscaled UI icons)."""
    if not ctx.is_hybrid:
        return
