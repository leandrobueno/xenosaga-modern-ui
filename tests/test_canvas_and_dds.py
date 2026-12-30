"""Unit tests for clean-room Canvas isolation, ButtonVariant mapping, and DDS export/validation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from xenosaga_modern_ui.canvas import ButtonVariant, Canvas, ROUND
from xenosaga_modern_ui.dds import export_dds, inspect_dds, write_rgba8_dds


class CanvasAndDdsTests(unittest.TestCase):
    def test_aspect_ratio_constant(self) -> None:
        self.assertAlmostEqual(ROUND, 6.0 / 7.0, places=9)

    def test_button_variants(self) -> None:
        self.assertEqual(ButtonVariant.PS.face_order(), ("circle", "square", "triangle", "cross"))
        self.assertEqual(ButtonVariant.PS_SWAP.face_order(), ("cross", "square", "triangle", "circle"))
        self.assertEqual(ButtonVariant.XBOX.face_order(), ("B", "X", "Y", "A"))
        self.assertEqual(ButtonVariant.XBOX_SWAP.face_order(), ("A", "X", "Y", "B"))
        self.assertEqual(ButtonVariant.XBOX_SWAP.shoulder_names(), ("RB", "RT", "LB", "LT"))
        self.assertEqual(ButtonVariant.PS_SWAP.select_name(), "SELECT")
        self.assertEqual(ButtonVariant.XBOX.select_name(), "BACK")

    def test_clean_room_canvas_blocks_extracted_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_src = Path(tmp) / "00.png"
            Image.new("RGBA", (128, 128), (10, 20, 30, 255)).save(fake_src)
            with self.assertRaises(PermissionError):
                Canvas.from_extracted(fake_src, (128, 128), scale=4, allow_hybrid=False)

            hybrid = Canvas.from_extracted(fake_src, (128, 128), scale=4, allow_hybrid=True)
            self.assertFalse(hybrid.clean_room)
            self.assertEqual(hybrid.to_rgba8().size, (512, 512))

    def test_blank_canvas_paint_and_paste_cell(self) -> None:
        canvas = Canvas.blank(128, 128, scale=4, supersample=2)
        self.assertTrue(canvas.clean_room)
        canvas.paint_cell(0, 0, 36, 50, lambda b: b.rect(4, 4, 32, 46, fill=(96, 208, 240, 255)))
        rgba = canvas.to_rgba8()
        self.assertEqual(rgba.getpixel((40, 40)), (96, 208, 240, 255))

        cell = Image.new("RGBA", (29 * 4, 29 * 4), (255, 184, 84, 255))
        canvas.paste_cell(cell, 99, 99, 29, 29)
        self.assertEqual(rgba.getpixel((100 * 4, 100 * 4)), (255, 184, 84, 255))

        with self.assertRaises(ValueError):
            canvas.paste_cell(Image.new("RGBA", (10, 10)), 0, 0, 29, 29)

    def test_rgba8_dds_write_and_inspect(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "00.dds"
            im = Image.new("RGBA", (512, 512), (96, 208, 240, 200))
            write_rgba8_dds(im, out)
            info = inspect_dds(out)
            self.assertEqual((info.width, info.height), (512, 512))
            self.assertEqual(info.codec, "RGBA8")
            self.assertFalse(info.srgb)
            self.assertTrue(info.dx10)
            self.assertEqual(info.mip_count, 1)
            self.assertEqual(info.data_bytes, 512 * 512 * 4)

    def test_dds_refuses_bc1_on_console_alpha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "01.dds"
            im = Image.new("RGBA", (128, 128), (255, 255, 255, 128))
            with self.assertRaises(ValueError):
                export_dds(im, out, codec="bc1", console_alpha=True)


if __name__ == "__main__":
    unittest.main()
