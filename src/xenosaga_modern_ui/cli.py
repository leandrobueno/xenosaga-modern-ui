"""Command-line interface for Xenosaga Modern UI."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from . import __version__
from .config import ModManifestConfig
from .dds import SUPPORTED_CODECS, detect_dds_encoder
from .manifest import AtlasManifest
from .pipeline import BuildOptions, STAGE_ORDER, build_mod, validate_mod_dir
from .zmod import find_data_dir, find_zmod, zmod_check, zmod_extract, zmod_pack


def _cmd_info(args: argparse.Namespace) -> int:
    manifest = AtlasManifest.load(args.manifest)
    cfg = ModManifestConfig.load(args.mod_toml)
    pics = manifest.all_pictures()
    pipeline_counts = Counter(p.pipeline for p in pics)
    clean_room_count = len(manifest.clean_room_pictures())
    do_not_replace_count = len(manifest.do_not_replace_keys())
    total_regions = sum(len(p.regions) for p in pics)
    total_cells = sum(len(p.cells()) for p in pics)

    zmod_bin = find_zmod(args.zmod)
    data_dir = find_data_dir(args.data_dir)
    dds_enc = detect_dds_encoder(args.dds_encoder)

    print(f"Xenosaga Modern UI v{__version__}")
    print(f"  Mod ID        : {cfg.id} ({cfg.name} v{cfg.version}, game={cfg.game})")
    print(f"  Engine target : {manifest.engine_baseline}")
    print(
        f"  Atlas manifest: {len(manifest.twins)} twins, {len(pics)} pictures, "
        f"{total_regions} regions ({total_cells} expanded cells)"
    )
    print(
        f"  Build split   : {clean_room_count} clean-room safe, "
        f"{do_not_replace_count} do_not_replace"
    )
    print("  By pipeline   : " + ", ".join(f"{k}={v}" for k, v in sorted(pipeline_counts.items())))
    print(f"  zmod CLI      : {zmod_bin or 'not found (set ZMOD_PATH or pass --zmod)'}")
    print(f"  Zohar data-dir: {data_dir or 'not found (set ZOHAR_DATA_DIR or pass --data-dir)'}")
    print(
        "  DDS encoder   : "
        + (f"{dds_enc.kind} ({dds_enc.executable})" if dds_enc else "none on PATH (built-in rgba8 DDS only)")
    )
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    font_shadow: bool | None = None
    if args.font_shadow == "true":
        font_shadow = True
    elif args.font_shadow == "false":
        font_shadow = False

    stages = tuple(args.stages) if args.stages else None
    opts = BuildOptions(
        out_dir=args.out,
        mode=args.mode,
        scale=args.scale,
        supersample=args.supersample,
        output_format=args.format,
        dds_codec=args.dds_codec,
        dds_mips=args.dds_mips,
        dds_encoder=args.dds_encoder,
        stages=stages,
        extracted_dir=args.extracted,
        upscaled_dir=args.upscaled,
        portraits_dir=args.portraits,
        manifest_path=args.manifest,
        mod_toml_path=args.mod_toml,
        version_override=args.version,
        font_shadow_override=font_shadow,
        font_margin_override=args.font_margin,
        run_check=args.check,
        pack_out=args.pack,
        zmod_path=args.zmod,
        data_dir=args.data_dir,
    )
    report = build_mod(opts)
    print(
        f"Built [{report.mode}] -> {report.out_dir} "
        f"(stages={','.join(report.stages_run)}, textures={len(report.written_textures)})"
    )
    if report.check_result is not None:
        print("zmod check    : OK")
        if report.check_result.stdout.strip():
            print(report.check_result.stdout.rstrip())
    if report.packed_zpk is not None:
        print(f"zmod pack     : {report.packed_zpk}")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    target: Path = args.target
    if target.is_dir():
        manifest = AtlasManifest.load(args.manifest)
        errors = validate_mod_dir(target, manifest)
        if errors:
            print("Manifest validation failed:", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
            return 1
        print(f"Manifest check: OK ({target})")

    if not args.skip_zmod:
        res = zmod_check(target, game=args.game, zmod_path=args.zmod, data_dir=args.data_dir)
        if res.stdout.strip():
            print(res.stdout.rstrip())
        if res.stderr.strip():
            print(res.stderr.rstrip(), file=sys.stderr)
        return res.returncode
    return 0


def _cmd_pack(args: argparse.Namespace) -> int:
    mod_dir: Path = args.mod_dir
    manifest = AtlasManifest.load(args.manifest)
    errors = validate_mod_dir(mod_dir, manifest)
    if errors:
        print("Manifest validation failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if not args.skip_check:
        check_res = zmod_check(mod_dir, game=args.game, zmod_path=args.zmod, data_dir=args.data_dir)
        if check_res.stdout.strip():
            print(check_res.stdout.rstrip())
        if not check_res.ok:
            if check_res.stderr.strip():
                print(check_res.stderr.rstrip(), file=sys.stderr)
            return check_res.returncode

    pack_res = zmod_pack(
        mod_dir,
        args.out,
        game=args.game,
        zmod_path=args.zmod,
        data_dir=args.data_dir,
    )
    if pack_res.stdout.strip():
        print(pack_res.stdout.rstrip())
    if pack_res.stderr.strip():
        print(pack_res.stderr.rstrip(), file=sys.stderr)
    return pack_res.returncode


def _cmd_extract_ui(args: argparse.Namespace) -> int:
    manifest = AtlasManifest.load(args.manifest)
    patterns = manifest.extractable_game_paths()
    res = zmod_extract(
        args.out,
        patterns,
        game=manifest.game,
        zmod_path=args.zmod,
        data_dir=args.data_dir,
        quiet=args.quiet,
    )
    if res.stdout.strip():
        print(res.stdout.rstrip())
    if res.stderr.strip():
        print(res.stderr.rstrip(), file=sys.stderr)
    return res.returncode


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xenosaga-modern-ui",
        description="Build, validate, and pack Xenosaga Modern UI mods for Project Zohar.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--manifest", type=Path, default=None, help="Path to ep1-atlas-manifest.json")
    common.add_argument("--mod-toml", type=Path, default=None, help="Path to base mod.toml")
    common.add_argument("--zmod", type=Path, default=None, help="Path to Project Zohar zmod binary")
    common.add_argument("--data-dir", type=Path, default=None, help="Project Zohar user data directory")

    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", parents=[common], help="Inspect manifest, toolchain, and encoders")
    p_info.add_argument("--dds-encoder", type=Path, default=None, help="Explicit path to texconv/etc.")
    p_info.set_defaults(func=_cmd_info)

    p_build = sub.add_parser("build", parents=[common], help="Build a procedural or local hybrid mod folder")
    p_build.add_argument("--mode", choices=("procedural", "hybrid"), default="procedural")
    p_build.add_argument("--out", type=Path, default=Path("dist/xenosaga-modern-ui"))
    p_build.add_argument("--scale", type=int, default=4, help="Integer scale factor (default: 4)")
    p_build.add_argument("--supersample", type=int, default=4, help="Internal supersampling factor (default: 4)")
    p_build.add_argument("--format", choices=("png", "dds"), default="png")
    p_build.add_argument("--dds-codec", choices=SUPPORTED_CODECS, default="bc7")
    p_build.add_argument("--dds-mips", type=int, default=1, help="DDS mipmap levels (default: 1)")
    p_build.add_argument("--dds-encoder", type=Path, default=None, help="Explicit path to texconv/etc.")
    p_build.add_argument("--stages", nargs="+", choices=STAGE_ORDER, default=None)
    p_build.add_argument("--extracted", type=Path, default=None, help="Local zmod-extracted UI dir (hybrid only)")
    p_build.add_argument("--upscaled", type=Path, default=None, help="Local AI-upscaled icon cache (hybrid only)")
    p_build.add_argument("--portraits", type=Path, default=None, help="Local restored portrait cache (hybrid only)")
    p_build.add_argument("--version", dest="version", default=None, help="Override mod.toml version")
    p_build.add_argument("--font-shadow", choices=("true", "false"), default=None)
    p_build.add_argument("--font-margin", type=int, choices=(0, 1, 2, 3, 4), default=None)
    p_build.add_argument("--check", action="store_true", help="Run `zmod check` after building")
    p_build.add_argument("--pack", type=Path, default=None, help="Run `zmod pack` into this .zpk path")
    p_build.set_defaults(func=_cmd_build)

    p_check = sub.add_parser("check", parents=[common], help="Validate a mod folder or .zpk pack")
    p_check.add_argument("target", type=Path, help="Mod folder or .zpk pack to validate")
    p_check.add_argument("--game", default="x1", choices=("x1", "x2", "x3"))
    p_check.add_argument("--skip-zmod", action="store_true", help="Run local manifest checks only")
    p_check.set_defaults(func=_cmd_check)

    p_pack = sub.add_parser("pack", parents=[common], help="Validate and pack a mod folder into a .zpk")
    p_pack.add_argument("mod_dir", type=Path, help="Built mod folder containing mod.toml")
    p_pack.add_argument("--out", type=Path, default=None, help="Output .zpk path")
    p_pack.add_argument("--game", default="x1", choices=("x1", "x2", "x3"))
    p_pack.add_argument("--skip-check", action="store_true", help="Skip `zmod check` before packing")
    p_pack.set_defaults(func=_cmd_pack)

    p_extract = sub.add_parser(
        "extract-ui",
        parents=[common],
        help="Extract ONLY Episode I UI textures locally via `zmod extract` (for hybrid builds)",
    )
    p_extract.add_argument("--out", type=Path, default=Path("extracted/x1"))
    p_extract.add_argument("--quiet", action="store_true")
    p_extract.set_defaults(func=_cmd_extract_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
