"""Machine-readable Episode I UI atlas manifest loader and query helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MAX_TEXTURE_SIDE = 8192
BUTTON_MODES: tuple[str, ...] = ("", "#xbox", "#swap", "#xbox-swap")


def default_repo_root() -> Path:
    """Return the repository root (parent of src/xenosaga_modern_ui)."""
    return Path(__file__).resolve().parents[2]


def default_manifest_path(game: str = "x1") -> Path:
    """Return the default atlas manifest path for the given episode."""
    if game == "x1":
        return default_repo_root() / "docs" / "ep1-atlas-manifest.json"
    raise ValueError(f"Unsupported game id for manifest lookup: {game!r}")


@dataclass(frozen=True)
class Cell:
    """One concrete sprite/cell rectangle in 1x console pixels."""

    region_name: str
    index: int
    x: int
    y: int
    w: int
    h: int
    pipeline: str
    issue: int | None = None
    button_variant_affected: bool = False

    @property
    def box(self) -> tuple[int, int, int, int]:
        """PIL crop/paste box (x0, y0, x1, y1) at 1x."""
        return (self.x, self.y, self.x + self.w, self.y + self.h)

    def scaled_box(self, scale: int) -> tuple[int, int, int, int]:
        """PIL crop/paste box (x0, y0, x1, y1) at integer scale."""
        return (
            self.x * scale,
            self.y * scale,
            (self.x + self.w) * scale,
            (self.y + self.h) * scale,
        )


@dataclass(frozen=True)
class RegionSpec:
    """A single rect or grid region inside a picture."""

    name: str
    pipeline: str
    issue: int | None = None
    rect: tuple[int, int, int, int] | None = None
    grid: dict[str, int] | None = None
    button_variant_affected: bool = False
    notes: str = ""

    def expand_cells(self) -> list[Cell]:
        """Expand a rect or grid definition into individual Cell entries."""
        if self.rect is not None:
            x, y, w, h = self.rect
            return [
                Cell(
                    region_name=self.name,
                    index=0,
                    x=x,
                    y=y,
                    w=w,
                    h=h,
                    pipeline=self.pipeline,
                    issue=self.issue,
                    button_variant_affected=self.button_variant_affected,
                )
            ]
        if self.grid is not None:
            g = self.grid
            ox, oy = g["x"], g["y"]
            cw, ch = g["cell_w"], g["cell_h"]
            sx = g.get("stride_x", cw)
            sy = g.get("stride_y", ch)
            cols, rows = g["cols"], g["rows"]
            limit = g.get("count", cols * rows)
            cells: list[Cell] = []
            idx = 0
            for r in range(rows):
                for c in range(cols):
                    if idx >= limit:
                        return cells
                    cells.append(
                        Cell(
                            region_name=self.name,
                            index=idx,
                            x=ox + c * sx,
                            y=oy + r * sy,
                            w=cw,
                            h=ch,
                            pipeline=self.pipeline,
                            issue=self.issue,
                            button_variant_affected=self.button_variant_affected,
                        )
                    )
                    idx += 1
            return cells
        raise ValueError(f"Region {self.name!r} has neither 'rect' nor 'grid'")


@dataclass(frozen=True)
class PictureSpec:
    """One picture index inside a texture twin."""

    game_path: str
    index: int
    width: int
    height: int
    pipeline: str
    clean_room_safe: bool
    console_alpha: bool = False
    button_twins: tuple[str, ...] = ()
    issues: tuple[int, ...] = ()
    kind: str | None = None
    base: str | None = None
    buffer_width: int | None = None
    pixel_format: str | None = None
    palette: str | None = None
    notes: str = ""
    regions: tuple[RegionSpec, ...] = ()

    @property
    def size(self) -> tuple[int, int]:
        return (self.width, self.height)

    @property
    def is_do_not_replace(self) -> bool:
        return self.pipeline == "do_not_replace"

    @property
    def is_synthetic(self) -> bool:
        return "#" in self.game_path

    def all_variants(self) -> tuple[str, ...]:
        """Return all variant suffixes required for this picture (base '' + button_twins)."""
        return ("",) + self.button_twins

    def texture_relpath(self, variant: str = "", ext: str = "png") -> Path:
        """Relative path under a mod's textures/ folder, e.g. data/endou/cfwin.xtx#xbox/00.png."""
        if variant and variant not in self.button_twins:
            raise ValueError(
                f"Variant {variant!r} is not declared for {self.game_path}/{self.index:02d} "
                f"(allowed: {self.button_twins})"
            )
        clean_ext = ext.lstrip(".")
        return Path(f"{self.game_path}{variant}") / f"{self.index:02d}.{clean_ext}"

    def validate_scaled_size(self, width: int, height: int) -> int:
        """Verify (width, height) is an exact integer multiple of 1x size within Project Zohar limits."""
        if width <= 0 or height <= 0:
            raise ValueError(f"Non-positive texture size: {width}x{height}")
        if width > MAX_TEXTURE_SIDE or height > MAX_TEXTURE_SIDE:
            raise ValueError(
                f"{self.game_path}/{self.index:02d}: {width}x{height} exceeds max side {MAX_TEXTURE_SIDE}"
            )
        if width % self.width != 0 or height % self.height != 0:
            raise ValueError(
                f"{self.game_path}/{self.index:02d}: {width}x{height} is not an integer multiple "
                f"of {self.width}x{self.height}"
            )
        sx = width // self.width
        sy = height // self.height
        if sx != sy:
            raise ValueError(
                f"{self.game_path}/{self.index:02d}: non-uniform scale ({sx}x vs {sy}x) "
                f"for {width}x{height} vs {self.width}x{self.height}"
            )
        return sx

    def cells(self, pipeline: str | None = None) -> list[Cell]:
        """Return all expanded cells, optionally filtered by pipeline category."""
        out: list[Cell] = []
        for region in self.regions:
            if pipeline is None or region.pipeline == pipeline:
                out.extend(region.expand_cells())
        return out


