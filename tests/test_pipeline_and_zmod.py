"""Unit and end-to-end zmod check/pack tests for the dual-mode build pipeline."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from xenosaga_modern_ui.canvas import ButtonVariant
from xenosaga_modern_ui.cli import main as cli_main
from xenosaga_modern_ui.pipeline import BuildContext, BuildOptions, build_mod, validate_mod_dir
from xenosaga_modern_ui.zmod import find_data_dir, find_zmod, zmod_check


def _smoke_stage_png(ctx: BuildContext) -> None:
    """Emit a minimal clean-room 4x set covering standard sheets, 4 button twins, and font #xbox strip."""
    # cur.xtx/00 (128x128 -> 512x512)
    cur = ctx.blank_canvas("data/yamamoto/stat/cur.xtx", 0)
    cur.paint_cell(0, 0, 36, 50, lambda b: b.poly([(18, 46), (32, 8), (4, 8)], (96, 208, 240, 255)))
    ctx.emit_picture("data/yamamoto/stat/cur.xtx", 0, cur)

    # cfwin.xtx/00 across all 4 button-prompt modes ("", #xbox, #swap, #xbox-swap)
    for variant in ButtonVariant:
        win = ctx.blank_canvas("data/endou/cfwin.xtx", 0)
        win.paint_cell(0, 0, 128, 128, lambda b: b.rect(0, 0, 128, 128, fill=(10, 20, 38, 255)))
        ctx.emit_picture("data/endou/cfwin.xtx", 0, win, variant=variant)

    # Synthetic font0.tex#xbox/00 (80x24 -> 320x96)
    strip = ctx.blank_canvas("data/font0.tex#xbox", 0)
    strip.paint_cell(0, 0, 20, 24, lambda b: b.ring(10, 12, 7, 1.5, (255, 255, 255, 255)))
    ctx.emit_picture("data/font0.tex#xbox", 0, strip)


class PipelineAndZmodTests(unittest.TestCase):
    def test_procedural_mode_rejects_extracted_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            opts = BuildOptions(out_dir=Path(tmp) / "out", mode="procedural", extracted_dir=Path(tmp))
            with self.assertRaises(ValueError):
                build_mod(opts)

    def test_do_not_replace_slot_blocked(self) -> None:
        def bad_stage(ctx: BuildContext) -> None:
            ctx.blank_canvas("data/endou/menu01.xtx", 10)

        with tempfile.TemporaryDirectory() as tmp:
            opts = BuildOptions(out_dir=Path(tmp) / "out", mode="procedural", stages=("menus",))
            with self.assertRaises(ValueError):
                build_mod(opts, stage_registry={"menus": bad_stage})

    def test_incomplete_button_twins_detected(self) -> None:
        def partial_stage(ctx: BuildContext) -> None:
            win = ctx.blank_canvas("data/endou/cfwin.xtx", 0)
            ctx.emit_picture("data/endou/cfwin.xtx", 0, win, variant=ButtonVariant.PS)
            ctx.emit_picture("data/endou/cfwin.xtx", 0, win, variant=ButtonVariant.XBOX)
            # Missing #swap and #xbox-swap!

        with tempfile.TemporaryDirectory() as tmp:
            opts = BuildOptions(out_dir=Path(tmp) / "out", mode="procedural", stages=("menus",))
            with self.assertRaises(RuntimeError) as cm:
                build_mod(opts, stage_registry={"menus": partial_stage})
            self.assertIn("Incomplete button-prompt twins", str(cm.exception))

    def test_cli_info_and_build_stub(self) -> None:
        self.assertEqual(cli_main(["info"]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "mod"
            rc = cli_main(["build", "--mode", "procedural", "--out", str(out_dir)])
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "mod.toml").exists())
            self.assertEqual(validate_mod_dir(out_dir), [])

    def test_e2e_zmod_check_and_pack_png_and_dds(self) -> None:
        zmod_bin = find_zmod()
        data_dir = find_data_dir()
        if zmod_bin is None or data_dir is None or not (data_dir / "data" / "x1" / "main.zpk").exists():
            self.skipTest("Local zmod binary or converted x1 data-dir not available")

        # 1. PNG build with 4 button twins + synthetic #xbox font strip + zmod check + zmod pack
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mod_dir = tmp_path / "mod_png"
            out_zpk = tmp_path / "smoke-png.zpk"
            opts = BuildOptions(
                out_dir=mod_dir,
                mode="procedural",
                scale=4,
                supersample=1,
                output_format="png",
                stages=("smoke",),
                run_check=True,
                pack_out=out_zpk,
                zmod_path=zmod_bin,
                data_dir=data_dir,
            )
            report = build_mod(opts, stage_registry={"smoke": _smoke_stage_png})
            self.assertEqual(len(report.written_textures), 6)
            self.assertIsNotNone(report.check_result)
            self.assertTrue(report.check_result.ok)
            self.assertTrue(out_zpk.exists())
            self.assertGreater(out_zpk.stat().st_size, 0)

            # Also verify zmod check directly on the packed .zpk!
            zpk_check = zmod_check(out_zpk, game="x1", zmod_path=zmod_bin, data_dir=data_dir)
            self.assertTrue(zpk_check.ok, msg=f"zmod check on .zpk failed:\n{zpk_check.stdout}\n{zpk_check.stderr}")

        # 2. DX10 RGBA8 DDS build + zmod check + zmod pack
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mod_dir = tmp_path / "mod_dds"
            out_zpk = tmp_path / "smoke-dds.zpk"
            opts = BuildOptions(
                out_dir=mod_dir,
                mode="procedural",
                scale=4,
                supersample=1,
                output_format="dds",
                dds_codec="rgba8",
                stages=("smoke",),
                run_check=True,
                pack_out=out_zpk,
                zmod_path=zmod_bin,
                data_dir=data_dir,
            )
            report = build_mod(opts, stage_registry={"smoke": _smoke_stage_png})
            self.assertEqual(len(report.written_textures), 6)
            self.assertTrue(all(p.suffix == ".dds" for p in report.written_textures))
            self.assertTrue(report.check_result.ok)
            self.assertTrue(out_zpk.exists())

            zpk_check = zmod_check(out_zpk, game="x1", zmod_path=zmod_bin, data_dir=data_dir)
            self.assertTrue(zpk_check.ok, msg=f"zmod check on DDS .zpk failed:\n{zpk_check.stdout}\n{zpk_check.stderr}")


if __name__ == "__main__":
    unittest.main()
