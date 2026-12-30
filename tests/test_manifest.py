"""Unit tests for the Episode I UI atlas manifest loader and invariants."""

from __future__ import annotations

import unittest

from xenosaga_modern_ui.manifest import AtlasManifest


class ManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.manifest = AtlasManifest.load()

    def test_counts_match_audit(self) -> None:
        self.assertEqual(self.manifest.game, "x1")
        self.assertEqual(len(self.manifest.twins), 13)
        self.assertEqual(len(self.manifest.all_pictures()), 58)
        self.assertEqual(sum(len(p.regions) for p in self.manifest.all_pictures()), 162)

    def test_do_not_replace_slots_present(self) -> None:
        expected = {
            ("data/endou/cfwin.xtx", 5),
            ("data/endou/menu01.xtx", 10),
            ("data/endou/menu01.xtx", 11),
            ("data/endou/menu02.xtx", 4),
            ("data/endou/umn/umn00.xtx", 11),
        }
        self.assertEqual(self.manifest.do_not_replace_keys(), expected)

    def test_menu01_02_requires_xbox_swap(self) -> None:
        pic = self.manifest.get_picture("data/endou/menu01.xtx", 2)
        self.assertEqual(pic.button_twins, ("#xbox", "#xbox-swap"))
        self.assertEqual(
            pic.texture_relpath("#xbox-swap", "png").as_posix(),
            "data/endou/menu01.xtx#xbox-swap/02.png",
        )

    def test_stat05_has_17_battle_portraits_and_glow(self) -> None:
        pic = self.manifest.get_picture("data/yamamoto/stat/stat.xtx", 5)
        portraits = pic.cells(pipeline="portrait")
        procedural = pic.cells(pipeline="procedural")
        self.assertEqual(len(portraits), 17)
        self.assertTrue(all((c.w, c.h) == (40, 80) for c in portraits))
        self.assertEqual(len(procedural), 1)
        self.assertEqual((procedural[0].x, procedural[0].y, procedural[0].w, procedural[0].h), (200, 160, 55, 80))

    def test_validate_scaled_size(self) -> None:
        pic = self.manifest.get_picture("data/yamamoto/stat/cur.xtx", 0)
        self.assertEqual(pic.validate_scaled_size(512, 512), 4)
        with self.assertRaises(ValueError):
            pic.validate_scaled_size(256, 512)
        with self.assertRaises(ValueError):
            pic.validate_scaled_size(200, 200)
        with self.assertRaises(ValueError):
            pic.validate_scaled_size(16384, 16384)


if __name__ == "__main__":
    unittest.main()
