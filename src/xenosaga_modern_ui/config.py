"""Project Zohar mod.toml parser, validator, and writer."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

from .manifest import default_repo_root

VALID_MOD_ID = re.compile(r"^[a-z0-9._-]+$")
VALID_GAMES = frozenset({"x1", "x2", "x3"})


def _toml_escape(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


@dataclass(frozen=True)
class ModManifestConfig:
    """Typed mirror of Project Zohar's ZmodManifest (base/include/zohar/zmod.h)."""

    id: str
    name: str
    version: str
    game: str = "x1"
    author: str = ""
    description: str = ""
    font_shadow: bool | None = None
    font_margin: int | None = None
    caption_background: bool | int | None = None

    def validate(self) -> None:
        if not self.id or not VALID_MOD_ID.match(self.id) or len(self.id) >= 64:
            raise ValueError(
                f"Invalid mod id {self.id!r}: must be 1..63 chars matching [a-z0-9._-]"
            )
        if not self.name or len(self.name) >= 128:
            raise ValueError(f"Invalid mod name {self.name!r}: must be 1..127 chars")
        if not self.version or len(self.version) >= 32:
            raise ValueError(f"Invalid mod version {self.version!r}: must be 1..31 chars")
        if self.game not in VALID_GAMES:
            raise ValueError(f"Invalid game {self.game!r}: expected one of {sorted(VALID_GAMES)}")
        if len(self.author) >= 128:
            raise ValueError("mod.toml author exceeds 127 characters")
        if len(self.description) >= 1024:
            raise ValueError("mod.toml description exceeds 1023 characters")
        if self.font_shadow is not None and not isinstance(self.font_shadow, bool):
            raise ValueError("font_shadow must be a boolean")
        if self.font_margin is not None:
            if isinstance(self.font_margin, bool) or not isinstance(self.font_margin, int):
                raise ValueError("font_margin must be an integer 0..4")
            if not (0 <= self.font_margin <= 4):
                raise ValueError(f"font_margin={self.font_margin} out of range (expected 0..4)")
        if self.caption_background is not None:
            if isinstance(self.caption_background, bool):
                pass
            elif isinstance(self.caption_background, int):
                if not (0 <= self.caption_background <= 100):
                    raise ValueError(
                        f"caption_background={self.caption_background} out of range (expected 0..100)"
                    )
            else:
                raise ValueError("caption_background must be a bool or integer 0..100")

    def with_overrides(
        self,
        *,
        mod_id: str | None = None,
        name: str | None = None,
        version: str | None = None,
        font_shadow: bool | None = None,
        font_margin: int | None = None,
        caption_background: bool | int | None = None,
    ) -> ModManifestConfig:
        updated = replace(
            self,
            id=mod_id if mod_id is not None else self.id,
            name=name if name is not None else self.name,
            version=version if version is not None else self.version,
            font_shadow=font_shadow if font_shadow is not None else self.font_shadow,
            font_margin=font_margin if font_margin is not None else self.font_margin,
            caption_background=(
                caption_background if caption_background is not None else self.caption_background
            ),
        )
        updated.validate()
        return updated

    def to_toml(self) -> str:
        """Render a clean Project Zohar v0.5.0+ mod.toml document."""
        self.validate()
        lines = [
            f"id = {_toml_escape(self.id)}",
            f"name = {_toml_escape(self.name)}",
            f"version = {_toml_escape(self.version)}",
            f"game = {_toml_escape(self.game)}",
        ]
        if self.author:
            lines.append(f"author = {_toml_escape(self.author)}")
        if self.description:
            lines.append(f"description = {_toml_escape(self.description)}")
        if self.font_shadow is not None:
            lines.append(f"font_shadow = {'true' if self.font_shadow else 'false'}")
        if self.font_margin is not None:
            lines.append(f"font_margin = {self.font_margin}")
        if self.caption_background is not None:
            if isinstance(self.caption_background, bool):
                val = "true" if self.caption_background else "false"
            else:
                val = str(self.caption_background)
            lines.append(f"caption_background = {val}")
        return "\n".join(lines) + "\n"

    def write(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_toml(), encoding="utf-8", newline="\n")
        return path

    @classmethod
    def load(cls, path: Path | None = None) -> ModManifestConfig:
        toml_path = path or (default_repo_root() / "mod.toml")
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        cfg = cls(
            id=str(data["id"]),
            name=str(data["name"]),
            version=str(data["version"]),
            game=str(data["game"]),
            author=str(data.get("author", "")),
            description=str(data.get("description", "")),
            font_shadow=data.get("font_shadow"),
            font_margin=data.get("font_margin"),
            caption_background=data.get("caption_background"),
        )
        cfg.validate()
        return cfg
