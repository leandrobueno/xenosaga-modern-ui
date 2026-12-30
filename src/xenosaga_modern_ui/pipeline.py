"""Dual-mode build orchestrator (clean-room procedural vs local full-hybrid) and mod validator."""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal

from PIL import Image

from .canvas import ButtonVariant, Canvas, DEFAULT_THEME, Theme
from .config import ModManifestConfig
from .dds import DdsEncoder, detect_dds_encoder, export_dds, inspect_dds
from .manifest import AtlasManifest, PictureSpec
from .zmod import ZmodResult, zmod_check, zmod_pack

BuildMode = Literal["procedural", "hybrid"]
OutputFormat = Literal["png", "dds"]

STAGE_ORDER: tuple[str, ...] = ("fonts", "menus", "battle", "icons", "portraits")
_BUTTON_SUFFIX_RE = re.compile(r"^(.*?)(#xbox-swap|#xbox|#swap)?$")


@dataclass(frozen=True)
class BuildOptions:
    """Configuration for one mod build invocation."""

    out_dir: Path
    mode: BuildMode = "procedural"
    scale: int = 4
    supersample: int = 4
    output_format: OutputFormat = "png"
    dds_codec: str = "bc7"
    dds_mips: int = 1
    dds_encoder: Path | None = None
    stages: tuple[str, ...] | None = None
    extracted_dir: Path | None = None
    upscaled_dir: Path | None = None
    portraits_dir: Path | None = None
    manifest_path: Path | None = None
    mod_toml_path: Path | None = None
    version_override: str | None = None
    font_shadow_override: bool | None = None
    font_margin_override: int | None = None
    run_check: bool = False
    pack_out: Path | None = None
    zmod_path: Path | None = None
    data_dir: Path | None = None


@dataclass
class BuildReport:
    """Summary of files emitted and checks executed by a build."""

    mode: BuildMode
    out_dir: Path
    mod_toml: Path
    written_textures: list[Path] = field(default_factory=list)
    stages_run: list[str] = field(default_factory=list)
    check_result: ZmodResult | None = None
    pack_result: ZmodResult | None = None
    packed_zpk: Path | None = None


class BuildContext:
    """Shared context passed to generator stages; enforces manifest & legal invariants."""

    def __init__(
        self,
        options: BuildOptions,
        manifest: AtlasManifest,
        mod_config: ModManifestConfig,
        *,
        theme: Theme = DEFAULT_THEME,
    ) -> None:
        self.options = options
        self.manifest = manifest
        self.mod_config = mod_config
        self.theme = theme
        self.written_textures: list[Path] = []
        self._dds_encoder: DdsEncoder | None = (
            detect_dds_encoder(options.dds_encoder)
            if options.output_format == "dds" and options.dds_codec.lower() != "rgba8"
            else None
        )

    @property
    def is_hybrid(self) -> bool:
        return self.options.mode == "hybrid"

    def require_extracted_texture(self, game_path: str, index: int) -> Path:
        """Resolve an extracted 1x PS2 PNG in hybrid mode; forbidden in clean-room procedural mode."""
        if not self.is_hybrid:
            raise PermissionError(
                f"Stage attempted to access extracted texture {game_path}/{index:02d} in clean-room procedural mode"
            )
        assert self.options.extracted_dir is not None
        # Accept either `<extracted>/textures/<path>/NN.png` or `<extracted>/<path>/NN.png`
        rel = Path(game_path) / f"{index:02d}.png"
        for root in (self.options.extracted_dir / "textures", self.options.extracted_dir):
            candidate = root / rel
            if candidate.exists():
                return candidate
        raise FileNotFoundError(
            f"Extracted texture not found for {game_path}/{index:02d} under {self.options.extracted_dir}"
        )

    def blank_canvas(self, game_path: str, index: int) -> Canvas:
        pic = self.manifest.get_picture(game_path, index)
        if pic.is_do_not_replace:
            raise ValueError(f"Refusing to create canvas for do_not_replace slot {game_path}/{index:02d}")
        return Canvas.blank(
            pic.width,
            pic.height,
            scale=self.options.scale,
            supersample=self.options.supersample,
            theme=self.theme,
        )

    def extracted_canvas(self, game_path: str, index: int) -> Canvas:
        pic = self.manifest.get_picture(game_path, index)
        if pic.is_do_not_replace:
            raise ValueError(f"Refusing to load do_not_replace slot {game_path}/{index:02d}")
        src = self.require_extracted_texture(game_path, index)
        return Canvas.from_extracted(
            src,
            pic.size,
            scale=self.options.scale,
            supersample=self.options.supersample,
            allow_hybrid=self.is_hybrid,
            theme=self.theme,
        )

    def emit_picture(
        self,
        game_path: str,
        index: int,
        image: Canvas | Image.Image,
        *,
        variant: ButtonVariant | str = ButtonVariant.PS,
    ) -> Path:
        """Validate and save one replacement picture into `<out_dir>/textures/<path><variant>/NN.<ext>`."""
        pic: PictureSpec = self.manifest.get_picture(game_path, index)
        if pic.is_do_not_replace:
            raise ValueError(
                f"Refusing to emit {game_path}/{index:02d}: marked do_not_replace in manifest"
            )
        if isinstance(image, Canvas):
            if not self.is_hybrid and not image.clean_room:
                raise PermissionError(
                    f"Refusing to emit non-clean-room canvas for {game_path}/{index:02d} in procedural mode"
                )
            rgba = image.to_rgba8()
        else:
            rgba = image.convert("RGBA") if image.mode != "RGBA" else image

        pic.validate_scaled_size(*rgba.size)
        suffix = variant.suffix if isinstance(variant, ButtonVariant) else str(variant)
        ext = "dds" if self.options.output_format == "dds" else "png"
        rel = pic.texture_relpath(variant=suffix, ext=ext)
        out_path = self.options.out_dir / "textures" / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if self.options.output_format == "dds":
            export_dds(
                rgba,
                out_path,
                codec=self.options.dds_codec,
                console_alpha=pic.console_alpha,
                mips=self.options.dds_mips,
                encoder=self._dds_encoder,
            )
        else:
            rgba.save(out_path, format="PNG")

        self.written_textures.append(out_path)
        return out_path


