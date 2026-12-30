"""Tests for Stage #13: 4x window frames, borders, menus, cursors, lettering, help bar, and radar."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from xenosaga_modern_ui.pipeline import BuildOptions, build_mod, validate_mod_dir
from xenosaga_modern_ui.stages.menus import TAG_LOWER_WIDTHS, TAG_UPPER_WIDTHS
from xenosaga_modern_ui.zmod import find_data_dir, find_zmod, zmod_check

EXPECTED_PROCEDURAL_MENU_RELPATHS: tuple[str, ...] = (
    "textures/data/endou/cfwin.xtx/00.png",
    "textures/data/endou/cfwin.xtx#xbox/00.png",
    "textures/data/endou/cfwin.xtx#swap/00.png",
    "textures/data/endou/cfwin.xtx#xbox-swap/00.png",
    "textures/data/endou/cfwin.xtx/01.png",
    "textures/data/endou/cfwin.xtx/03.png",
    "textures/data/endou/cfwin.xtx#xbox/03.png",
    "textures/data/endou/cfwin.xtx#swap/03.png",
    "textures/data/endou/cfwin.xtx#xbox-swap/03.png",
    "textures/data/endou/menu01.xtx/00.png",
    "textures/data/endou/menu01.xtx#xbox/00.png",
    "textures/data/endou/menu01.xtx#swap/00.png",
    "textures/data/endou/menu01.xtx#xbox-swap/00.png",
    "textures/data/endou/menu01.xtx/01.png",
    "textures/data/endou/menu02.xtx/02.png",
    "textures/data/yajima/cf_rader00.xtx/00.png",
    "textures/data/yajima/cf_rader00.xtx/01.png",
)


class MenusStageTests(unittest.TestCase):
    def test_procedural_menus_outputs_invariants_and_button_swaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "mod"
            report = build_mod(
                BuildOptions(out_dir=out_dir, mode="procedural", scale=4, supersample=2, stages=("menus",))
            )
            self.assertEqual(validate_mod_dir(out_dir), [])
            rel_written = sorted(p.relative_to(out_dir).as_posix() for p in report.written_textures)
            self.assertEqual(rel_written, sorted(EXPECTED_PROCEDURAL_MENU_RELPATHS))

            s = 4
            # 1. Verify window interior (0..128) & border gutter invariant (128..142 & 146..160 transparent!)
            for rel in ("textures/data/endou/cfwin.xtx/00.png", "textures/data/endou/menu01.xtx/00.png"):
                im = Image.open(out_dir / rel).convert("RGBA")
                self.assertEqual(im.size, (1024 * s, 256 * s))
                # Interior pixel fully opaque
                self.assertEqual(im.getpixel((64 * s, 64 * s))[3], 255)
                # Dialogue border outer gutter [128..142) and [146..160) must be fully transparent!
                self.assertIsNone(im.crop((128 * s, 0, 142 * s, 128 * s)).getchannel("A").getbbox())
                self.assertIsNone(im.crop((146 * s, 0, 160 * s, 128 * s)).getchannel("A").getbbox())
                self.assertIsNone(im.crop((0, 128 * s, 128 * s, 142 * s)).getchannel("A").getbbox())
                self.assertIsNone(im.crop((0, 146 * s, 128 * s, 160 * s)).getchannel("A").getbbox())
                # Border core at 142..146 must be opaque
                self.assertEqual(im.getpixel((142 * s, 64 * s))[3], 255)
                self.assertEqual(im.getpixel((145 * s, 64 * s))[3], 255)

            # 2. Verify all 4 button-prompt twins swap Confirm/Cancel accurately (col 0 <-> col 3)
            for base_rel, row_x, row_y in (
                ("textures/data/endou/cfwin.xtx", 0, 208),
                ("textures/data/endou/menu01.xtx", 0, 208),
                ("textures/data/endou/cfwin.xtx", 353, 143),
            ):
                pic_idx = "03.png" if row_x == 353 else "00.png"
                im_ps = Image.open(out_dir / f"{base_rel}/{pic_idx}").convert("RGBA")
                im_sw = Image.open(out_dir / f"{base_rel}#swap/{pic_idx}").convert("RGBA")
                im_xb = Image.open(out_dir / f"{base_rel}#xbox/{pic_idx}").convert("RGBA")
                im_xs = Image.open(out_dir / f"{base_rel}#xbox-swap/{pic_idx}").convert("RGBA")

                def cell_bytes(im: Image.Image, col: int) -> bytes:
                    x0 = (row_x + col * 22) * s
                    return im.crop((x0, row_y * s, x0 + 22 * s, (row_y + 24) * s)).tobytes()

                # PS <-> PS_SWAP swaps col 0 and col 3, keeps col 1 and col 2 identical
                self.assertEqual(cell_bytes(im_ps, 0), cell_bytes(im_sw, 3))
                self.assertEqual(cell_bytes(im_ps, 3), cell_bytes(im_sw, 0))
                self.assertEqual(cell_bytes(im_ps, 1), cell_bytes(im_sw, 1))
                self.assertEqual(cell_bytes(im_ps, 2), cell_bytes(im_sw, 2))
                # XBOX <-> XBOX_SWAP swaps col 0 and col 3, keeps col 1 and col 2 identical
                self.assertEqual(cell_bytes(im_xb, 0), cell_bytes(im_xs, 3))
                self.assertEqual(cell_bytes(im_xb, 3), cell_bytes(im_xs, 0))
                self.assertNotEqual(cell_bytes(im_ps, 0), cell_bytes(im_xb, 0))

            # 3. Verify ZERO edge clipping on EVERY tag_uv uppercase/lowercase glyph (incl. C, Q, O, G)
            c01 = Image.open(out_dir / "textures/data/endou/cfwin.xtx/01.png").convert("RGBA")
            x = 253
            for i, w in enumerate(TAG_UPPER_WIDTHS):
                ch = chr(65 + i)
                bb = c01.crop((x * s, 0, (x + w) * s, 16 * s)).getchannel("A").getbbox()
                self.assertIsNotNone(bb, f"Missing uppercase tag glyph {ch}")
                self.assertGreater(bb[0], 0, f"Left edge clipped on uppercase tag glyph {ch}")
                self.assertLess(bb[2], w * s, f"Right edge clipped on uppercase tag glyph {ch}")
                x += w

            x = 253
            for i, w in enumerate(TAG_LOWER_WIDTHS):
                ch = chr(97 + i)
                bb = c01.crop((x * s, 16 * s, (x + w) * s, 27 * s)).getchannel("A").getbbox()
                self.assertIsNotNone(bb, f"Missing lowercase tag glyph {ch}")
                self.assertGreater(bb[0], 0, f"Left edge clipped on lowercase tag glyph {ch}")
                self.assertLess(bb[2], w * s, f"Right edge clipped on lowercase tag glyph {ch}")
                x += w

            # Period `.` at (143, 211, 4x4) and KOS-MOS name on menu01/01
            self.assertIsNotNone(c01.crop((143 * s, 211 * s, 147 * s, 215 * s)).getchannel("A").getbbox())
            self.assertIsNone(c01.crop((256 * s, 210 * s, 361 * s, 234 * s)).getchannel("A").getbbox())
            m01 = Image.open(out_dir / "textures/data/endou/menu01.xtx/01.png").convert("RGBA")
            self.assertIsNotNone(m01.crop((256 * s, 210 * s, 361 * s, 234 * s)).getchannel("A").getbbox())

            # 4. Verify menu02/02 help bar + U.M.N. vector icons, and cf_rader00/00..01
            m22 = Image.open(out_dir / "textures/data/endou/menu02.xtx/02.png").convert("RGBA")
            self.assertIsNotNone(m22.crop((0, 201 * s, 500 * s, 208 * s)).getchannel("A").getbbox())
            self.assertIsNone(m22.crop((0, 208 * s, 384 * s, 256 * s)).getchannel("A").getbbox())
            self.assertIsNotNone(m22.crop((370 * s, 0, 448 * s, 80 * s)).getchannel("A").getbbox())

            r00 = Image.open(out_dir / "textures/data/yajima/cf_rader00.xtx/00.png").convert("RGBA")
            r01 = Image.open(out_dir / "textures/data/yajima/cf_rader00.xtx/01.png").convert("RGBA")
            self.assertEqual(r00.size, (256 * s, 256 * s))
            self.assertEqual(r00.getpixel((64 * s, 64 * s))[3], 255)
            self.assertIsNotNone(r01.crop((128 * s, 0, 144 * s, 144 * s)).getchannel("A").getbbox())

    def test_hybrid_mode_menu01_02_button_twins_and_icon_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ext_dir = tmp_path / "extracted"
            m02_path = ext_dir / "textures" / "data" / "endou" / "menu01.xtx" / "02.png"
            m02_path.parent.mkdir(parents=True, exist_ok=True)
            # Create synthetic 1x menu01/02 with a distinctive sentinel color inside an icom_uv icon cell
            sentinel = (12, 234, 56, 255)
            base = Image.new("RGBA", (1024, 256), (0, 0, 0, 0))
            base.paste(sentinel, (388, 67, 408, 91))
            base.save(m02_path)

            out_dir = tmp_path / "mod_hybrid"
            build_mod(
                BuildOptions(
                    out_dir=out_dir,
                    mode="hybrid",
                    scale=2,
                    supersample=1,
                    stages=("menus",),
                    extracted_dir=ext_dir,
                )
            )
            self.assertEqual(validate_mod_dir(out_dir), [])
            p_ps = out_dir / "textures/data/endou/menu01.xtx/02.png"
            p_xb = out_dir / "textures/data/endou/menu01.xtx#xbox/02.png"
            p_xs = out_dir / "textures/data/endou/menu01.xtx#xbox-swap/02.png"
            self.assertTrue(p_ps.exists() and p_xb.exists() and p_xs.exists())
            # #xbox-swap must be byte-identical to #xbox
            self.assertEqual(p_xb.read_bytes(), p_xs.read_bytes())
            self.assertNotEqual(p_ps.read_bytes(), p_xb.read_bytes())
            # Extracted icom_uv icon cell (388, 67) must remain preserved!
            im_ps = Image.open(p_ps).convert("RGBA")
            self.assertEqual(im_ps.getpixel((388 * 2 + 4, 67 * 2 + 4)), sentinel)

    def test_procedural_menus_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a"
            b = Path(tmp) / "b"
            build_mod(BuildOptions(out_dir=a, mode="procedural", scale=2, supersample=1, stages=("menus",)))
            build_mod(BuildOptions(out_dir=b, mode="procedural", scale=2, supersample=1, stages=("menus",)))
            for rel in EXPECTED_PROCEDURAL_MENU_RELPATHS:
                ha = hashlib.sha256((a / rel).read_bytes()).hexdigest()
                hb = hashlib.sha256((b / rel).read_bytes()).hexdigest()
                self.assertEqual(ha, hb, f"Non-deterministic output for {rel}")

    def test_e2e_zmod_check_and_pack_menus_with_fonts(self) -> None:
        zmod_bin = find_zmod()
        data_dir = find_data_dir()
        if zmod_bin is None or data_dir is None or not (data_dir / "data" / "x1" / "main.zpk").exists():
            self.skipTest("Local zmod binary or converted x1 data-dir not available")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mod_dir = tmp_path / "mod"
            out_zpk = tmp_path / "menus-test.zpk"
            report = build_mod(
                BuildOptions(
                    out_dir=mod_dir,
                    mode="procedural",
                    scale=4,
                    supersample=2,
                    stages=("fonts", "menus"),
                    run_check=True,
                    pack_out=out_zpk,
                    zmod_path=zmod_bin,
                    data_dir=data_dir,
                )
            )
            self.assertEqual(len(report.written_textures), 4 + len(EXPECTED_PROCEDURAL_MENU_RELPATHS))
            self.assertIsNotNone(report.check_result)
            self.assertTrue(report.check_result.ok)
            self.assertTrue(out_zpk.exists())

            zpk_res = zmod_check(out_zpk, game="x1", zmod_path=zmod_bin, data_dir=data_dir)
            self.assertTrue(zpk_res.ok, msg=f"zmod check on packed .zpk failed:\n{zpk_res.stdout}\n{zpk_res.stderr}")


if __name__ == "__main__":
    unittest.main()
