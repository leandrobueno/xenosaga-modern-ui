"""Unit tests for Project Zohar mod.toml parsing, validation, and rendering."""

from __future__ import annotations

import tempfile
import tomllib
import unittest
from pathlib import Path

from xenosaga_modern_ui.config import ModManifestConfig


class ModConfigTests(unittest.TestCase):
    def test_loads_repo_base_mod_toml(self) -> None:
        cfg = ModManifestConfig.load()
        self.assertEqual(cfg.id, "xenosaga-modern-ui")
        self.assertEqual(cfg.game, "x1")
        self.assertIs(cfg.font_shadow, True)
        self.assertEqual(cfg.font_margin, 0)

    def test_roundtrip_with_v050_options(self) -> None:
        base = ModManifestConfig.load()
        cfg = base.with_overrides(
            version="0.2.0",
            font_shadow=False,
            font_margin=2,
            caption_background=85,
        )
        rendered = cfg.to_toml()
        parsed = tomllib.loads(rendered)
        self.assertEqual(parsed["version"], "0.2.0")
        self.assertIs(parsed["font_shadow"], False)
        self.assertEqual(parsed["font_margin"], 2)
        self.assertEqual(parsed["caption_background"], 85)

        with tempfile.TemporaryDirectory() as tmp:
            p = cfg.write(Path(tmp) / "mod.toml")
            reloaded = ModManifestConfig.load(p)
            self.assertEqual(reloaded, cfg)

    def test_rejects_invalid_fields(self) -> None:
        with self.assertRaises(ValueError):
            ModManifestConfig(id="Invalid Space", name="X", version="1", game="x1").validate()
        with self.assertRaises(ValueError):
            ModManifestConfig(id="ok", name="X", version="1", game="x9").validate()
        with self.assertRaises(ValueError):
            ModManifestConfig(id="ok", name="X", version="1", game="x1", font_margin=5).validate()
        with self.assertRaises(ValueError):
            ModManifestConfig(id="ok", name="X", version="1", game="x1", caption_background=101).validate()


if __name__ == "__main__":
    unittest.main()
