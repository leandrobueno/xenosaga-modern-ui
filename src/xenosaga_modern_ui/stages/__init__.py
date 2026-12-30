"""Pluggable asset generator stages (implemented incrementally across Issues #12-#18)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .battle import build_battle
from .fonts import build_fonts
from .icons import build_icons
from .menus import build_menus
from .portraits import build_portraits

if TYPE_CHECKING:
    from ..pipeline import BuildContext

STAGE_REGISTRY: dict[str, Callable[[BuildContext], None]] = {
    "fonts": build_fonts,
    "menus": build_menus,
    "battle": build_battle,
    "icons": build_icons,
    "portraits": build_portraits,
}
