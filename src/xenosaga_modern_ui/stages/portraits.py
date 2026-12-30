"""Stage: Local user-run restored portrait reassembly (tracked in Issues #17-#18)."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..pipeline import BuildContext


def build_portraits(ctx: BuildContext) -> None:
    """Placeholder stage for Issues #17-#18 (hybrid-mode only 64x93, 63x48, and 40x80 portraits)."""
    if not ctx.is_hybrid:
        return
