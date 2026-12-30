"""Unit and end-to-end tests for Episode I 4x HD Inter font generation (Issue #12)."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from xenosaga_modern_ui.pipeline import BuildOptions, build_mod
from xenosaga_modern_ui.stages.fonts import (
    ALPHA_NOISE_FLOOR,
    CELL_H,
    CELL_W,
    EP1_FONT_SPECS,
    EP1_PROPORTIONAL_SLOTS,
    GRID_COLS,
    PROPORTIONAL_FIRST_CELL,
    decode_width_entry,
    default_fonts_dir,
    generate_proportional_sheet,
    generate_xbox_button_strip,
    load_ep1_font_metrics,
    prop_for_slot,
)
from xenosaga_modern_ui.zmod import find_data_dir, find_zmod, zmod_check


class FontStageTests(unittest.TestCase):
    def test_bundled_inter_fonts_and_ofl_license_exist(self) -> None:
        fdir = default_fonts_dir()
        for name in ("Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "OFL.txt"):
            p = fdir / name
            self.assertTrue(p.exists(), f"Missing bundled font file: {p}")
        ofl = (fdir / "OFL.txt").read_text(encoding="utf-8")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", ofl)

    def test_all_printable_ascii_and_accents_mapped(self) -> None:
        values = set(EP1_PROPORTIONAL_SLOTS.values())
        for code in range(33, 127):
            self.assertIn(chr(code), values, f"ASCII char {chr(code)!r} missing from proportional map")
        # Verify exact x1_text_forms.cpp accent order (catching v0.7's swapped acute/grave bug)
        self.assertEqual(EP1_PROPORTIONAL_SLOTS[8], "É")
        self.assertEqual(EP1_PROPORTIONAL_SLOTS[11], "È")
        self.assertEqual(EP1_PROPORTIONAL_SLOTS[44], "fi")
        self.assertEqual(EP1_PROPORTIONAL_SLOTS[45], "fl")
        self.assertEqual(EP1_PROPORTIONAL_SLOTS[134], "—")      # #86 em-dash

    def test_glyph_bounds_isolation_and_noise_floor(self) -> None:
        metrics = load_ep1_font_metrics()
        scale = 4
        for spec in EP1_FONT_SPECS:
            im = generate_proportional_sheet(spec, scale=scale, supersample=2, metrics=metrics)
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.size, (640 * scale, 768 * scale))

            alpha = im.getchannel("A")
            # Cells 0..703 (Kanji) must stay 100% transparent in clean-room mode
            kanji_area = alpha.crop((0, 0, 640 * scale, 22 * CELL_H * scale))
            self.assertIsNone(kanji_area.getbbox(), f"Unexpected ink in Kanji area of {spec.game_path}")

            # Every rendered proportional glyph must stay inside its cell and respect ALPHA_NOISE_FLOOR
            width_table = metrics["fonts"][spec.metrics_key]["raw_width_table"]
            for slot, ch in EP1_PROPORTIONAL_SLOTS.items():
                cell_idx = PROPORTIONAL_FIRST_CELL + slot
                cx = (cell_idx % GRID_COLS) * CELL_W * scale
                cy = (cell_idx // GRID_COLS) * CELL_H * scale
                cell_a = alpha.crop((cx, cy, cx + CELL_W * scale, cy + CELL_H * scale))
                bb = cell_a.getbbox()
                self.assertIsNotNone(bb, f"Glyph {ch!r} (slot {slot}) produced empty cell in {spec.game_path}")

                # Check no faint ringing pixels in (0, ALPHA_NOISE_FLOOR)
                hist = cell_a.histogram()
                self.assertEqual(
                    sum(hist[1:ALPHA_NOISE_FLOOR]),
                    0,
                    f"Noise floor violated on {ch!r} in {spec.game_path}",
                )

                # For normal alnum glyphs, verify ink stays inside [left_col .. right_col + 1]
                if ch.isalnum():
                    prop = prop_for_slot(slot)
                    left_col, right_col = decode_width_entry(width_table[prop])
                    self.assertGreaterEqual(
                        bb[0],
                        left_col * scale,
                        f"Glyph {ch!r} overflowed left bound in {spec.game_path}",
                    )
                    self.assertLessEqual(
                        bb[2],
                        (right_col + 1) * scale,
                        f"Glyph {ch!r} overflowed right bound in {spec.game_path}",
                    )

    def test_xbox_button_strip_cells_and_determinism(self) -> None:
        strip1 = generate_xbox_button_strip(scale=4, supersample=2)
        strip2 = generate_xbox_button_strip(scale=4, supersample=2)
        self.assertEqual(strip1.mode, "RGBA")
        self.assertEqual(strip1.size, (320, 96))
        self.assertEqual(
            hashlib.sha256(strip1.tobytes()).hexdigest(),
            hashlib.sha256(strip2.tobytes()).hexdigest(),
        )
        # All 4 cells (A, B, X, Y) must have ink
        alpha = strip1.getchannel("A")
        for i in range(4):
            cell_a = alpha.crop((i * 80, 0, (i + 1) * 80, 96))
            self.assertIsNotNone(cell_a.getbbox(), f"Xbox button cell {i} is empty")

    def test_e2e_build_fonts_zmod_check_and_pack(self) -> None:
        zmod_bin = find_zmod()
        data_dir = find_data_dir()
        if zmod_bin is None or data_dir is None or not (data_dir / "data" / "x1" / "main.zpk").exists():
            self.skipTest("Local zmod binary or converted x1 data-dir not available")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_dir = tmp_path / "mod_fonts"
            out_zpk = tmp_path / "xenosaga-modern-ui-fonts.zpk"
            opts = BuildOptions(
                out_dir=out_dir,
                mode="procedural",
                scale=4,
                supersample=2,
                stages=("fonts",),
                run_check=True,
                pack_out=out_zpk,
                zmod_path=zmod_bin,
                data_dir=data_dir,
            )
            report = build_mod(opts)
            self.assertEqual(len(report.written_textures), 4)
            self.assertTrue(report.check_result is not None and report.check_result.ok)
            self.assertTrue(out_zpk.exists())

            zpk_res = zmod_check(out_zpk, game="x1", zmod_path=zmod_bin, data_dir=data_dir)
            self.assertTrue(zpk_res.ok, msg=f"zmod check on font .zpk failed:\n{zpk_res.stdout}\n{zpk_res.stderr}")


if __name__ == "__main__":
    unittest.main()