StageFn = Callable[[BuildContext], None]


def _default_stage_registry() -> dict[str, StageFn]:
    from .stages import STAGE_REGISTRY

    return STAGE_REGISTRY


def validate_mod_dir(mod_dir: Path, manifest: AtlasManifest | None = None) -> list[str]:
    """Validate a built mod folder against mod.toml rules, atlas manifest bounds, and button-twin parity.

    Returns a list of error strings (empty when completely valid).
    """
    errors: list[str] = []
    manifest = manifest or AtlasManifest.load()

    toml_path = mod_dir / "mod.toml"
    if not toml_path.exists():
        errors.append(f"Missing mod.toml in {mod_dir}")
    else:
        try:
            ModManifestConfig.load(toml_path)
        except Exception as exc:
            errors.append(f"Invalid mod.toml: {exc}")

    textures_root = mod_dir / "textures"
    if not textures_root.exists():
        return errors

    present_variants: dict[tuple[str, int], set[str]] = {}
    for file_path in sorted(textures_root.rglob("*")):
        if not file_path.is_file():
            continue
        if file_path.name.lower() == "index.txt":
            continue
        ext = file_path.suffix.lower()
        if ext not in (".png", ".dds"):
            errors.append(f"Unexpected file in textures/: {file_path.relative_to(mod_dir)}")
            continue
        if not file_path.stem.isdigit() or len(file_path.stem) < 2:
            errors.append(f"Invalid picture filename (expected NN.png/dds): {file_path.relative_to(mod_dir)}")
            continue

        index = int(file_path.stem)
        rel_dir = file_path.parent.relative_to(textures_root).as_posix()
        # Synthetic font strips (data/font0.tex#xbox) exist directly in the manifest
        if (rel_dir, index) in manifest._by_key:
            base_path, variant = rel_dir, ""
        else:
            m = _BUTTON_SUFFIX_RE.match(rel_dir)
            base_path = m.group(1) if m else rel_dir
            variant = (m.group(2) or "") if m else ""

        try:
            pic = manifest.get_picture(base_path, index)
        except KeyError:
            # Secondary/minigame UI sheets outside the core manifest are allowed by zmod; only verify format.
            pic = None

        if pic is not None:
            if pic.is_do_not_replace:
                errors.append(
                    f"Forbidden do_not_replace picture emitted: {file_path.relative_to(mod_dir)}"
                )
            if variant and variant not in pic.button_twins:
                errors.append(
                    f"Undeclared button variant {variant!r} on {base_path}/{index:02d}"
                )
            present_variants.setdefault((base_path, index), set()).add(variant)

        if ext == ".png":
            try:
                raw_hdr = file_path.read_bytes()[:29]
                if raw_hdr[:8] != b"\x89PNG\r\n\x1a\n":
                    errors.append(f"Corrupt PNG signature: {file_path.relative_to(mod_dir)}")
                    continue
                w, h = struct.unpack(">II", raw_hdr[16:24])
                bit_depth, color_type = raw_hdr[24], raw_hdr[25]
                if bit_depth != 8 or color_type != 6:
                    errors.append(
                        f"PNG must be 8-bit RGBA (depth=8, color_type=6), got depth={bit_depth} "
                        f"color_type={color_type}: {file_path.relative_to(mod_dir)}"
                    )
                if pic is not None:
                    pic.validate_scaled_size(w, h)
            except Exception as exc:
                errors.append(f"PNG validation failed for {file_path.relative_to(mod_dir)}: {exc}")
        else:
            try:
                info = inspect_dds(file_path)
                if pic is not None:
                    pic.validate_scaled_size(info.width, info.height)
                    if pic.console_alpha and info.codec == "BC1":
                        errors.append(
                            f"BC1 is forbidden on console-alpha picture {file_path.relative_to(mod_dir)}"
                        )
            except Exception as exc:
                errors.append(f"DDS validation failed for {file_path.relative_to(mod_dir)}: {exc}")

    # Verify button-twin parity: if a picture with required button_twins is emitted, all its twins must exist!
    for (base_path, index), variants in sorted(present_variants.items()):
        pic = manifest.get_picture(base_path, index)
        if pic.button_twins:
            expected = set(pic.all_variants())
            missing = sorted(expected - variants)
            if missing:
                errors.append(
                    f"Incomplete button-prompt twins for {base_path}/{index:02d}: missing {missing}"
                )

    return errors