@dataclass(frozen=True)
class TwinSpec:
    """One game texture twin (or synthetic #xbox font strip) containing 1+ pictures."""

    game_path: str
    role: str
    pictures: tuple[PictureSpec, ...]

    @property
    def is_synthetic(self) -> bool:
        return "#" in self.game_path


@dataclass(frozen=True)
class AtlasManifest:
    """Parsed Episode I UI atlas manifest."""

    schema_version: int
    game: str
    engine_baseline: str
    default_scale: int
    aspect_correction_round: float
    button_modes: tuple[str, ...]
    twins: tuple[TwinSpec, ...]
    _by_key: dict[tuple[str, int], PictureSpec] = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, path: Path | None = None, game: str = "x1") -> AtlasManifest:
        manifest_path = path or default_manifest_path(game)
        raw: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))

        twins: list[TwinSpec] = []
        by_key: dict[tuple[str, int], PictureSpec] = {}
        for t_raw in raw["twins"]:
            gp = t_raw["game_path"]
            pics: list[PictureSpec] = []
            for p_raw in t_raw["pictures"]:
                regions = tuple(
                    RegionSpec(
                        name=r["name"],
                        pipeline=r["pipeline"],
                        issue=r.get("issue"),
                        rect=tuple(r["rect"]) if "rect" in r else None,
                        grid=dict(r["grid"]) if "grid" in r else None,
                        button_variant_affected=bool(r.get("button_variant_affected", False)),
                        notes=r.get("notes", ""),
                    )
                    for r in p_raw.get("regions", ())
                )
                pic = PictureSpec(
                    game_path=gp,
                    index=int(p_raw["index"]),
                    width=int(p_raw["size"][0]),
                    height=int(p_raw["size"][1]),
                    pipeline=p_raw["pipeline"],
                    clean_room_safe=bool(p_raw.get("clean_room_safe", False)),
                    console_alpha=bool(p_raw.get("console_alpha", False)),
                    button_twins=tuple(p_raw.get("button_twins", ())),
                    issues=tuple(int(i) for i in p_raw.get("issues", ())),
                    kind=p_raw.get("kind"),
                    base=p_raw.get("base"),
                    buffer_width=p_raw.get("buffer_width"),
                    pixel_format=p_raw.get("format"),
                    palette=p_raw.get("palette"),
                    notes=p_raw.get("notes", ""),
                    regions=regions,
                )
                pics.append(pic)
                by_key[(gp, pic.index)] = pic
            twins.append(TwinSpec(game_path=gp, role=t_raw.get("role", ""), pictures=tuple(pics)))

        manifest = cls(
            schema_version=int(raw["schema_version"]),
            game=raw["game"],
            engine_baseline=raw.get("engine_baseline", ""),
            default_scale=int(raw.get("default_scale", 4)),
            aspect_correction_round=float(raw.get("aspect_correction_round", (512 / 448) / (4 / 3))),
            button_modes=tuple(raw.get("button_modes", BUTTON_MODES)),
            twins=tuple(twins),
            _by_key=by_key,
        )
        manifest.validate()
        return manifest

    def validate(self) -> None:
        """Validate every region lies strictly inside its picture dimensions."""
        for twin in self.twins:
            for pic in twin.pictures:
                for variant in pic.button_twins:
                    if variant not in BUTTON_MODES or not variant:
                        raise ValueError(f"Invalid button_twin {variant!r} on {pic.game_path}/{pic.index:02d}")
                for reg in pic.regions:
                    for cell in reg.expand_cells():
                        if cell.x < 0 or cell.y < 0 or cell.x + cell.w > pic.width or cell.y + cell.h > pic.height:
                            raise ValueError(
                                f"Cell {reg.name}[{cell.index}] ({cell.x},{cell.y},{cell.w}x{cell.h}) "
                                f"exceeds {pic.game_path}/{pic.index:02d} ({pic.width}x{pic.height})"
                            )

    def get_picture(self, game_path: str, index: int) -> PictureSpec:
        """Look up a PictureSpec by normalized game_path and picture index."""
        normalized = game_path.replace("\\", "/")
        try:
            return self._by_key[(normalized, index)]
        except KeyError as exc:
            raise KeyError(f"Unknown picture in manifest: {normalized}/{index:02d}") from exc

    def all_pictures(self) -> list[PictureSpec]:
        return [pic for twin in self.twins for pic in twin.pictures]

    def extractable_game_paths(self) -> list[str]:
        """Return real game file paths suitable for `zmod extract` (excluding synthetic #xbox strips)."""
        return [t.game_path for t in self.twins if not t.is_synthetic]

    def do_not_replace_keys(self) -> set[tuple[str, int]]:
        return {(p.game_path, p.index) for p in self.all_pictures() if p.is_do_not_replace}

    def clean_room_pictures(self) -> list[PictureSpec]:
        return [p for p in self.all_pictures() if p.clean_room_safe and not p.is_do_not_replace]

    def pictures_for_pipeline(self, pipeline: str) -> list[PictureSpec]:
        return [p for p in self.all_pictures() if p.pipeline == pipeline]
