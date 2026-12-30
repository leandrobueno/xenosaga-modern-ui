# Xenosaga Modern UI

A standalone, modular **4× HD Modern UI mod** and asset pipeline for the *Xenosaga* trilogy on **[Project Zohar](https://github.com/OpokXeno/project-zohar)** (starting with Episode I).

## Legal Boundaries (Strict)

- **Zero copyrighted game assets are committed or distributed in this repository.** No PS2 disc files, extracted textures, upscaled sprites, AI-edited character portraits, audio, or in-game captures belong in git or public issues.
- **Two strict build tiers:**
  1. **Clean-Room Procedural (`--mode procedural`):** Synthesizes 100% original procedural and vector UI artwork (fonts, window frames, borders, cursors, battle HUD bars/digits/gauges, radar, and all 4 controller button sets) from blank RGBA canvases. Requires **zero** extracted PS2 files and produces a legally distributable `.zpk`.
  2. **Local Full-Hybrid (`--mode hybrid --extracted <dir>`):** User-run local pipeline that operates strictly on textures the user extracts from their own legally owned disc via `zmod extract`, compositing clean-room procedural layers with locally upscaled small UI icons and restored character portraits. Local outputs live in gitignored directories (`extracted/`, `cache/`, `dist/`).

## Requirements

- **Python 3.11+** with **Pillow >= 10.0**
- **[Project Zohar](https://github.com/OpokXeno/project-zohar) `v0.5.0+`** (`zmod` CLI + converted `data/x1/main.zpk` & `render.zpk` for `zmod check` / `zmod pack` / `extract-ui`)
  - Full `zmod check` validation of `#xbox`, `#swap`, and `#xbox-swap` button-prompt twins and HD 2D UI linear filtering leverage upstream PRs [#163](https://github.com/OpokXeno/project-zohar/pull/163) and [#164](https://github.com/OpokXeno/project-zohar/pull/164).
- *(Optional, for GPU block-compressed DDS export)* DirectXTex `texconv`, AMD `compressonatorcli`, `cuttlefish`, or `nvcompress` on `PATH` (or passed via `--dds-encoder`).

## Setup

```bash
pip install -e .
```

Or run directly from the checkout without installing:

```bash
PYTHONPATH=src python -m xenosaga_modern_ui info
```

## CLI Usage

### Inspect manifest & detected toolchain
```bash
xenosaga-modern-ui info
```

### Build clean-room procedural mod (PNG or DDS)
```bash
# Default 4x 8-bit RGBA PNG + automated zmod check & pack
xenosaga-modern-ui build --mode procedural --out dist/xenosaga-modern-ui --check --pack dist/xenosaga-modern-ui.zpk

# Optional GPU-compressed BC7 DDS (requires texconv / compressonatorcli / cuttlefish)
xenosaga-modern-ui build --mode procedural --format dds --dds-codec bc7 --out dist/xenosaga-modern-ui-bc7 --check --pack dist/xenosaga-modern-ui-bc7.zpk

# Built-in pure-Python DX10 RGBA8 DDS (no external encoder required)
xenosaga-modern-ui build --mode procedural --format dds --dds-codec rgba8 --out dist/xenosaga-modern-ui-dds --check
```

### Extract Episode I UI textures locally (for hybrid builds)
Extracts **only** the Episode I UI texture sets declared in [`docs/ep1-atlas-manifest.json`](docs/ep1-atlas-manifest.json) into gitignored `extracted/x1/`:

```bash
xenosaga-modern-ui extract-ui --out extracted/x1
```

### Build local full-hybrid mod
```bash
xenosaga-modern-ui build --mode hybrid --extracted extracted/x1 --upscaled cache/upscaled --portraits cache/portraits --out dist/xenosaga-modern-ui-full --check --pack dist/xenosaga-modern-ui-full.zpk
```

### Validate or pack an existing mod folder
```bash
xenosaga-modern-ui check dist/xenosaga-modern-ui
xenosaga-modern-ui pack dist/xenosaga-modern-ui --out dist/xenosaga-modern-ui.zpk
```

## Output Formats (`PNG` vs `DDS`)

- **8-bit RGBA PNG** (default): Lossless, fast iteration, zero external tools.
- **DX10 DDS (`BC7` / `BC3` / `RGBA8`)**: Natively supported by Project Zohar (`zr_dds.cpp`). `BC7_UNORM` cuts VRAM and `.zpk` footprint by ~4× on 4× `4096×1024` UI atlases (`16 MiB` → `4 MiB`) while preserving crisp alpha edges.
- `BC1` is automatically refused on `console_alpha` (`128 opaque`) textures (e.g. `umn00.xtx/01`) per Project Zohar's transparency rules.

## Repository Structure

```text
mod.toml                               Base Project Zohar v0.5.0+ mod manifest
pyproject.toml                         Python package metadata & CLI entry point
docs/
  ep1-ui-atlas-audit.md                Authoritative Episode I UI atlas audit & asset plan
  ep1-atlas-manifest.json              Machine-readable manifest (13 twins, 58 pics, 162 regions)
src/xenosaga_modern_ui/
  manifest.py                          Manifest loader, cell expander & bounds validator
  config.py                            mod.toml parser, validator & renderer
  canvas.py                            Clean-room supersampled drawing primitives & 4 button variants
  dds.py                               DX10 RGBA8 DDS writer, BC7/BC3 encoder bridge & validator
  zmod.py                              zmod CLI auto-discovery & check/pack/extract wrappers
  pipeline.py                          Dual-mode build orchestrator & manifest validator
  cli.py                               CLI entry point (info, build, check, pack, extract-ui)
  stages/                              Pluggable generator stages (#12-#18)
tests/                                 Unit & end-to-end zmod verification tests
```

## Running Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Roadmap

Tracked publicly on the **[Xenosaga Modern UI Project Board](https://github.com/users/leandrobueno/projects/4)**:
- **#10** — Episode I UI atlas audit & machine-readable manifest *(Done)*
- **#11** — Build harness, `mod.toml`, PNG/DDS export, and `zmod check`/`pack` integration *(Done)*
- **#12** — 4× HD Inter typography (`Inter Regular` dialogue / `Inter Medium` menus / `#xbox` glyph strips + `mod.toml` tuning) *(In review)*
- **#13** — 4× window frames, borders, menus, cursors, radar, and labels
- **#14** — 4× battle HUD, bars, gauges, target cursor (`cur.xtx`), and 4-mode button prompts
- **#15–#16** — Offline AI upscaling benchmark & per-cell reassembly pipeline for small UI icons
- **#17–#18** — Style-consistent cropped portrait restoration & alpha-mask reassembly (`64×93`, `63×48`, `40×80`)

## Third-Party Fonts & Licenses

- **Inter** (`assets/fonts/inter/Inter-{Regular,Medium,SemiBold}.ttf`): Copyright © 2016 The Inter Project Authors, licensed under the [SIL Open Font License 1.1](assets/fonts/inter/OFL.txt).

## License

[MIT](LICENSE)