def build_mod(
    options: BuildOptions,
    *,
    stage_registry: dict[str, StageFn] | None = None,
) -> BuildReport:
    """Execute the build pipeline, emit mod.toml + textures, and optionally run zmod check / pack."""
    if options.mode == "procedural":
        if any((options.extracted_dir, options.upscaled_dir, options.portraits_dir)):
            raise ValueError(
                "Clean-room --mode procedural cannot accept --extracted, --upscaled, or --portraits. "
                "Use --mode hybrid for local asset compositing."
            )
    elif options.mode == "hybrid":
        if options.extracted_dir is None or not options.extracted_dir.exists():
            raise ValueError("--mode hybrid requires an existing --extracted directory from `zmod extract`")
    else:
        raise ValueError(f"Unknown build mode: {options.mode!r}")

    manifest = AtlasManifest.load(options.manifest_path)
    base_cfg = ModManifestConfig.load(options.mod_toml_path)
    resolved_cfg = base_cfg.with_overrides(
        version=options.version_override,
        font_shadow=options.font_shadow_override,
        font_margin=options.font_margin_override,
    )

    options.out_dir.mkdir(parents=True, exist_ok=True)
    written_toml = resolved_cfg.write(options.out_dir / "mod.toml")

    registry = stage_registry if stage_registry is not None else _default_stage_registry()
    if options.stages is not None:
        selected = list(options.stages)
    elif options.mode == "procedural":
        selected = ["fonts", "menus", "battle"]
    else:
        selected = list(STAGE_ORDER)

    for stage_name in selected:
        if stage_name not in registry:
            raise ValueError(f"Unknown stage {stage_name!r} (available: {sorted(registry)})")

    ctx = BuildContext(options, manifest, resolved_cfg)
    report = BuildReport(mode=options.mode, out_dir=options.out_dir, mod_toml=written_toml)

    for stage_name in selected:
        registry[stage_name](ctx)
        report.stages_run.append(stage_name)

    report.written_textures = list(ctx.written_textures)

    local_errors = validate_mod_dir(options.out_dir, manifest)
    if local_errors:
        joined = "\n  - ".join(local_errors)
        raise RuntimeError(f"Built mod failed manifest validation:\n  - {joined}")

    if options.run_check or options.pack_out is not None:
        check_res = zmod_check(
            options.out_dir,
            game=resolved_cfg.game,
            zmod_path=options.zmod_path,
            data_dir=options.data_dir,
        )
        report.check_result = check_res
        if not check_res.ok:
            raise RuntimeError(
                f"zmod check failed (exit {check_res.returncode}):\n"
                f"{check_res.stdout}\n{check_res.stderr}".strip()
            )

    if options.pack_out is not None:
        pack_res = zmod_pack(
            options.out_dir,
            options.pack_out,
            game=resolved_cfg.game,
            zmod_path=options.zmod_path,
            data_dir=options.data_dir,
        )
        report.pack_result = pack_res
        if not pack_res.ok:
            raise RuntimeError(
                f"zmod pack failed (exit {pack_res.returncode}):\n"
                f"{pack_res.stdout}\n{pack_res.stderr}".strip()
            )
        report.packed_zpk = options.pack_out

    return report
