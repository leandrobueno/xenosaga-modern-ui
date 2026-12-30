# Episode I UI Atlas Audit & Asset Pipeline Plan

> **Tracking Issue:** [#10](https://github.com/leandrobueno/xenosaga-modern-ui/issues/10)  
> **Baseline Engine:** `OpokXeno/project-zohar` `v0.5.0+` (`36d4621e`) + Upstream PRs [#163](https://github.com/OpokXeno/project-zohar/pull/163) (`zmod` button-prompt twins) and [#164](https://github.com/OpokXeno/project-zohar/pull/164) (Ep I HD 2D UI linear filtering & edge clamping)  
> **Reference POC Audited:** `modern-ui` v0.7 (`generate.py`, `draw.py`, `menus.py`, `battle.py` built against `v0.4.2`)

---

## 1. Executive Summary

This audit maps **100% of Episode I's core UI texture twins** against `project-zohar v0.5.0+`, evaluates the earlier v0.7 proof-of-concept, and defines the clean-room vs. local-hybrid architecture for `xenosaga-modern-ui`.

### Key Findings
1. **Legal & Architecture Split Required:** The v0.7 POC loaded extracted PS2 PNGs as the base canvas inside `Sheet()` for *every* texture, making even 100% procedural sheets (window frames, battle bars, digits, button prompts) derivative works of copyrighted game textures. `xenosaga-modern-ui` MUST separate:
   - **Clean-Room Distributable Build (`--mode procedural`):** Synthesizes 100% original procedural/vector textures from blank RGBA canvases (safe to commit source code and distribute `.zpk` packs directly).
   - **Local Full-Hybrid Build (`--mode hybrid --extracted <dir>`):** User-run local pipeline that composites procedural layers + offline AI-upscaled icons (`#15`/`#16`) + Nano Banana restored portraits (`#17`/`#18`) on top of the user's own extracted game textures (never committed or distributed).
2. **Major Coverage Gaps Found in v0.7 POC:**
   - **`stat.xtx/05` (`base 0x40`, palette `0x2F0`):** POC ran a blunt Lanczos upscale over the entire sheet. Source inspection (`games/x1/src/ov01/menu.c:2876-2891`) reveals **17 battle HUD character/A.G.W.S. portraits (`40×80`)** in a 6×3 grid (`chrId 0..16`) plus the **pulsing active-unit glow box (`55×80` at `(200,160)`)**. Portraits belong to the Nano Banana track (`#17`/`#18`); the glow box is Procedural (`#14`).
   - **`stat.xtx/06` (Battle name font):** POC only redrew indices `1..62` (`0-9 A-Z a-z`), missing punctuation `.` (idx `147`), `'` (idx `152–154`), `/` (idx `177`), and `-` (idx `197`).
   - **Button-prompt twin `#xbox-swap` & `#swap`:** POC only emitted `""` and `#xbox`. At runtime (`x1_battle_ui.c:340`), `project-zohar` resolves 4 suffixes: `""`, `#xbox`, `#swap`, `#xbox-swap`. Crucially, when **both** Xbox symbols and Swap Confirm are enabled (`mode == 3`), the engine looks up `#xbox-swap` for *every* sheet touched by `x1_buttons_paint` — including **`menu01.xtx#xbox-swap/02.png`** (even though `02.png` has no face buttons, omitting `#xbox-swap/02.png` causes shoulder/BACK icons to fall back to 1× vanilla art!).
   - **`cfwin.xtx/03` (palette `0x35C`):** Contains battle-message inline face buttons (`btl_msg_uv2[0..3]` at `(353, 143, 22×24 × 4)`) with an active `#xbox`/`#swap`/`#xbox-swap` rule in `x1_buttons.c:811` — completely missed by POC v0.7.
   - **Completely unreplaced core UI twins in v0.7:** `cur.xtx` (`00..01`, battle target cursor arrow & ground ring — 100% procedural!), `cf_rader00.xtx` (`00..01`, field radar grid & bars), `cfwin.xtx/02..04`, `menu02.xtx/00,01,03`, `umn00.xtx/00..10` (U.M.N. terminal UI), `font0.tex`/`font1.tex` sheet `00.png` (inline PS2 button shapes `○×□△` & full-width symbols) + `#xbox/00.png` (`80×24` inline Xbox `A B X Y` glyph strip).
   - **Do-Not-Replace Picture Slots Identified:** `cfwin.xtx/05` (`128×112`), `menu01.xtx/10` (`128×112`), `menu01.xtx/11` (`512×128`), `menu02.xtx/04` (`512×128`), and `umn00.xtx/11` (`512×128`) are either runtime-overwritten save thumbnail VRAM buffers or legacy 32-bit upload fallbacks. Mods must **never** replace these indices.

---

## 2. Project Zohar Capabilities Delta (`v0.4.2` → `v0.5.0+` & PRs `#163`/`#164`)

Several key modding features landed shortly before `0.4.2` (unused by v0.7 POC) or in `0.4.2 → 0.5.0+` + our upstream PRs:

| Feature | Introduced | Status in v0.7 POC | How `xenosaga-modern-ui` Should Use It |
| --- | --- | --- | --- |
| `mod.toml` `font_shadow = false` | Pre-`0.4.2` (`8a411dca`) | Unused | Optional in `#12`: either keep `true` to use the engine's smooth 12-direction circular HD outline (`#120`/`#132`), or set `false` and bake custom outlines/drop-shadows cleanly into 4× font atlases. |
| `mod.toml` `font_margin = 0..4` | Pre-`0.4.2` (`a86e546c`, `#120`) | Unused | Expands proportional glyph quads horizontally by up to `N` console px (clamped inside each 20 px cell) without altering advance — prevents baked outlines or wider serif/sans glyphs from clipping. |
| Smooth 12-dir HD font outlines & `ZR_BLEND_DEST_ALPHA` fix | `0.4.2` (`a86e546c`, `b8a2e73f`, `#132`) | Unused | Automatically draws smooth sub-pixel circular outlines beneath scale > 1× font glyphs, including field dialogue windows blended via `ZR_BLEND_DEST_ALPHA`. |
| `mod.toml` `caption_background` | Pre-`0.4.2` (`ee8cffa8`, `#118`) | Unused | Optional boolean or `0..100` opacity for soft-edged dark band behind Ep I cutscene `.cap` captions (leave unset/default unless shipping `.cap` captions). |
| GPU-compressed DDS (`BC1`/`BC2`/`BC3`/`BC7`) | Pre-`0.4.2` (`95c56583`, `dc02e9b0`) | PNG only | Native GPU upload without CPU decompression (dimensions multiple of 4). `.dds` takes precedence over `.png` in the same mod. Massive VRAM & load-time win for 4× `4096×1024` UI sheets (`16 MiB` RGBA8 → `4 MiB` BC7!). Use **BC7** (or **BC3** / **RGBA8**) for UI and console-alpha sheets; never `BC1` on alpha/glow textures. |
| `zmod check`/`diff` button-prompt twins (`#xbox`, `#swap`, `#xbox-swap`) | PR [#163](https://github.com/OpokXeno/project-zohar/pull/163) (In review) | Failed `zmod check` | Enables zero-error CI validation (`zmod check --game x1`) for all 4 button-prompt twin sets and font `#xbox` strips. |
| Ep I HD 2D UI linear filtering, `menuSprite` 1-texel trim & `zr_2d_sprite` edge clamping | PR [#164](https://github.com/OpokXeno/project-zohar/pull/164) (In review) | Local hack in `84195cfe` only | Automatic linear filtering on `zr_image_scale(image) > 1` across `menu.c`, `battle_init.c`, `end_print.c`, `ew_sprt_set_cursor_uv.c`, `game_radar.c`, `game_pause_disp.c`, with half-stored-texel clamping (`hd_linear_held`) to eliminate neighbor bleed across adjacent atlas cells. |
| Performance/caching fixes (`0.4.2 → 0.5.0+`) | `0.5.0` (`fa8b0e80`, `6b1a53ac`, `69a9343f`) | N/A | Eliminated U.M.N. mail stalls, redundant GPU readbacks, and unbatched font draws; menu/autosave no longer drops internal resolution. |

### Exact `mod.toml` Schema (`base/include/zohar/zmod.h`)
- Required strings: `id` (`[a-z0-9._-]`), `name`, `version`, `game` (`"x1"`).
- Optional strings: `author`, `description`.
- Optional UI tuning keys:
  - `font_shadow` (`bool`, default `true`)
  - `font_margin` (`int`, `0..4`, default `0`)
  - `caption_background` (`bool` or `int 0..100`, default `0`)

---

## 3. Complete Episode I UI Texture Twin Inventory

All metadata below was verified directly against `games/x1/convert/x1_texture_twin.cpp`, `games/x1/src/main/end_print.c`, `games/x1/src/ov01/menu.c`, `games/x1/src/ov01/battle_init.c`, `games/x1/src/main/game_radar.c`, `games/x1/src/main/game_pause_disp.c`, `games/x1/src/ov02/title.c`, `games/x1/port/x1_buttons.c`, and `zmod extract` `index.txt` outputs from retail `main.zpk` / `render.zpk`.

### 3.1 Core Episode I UI Twins (11 Game Files + 2 Synthetic `#xbox` Font Strips, 58 Picture Indices)

| Game Path | Pic | Size (1×) | Size (4×) | Base / BufW / Fmt / Palette | Console Alpha (128=opaque) | Button Twins Needed | v0.7 POC | Pipeline Category |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `data/font0.tex` | `00` | `640×768` | `2560×3072` | font sheet 0 (symbols, PS2 `○×□△`, kana, full-width ASCII) | No | — | Missed | **Procedural (`#12`)** (targeted EN/PS2 symbols) |
| `data/font0.tex` | `01` | `640×768` | `2560×3072` | font sheet 1 (JIS Level 1 Kanji) | No | — | Missed | **Skip (EN)** / Optional JP |
| `data/font0.tex` | `02` | `640×768` | `2560×3072` | font sheet 2 (JIS Level 1 Kanji) | No | — | Missed | **Skip (EN)** / Optional JP |
| `data/font0.tex` | `03` | `640×768` | `2560×3072` | font sheet 3 (`0..703` JIS L2; **`704..1017` EN proportional**) | No | — | Partial (163 glyphs) | **Procedural (`#12`)** |
| `data/font0.tex#xbox` | `00` | `80×24` | `320×96` | synthetic 4-cell button strip (`A, B, X, Y`, `20×24` ea) | No | `#xbox` only | Missed | **Procedural (`#12`)** |
| `data/font1.tex` | `00` | `640×768` | `2560×3072` | menu/shop/U.M.N. font sheet 0 (symbols, PS2 `○×□△`) | No | — | Missed | **Procedural (`#12`)** (targeted EN/PS2 symbols) |
| `data/font1.tex` | `01..02` | `640×768` | `2560×3072` | font sheets 1–2 (JIS Level 1 Kanji) | No | — | Missed | **Skip (EN)** / Optional JP |
| `data/font1.tex` | `03` | `640×768` | `2560×3072` | font sheet 3 (**`704..1017` EN proportional**) | No | — | Partial (163 glyphs) | **Procedural (`#12`)** |
| `data/font1.tex#xbox` | `00` | `80×24` | `320×96` | synthetic 4-cell button strip (`A, B, X, Y`, `20×24` ea) | No | `#xbox` only | Missed | **Procedural (`#12`)** |
| `data/endou/cfwin.xtx` | `00` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x378` (field windows, borders, cursors, face buttons) | No | `#xbox`, `#swap`, `#xbox-swap` | Partial (no swap) | **Procedural (`#13`)** |
| `data/endou/cfwin.xtx` | `01` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x36C` (`tag_uv`, `num_uv`, pause snapshot credit) | No | — | Partial (missed credit) | **Procedural (`#13`)** |
| `data/endou/cfwin.xtx` | `02` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x368` (`btl_msg_uv[0..22]`, 23× `22×24` battle msg icons) | No | — | Missed | **AI Upscaling (`#15`/`#16`)** |
| `data/endou/cfwin.xtx` | `03` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x35C` (`btl_msg_uv2`: 4 face buttons `22×24` + 4 event slots `18×46`) | No | `#xbox`, `#swap`, `#xbox-swap` | Missed | **Procedural (`#13`/`#14`)** |
| `data/endou/cfwin.xtx` | `04` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x358` (`btl_msg_uv3`: 3 icons `20×24` + 3 mini icons) | No | — | Missed | **AI Upscaling (`#15`/`#16`)** |
| `data/endou/cfwin.xtx` | `05` | `128×112` | — | `0x0 / 2 / CT32 / none` (runtime save thumbnail buffer) | **Yes** | — | Skipped | **DO NOT REPLACE** |
| `data/endou/menu01.xtx` | `00` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x378` (menu windows, cursors, face buttons, L/R tabs, `others_uv`) | No | `#xbox`, `#swap`, `#xbox-swap` | Partial (no swap, `trace()`) | **Procedural (`#13`)** (+ 3 small icons `#16`) |
| `data/endou/menu01.xtx` | `01` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x36C` (`tag_uv`, `num_uv`, `name_uv` `"KOS-MOS"`) | No | — | Redrawn | **Procedural (`#13`)** |
| `data/endou/menu01.xtx` | `02` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x37C` (`pad2_uv[0..21]` + `icom_uv[0..46]` 47 menu icons) | No | `#xbox`, **`#xbox-swap`** *(identical to `#xbox`!)* | Partial (`icon()` hack, no `#xbox-swap`) | **Mixed:** `pad2_uv` + L/R/check/empty = **Procedural (`#13`)**; 41× `20×24` `icom_uv` = **AI Upscaling (`#15`/`#16`)** |
| `data/endou/menu01.xtx` | `03` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x3BC` (`face_puti_uv[0..9]`: 10× `20×24` mini-faces) | No | — | Lanczos hack | **AI Upscaling / Portraits (`#16`/`#18`)** |
| `data/endou/menu01.xtx` | `04` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x3B8` (`face_agws_uv[0..7]`: 8× `63×48` A.G.W.S. portraits) | No | — | Lanczos hack | **Portraits (`#17`/`#18`)** |
| `data/endou/menu01.xtx` | `05` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x38C` (`face00_uv[0..1]`: 2× `64×93` char portraits) | No | — | Lanczos hack | **Portraits (`#17`/`#18`)** |
| `data/endou/menu01.xtx` | `06` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x398` (`face01_uv[0..1]`: 2× `64×93` char portraits) | No | — | Lanczos hack | **Portraits (`#17`/`#18`)** |
| `data/endou/menu01.xtx` | `07` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x39C` (`face02_uv[0..1]`: 2× `64×93` char portraits) | No | — | Lanczos hack | **Portraits (`#17`/`#18`)** |
| `data/endou/menu01.xtx` | `08` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x3A8` (`face03_uv[0..1]`: 2× `64×93` char portraits) | No | — | Lanczos hack | **Portraits (`#17`/`#18`)** |
| `data/endou/menu01.xtx` | `09` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x3AC` (`face04_uv[0..1]`: 2× `64×93` char portraits) | No | — | Lanczos hack | **Portraits (`#17`/`#18`)** |
| `data/endou/menu01.xtx` | `10` | `128×112` | — | `0x0 / 2 / CT32 / none` (runtime save thumbnail buffer) | **Yes** | — | Skipped | **DO NOT REPLACE** |
| `data/endou/menu01.xtx` | `11` | `512×128` | — | `0x0 / 8 / CT32 / none` (legacy raw 32-bit upload fallback) | **Yes** | — | Skipped | **DO NOT REPLACE** |
| `data/endou/menu02.xtx` | `00` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x378` (`ether_uv[0..4]`, `umn_uv[0..11]`) | No | — | Missed | **AI Upscaling (`#16`)** (+ procedural bars `#13`) |
| `data/endou/menu02.xtx` | `01` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x36C` (`seg_uv[0..23]`, `umn3_uv[0..3]`) | No | — | Missed | **Mixed:** Segment File art/icons **AI Upscaling (`#16`)** + labels/frames **Procedural (`#13`)** |
| `data/endou/menu02.xtx` | `02` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x37C` (`others2_uv[0..2]` help bar + `umn2_uv[0..3]`) | No | — | Partial (help bar only) | **Mixed:** `others2_uv` = **Procedural (`#13`)**; `umn2_uv` = **AI Upscaling (`#16`)** |
| `data/endou/menu02.xtx` | `03` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x368` (secondary menu02 palette) | No | — | Missed | **AI Upscaling (`#16`)** (verify active sprites) |
| `data/endou/menu02.xtx` | `04` | `512×128` | — | `0x0 / 8 / CT32 / none` (legacy raw 32-bit upload fallback) | **Yes** | — | Skipped | **DO NOT REPLACE** |
| `data/endou/umn/umn00.xtx` | `00..10` | `1024×256` | `4096×1024` | `0x0 / 16 / T8` (`0x378..0x3BC`, U.M.N. terminal menus & icons) | **`01.png` = Yes** | — | Missed | **Mixed** (Secondary Wave — Procedural frames `#13` + AI icons `#16`) |
| `data/endou/umn/umn00.xtx` | `11` | `512×128` | — | `0x0 / 8 / CT32 / none` (legacy raw 32-bit upload fallback) | **Yes** | — | Skipped | **DO NOT REPLACE** |
| `data/yajima/cf_rader00.xtx` | `00` | `256×256` | `1024×1024` | `0x0 / 16 / T8 / 0x338` (field radar `128×128` grid at `(0,0)`) | No | — | Missed | **Procedural (`#13`)** |
| `data/yajima/cf_rader00.xtx` | `01` | `256×256` | `1024×1024` | `0x0 / 16 / T8 / 0x33C` (field radar left/right bars `8×144` × 2 at `(128,0)`) | No | — | Missed | **Procedural (`#13`)** |
| `data/yajima/title_obj.xtx` | `00` | `120×72` | `480×288` | `0x0 / 8 / CT32 / none` (4× `120×18` title screen labels) | No | — | Missed | **Optional / Deferred** *(Note: `OPTIONS` label is synthesized in `title.c` from `sOptionsLabelGrey` — replacing `title_obj.xtx` alone risks visual mismatch)* |
| `data/yamamoto/stat/stat.xtx` | `00` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x2E4` (digits, HP/EP/AP/BG, foot bar, face buttons, plate, badges, arrows, gauges) | No | `#xbox`, `#swap`, `#xbox-swap` | Partial (no swap) | **Procedural (`#14`)** *(100% clean-room)* |
| `data/yamamoto/stat/stat.xtx` | `01` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x2E0` (22× status icons `22×24`, 1× mini-face `(0,72)`, HI-CRITICAL / POINT x02/04/10) | No | — | Partial (`trace()`/`soften()`) | **Mixed:** HI-CRITICAL/POINT/oval = **Procedural (`#14`)**; 22 status icons = **AI Upscaling (`#15`/`#16`)**; `(0,72)` face = **Portraits/AI (`#16`/`#18`)** |
| `data/yamamoto/stat/stat.xtx` | `02` | `1024×256` | `4096×1024` | `0xC0 / 16 / T8 / 0x2F4` (battle map panel quarter `64×63` + group marks, palette 0) | No | — | Redrawn | **Procedural (`#14`)** *(100% clean-room)* |
| `data/yamamoto/stat/stat.xtx` | `03` | `1024×256` | `4096×1024` | `0xC0 / 16 / T8 / 0x2E4` (18× `20×24` turn-order mini-faces, B/G/M, frames, event slot & 4 event cards, boost ring/emblems) | No | — | Partial (`soften()`/`trace()`) | **Mixed:** frames/B-G-M/event slot & cards = **Procedural (`#14`)**; 18 mini-faces = **AI Upscaling / Portraits (`#16`/`#18`)**; boost emblems `(128,32,24×15)` & `(154,96,85×31)` = **AI Upscaling / Procedural (`#14`/`#16`)** |
| `data/yamamoto/stat/stat.xtx` | `04` | `1024×256` | `4096×1024` | `0xC0 / 16 / T8 / 0x2D4` (battle map panel quarter `64×63` + group marks, palette 2) | No | — | Redrawn | **Procedural (`#14`)** *(100% clean-room)* |
| `data/yamamoto/stat/stat.xtx` | `05` | `1024×256` | `4096×1024` | `0x40 / 16 / T8 / 0x2F0` (**17× `40×80` battle portraits** `chrId 0..16` + **`55×80` active-unit glow** at `(200,160)`) | No | — | Blunt `smooth=True` | **Mixed:** 17× `40×80` portraits = **Portraits (`#17`/`#18`)**; `(200,160,55×80)` glow = **Procedural (`#14`)** |
| `data/yamamoto/stat/stat.xtx` | `06` | `1024×256` | `4096×1024` | `0x80 / 16 / T8 / 0x2D0` (battle name font: 25 cols of `10×18`, `0-9 A-Z a-z` + `.`, `'`, `/`, `-`) | No | — | Partial (missed `. ' / -`) | **Procedural (`#14`)** *(100% clean-room)* |
| `data/yamamoto/stat/manu.xtx` | `00` | `1024×256` | `4096×1024` | `0x0 / 16 / T8 / 0x40` (4 command bars `142×32` + 7 words `105×20`: ETHER..W-ACT) | No | — | Redrawn | **Procedural (`#14`)** *(100% clean-room)* |
| `data/yamamoto/stat/cur.xtx` | `00` | `128×128` | `512×512` | `0x0 / 16 / T8 / 0x20` (enemy target: 6× `36×50` arrow frames + `29×29` ground ring) | No | — | Missed | **Procedural (`#14`)** *(100% clean-room)* |
| `data/yamamoto/stat/cur.xtx` | `01` | `128×128` | `512×512` | `0x0 / 16 / T8 / 0x28` (ally target: 6× `36×50` arrow frames + `29×29` ground ring) | No | — | Missed | **Procedural (`#14`)** *(100% clean-room)* |

> **PS2 GS VRAM Architecture Note (Why `stat.xtx` is `1024×256` but only uses `x = 0..256` on `02..06`):**  
> On PS2 GS with `buffer_width = 16` (`1024` 8-bit texels/row), each `0x40`-block step shifts horizontally by one `256`-pixel page (`0x0` → page 0, `0x40` → page 1, `0x80` → page 2, `0xC0` → page 3). Consequently, pixels in `x = 256..1023` of `stat.xtx/02..06` are merely adjacent VRAM pages decoded through the wrong CLUT and are **never sampled by the game**. In clean-room procedural mode, those unused columns can remain transparent `(0,0,0,0)`, compressing to nearly zero bytes in PNG/BC7!

### 3.2 Secondary / Minigame UI Twins (Deferred Beyond Core Wave 1)

Tracked for future completeness (supported by `x1_buttons.c` and `x1_texture_twin.cpp`, out of scope for Ep I Core UI MVP):
- **Network Casino (`data/tanaka/`):** `BG.xtx`, `slot_1.xtx`, `slot_2.xtx`, `poker_1.xtx`, `exchange1.xtx`, `exchange2.xtx`, `base.xtx` (10 pics), `window.xtx`, `w1.xtx`, `help_all.xtx` (button rules), `poker_2.xtx` (7 pics), `spade/clover/heart/dia.xtx` (3 pics ea), `dataviewer.xtx` (button rules), `sam.xtx`, `01_Y1..30_W4.xtx`.
- **Xeno Card (`data/carddata/`):** `help/help2.xtx` (26 pics, button rules), `tuto/Tutorial.xtx` (26 pics, button rules), `deckmake/deck_gra.bin#0` (button rules).
- **A.G.W.S. Battle Minigame (`data/nisimori/`):** `select.bxx@6256` (button rules), `help.npr@6368064` & `help.npr@9550656` (button rules).

---

## 4. Cell-by-Cell Coordinate & Pipeline Categorization

The complete machine-readable specification lives in [`docs/ep1-atlas-manifest.json`](ep1-atlas-manifest.json). Below is the architectural breakdown by pipeline track.

### 4.1 Typography & Inline Button Glyphs — Track: Procedural Art (`#12`)
- **`data/font0.tex` (field/battle) & `data/font1.tex` (menu/shop/U.M.N.):**
  - Grid: `32 × 32` cells of `20 × 24` console pixels (`640 × 768` at 1× → `2560 × 3072` at 4×).
  - **Sheet `03.png` (`cells 704..1017`, `y = 528..768`):** All English proportional Latin letters, accented European glyphs, digits, and punctuation. **Must cover all 314 cells** (not just the 163 slots v0.7 redrew — fill missing ASCII symbols `* / < > @ ~ \ ^ _ ` { } | — …`).
  - **Sheet `00.png`:** Targeted clean redraw of inline PlayStation face-button symbols (`×` `0xA1DF`, `○` `0xA1FB`, `□` `0xA2A2`, `△` `0xA2A4`), full-width ASCII (`0xA3B0..0xA3FA`), and common English UI symbols (`→ ← ↑ ↓ ★ ♪ ※ …`).
  - **`data/font0.tex#xbox/00.png` & `data/font1.tex#xbox/00.png` (`80 × 24` at 1× → `320 × 96` at 4×):** 4 cells of `20 × 24` in exact order `[A, B, X, Y]`. Note: `x1_buttons_glyph_image()` always uses `#xbox` (Confirm/Cancel swapping happens at the character-code level before sheet lookup).
  - **Font Redesign Notes (User Request):** Re-evaluate typography, weight, proportions, and `font_shadow` / `font_margin` tuning cleanly in `#12` rather than copying v0.7's `SairaSemiCondensed` squeeze logic verbatim.

### 4.2 Windows, Menus, Cursors, Lettering & Radar — Track: Procedural Art (`#13`)
- **`cfwin.xtx/00` & `menu01.xtx/00` (palette `0x378`):**
  - Window interior fill tile: `(0, 0, 128, 128)`. **Hard invariant:** nothing may extend past `x=128` or `y=128` into `128..141`, because `ew_sprt_set_cursor_uv.c` samples `frameUV` border pieces at `128..160` (`0x800..0xA00` in 1/16th texels = `128..160`!).
  - **Important Distinction (`cfwin.xtx` vs `menu01.xtx` border UVs!):**
    - `end_print.c` (`win_uv[0..7]`) draws 3 px menu borders from `(141..147, 0..128)`, `(0..128, 141..147)`, and corners `(141..147, 141..147)`.
    - `ew_sprt_set_cursor_uv.c` (`frameUV[0..7]`) draws 16 px field dialogue borders from `(0..128, 128..160)`, `(128..160, 0..128)`, and corners `(128..160, 128..160)`! Because `141..147` sits inside `128..160`, placing a crisp vector border cleanly at `142..146` works for *both* systems simultaneously (preserving transparency outside `142..146` so dialogue windows have clean margins!).
  - Animated cursors/arrows (`cur_uv` / `EW_sprtSetCursorUV`):
    - Hand/pointer (8 frames, `16×16`): `(0..128, 192, 16×16)`
    - More-text-below (4 frames, `16×16`): `(0..64, 176, 16×16)`
    - Scroll up (4 frames, `16×16`): `(64..128, 160, 16×16)`
    - Scroll down (4 frames, `16×16`): `(64..128, 176, 16×16)`
  - Face buttons (`pad_uv[0..3]`, lit `y=208`, dim `y=232`): 4× `22×24` at `x = 0, 22, 44, 66`, aspect-corrected by `ROUND = 6/7`, emitted in all 4 variants (`""`, `#xbox`, `#swap`, `#xbox-swap`).
  - Shoulder page tabs (`menu01.xtx/00` only, `others_uv[9,10,13..22]`): `(160, 20, 29×20)`, `(189, 20, 29×20)`, `(160, 60, 29×20)`, `(189, 60, 29×20)`, `(218, 0, 29×20)`, `(218, 20, 29×20)`, `(218, 40, 22×22)`, `(218, 62, 22×22)`.
  - Selection/header strip (`menu01.xtx/00` `win_uv[11]`): `(512, 186, 165×24)`.
  - Small decorative sprites (`menu01.xtx/00` `others_uv[12, 24]` & `icom_uv[43]`): `(160, 80, 16×16)`, `(176, 80, 8×8)`, `(209, 232, 32×24)` — redraw cleanly as vectors (`#13`) or upscale (`#16`), replacing v0.7's `trace()`.
- **`cfwin.xtx/01` & `menu01.xtx/01` (palette `0x36C`):**
  - `tag_uv[0..25]` uppercase `A..Z` (`y=0, h=16`, `x=253..512`), `tag_uv[26..51]` lowercase `a..z` (`y=16, h=11`, `x=253..460`).
  - `num_uv[0..9]`: big digits `0..9` (`(88 + i*11, 227, 11×16)`), small digits `0..9` (`(88 + i*10, 243, 10×13)`), punctuation `/` (`(199,227,8×16)` & `(200,243,7×13)`), `:` (`(188,243,10×13)`), `+ - % ( )` (`(88..143, 211, 11×16)`), `.` (`(143,211,4×4)`).
  - `menu01.xtx/01` `name_uv[0]`: `(256, 210, 105×24)` (`"KOS-MOS"`).
  - `cfwin.xtx/01` pause snapshot credit (`game_pause_disp.c:41`): `(256, 27, 416×20)` (missed in v0.7!).
- **`cfwin.xtx/03` (palette `0x35C`, `btl_msg_uv2[0..7]`):**
  - 4 inline battle-message face buttons (`22×24`): `(353, 143)`, `(375, 143)`, `(397, 143)`, `(419, 143)` — emitted in all 4 button twins (`""`, `#xbox`, `#swap`, `#xbox-swap`).
  - 4 inline event-slot badges (`18×46`): `(281, 143)`, `(299, 143)`, `(317, 143)`, `(335, 143)` — share design with `stat.xtx/03` event cards (`#14`).
- **`menu01.xtx/02` (palette `0x37C`, procedural portion):**
  - `pad2_uv[0..21]` (22× `22×24` SELECT/BACK, START, D-pad, R1/L1/R2/L2 lit & dim at `x=256..388, y=67..163`) — emit both `""` and **`#xbox` + `#xbox-swap`**!
  - Empty slot `(388, 211, 20×24)`, `L`/`R` markers `(468, 187, 16×16)` & `(484, 187, 16×16)`, equipped checkmark `(316, 187, 20×24)`.
- **`menu02.xtx/02` (`others2_uv[0..2]`):** Help bar top rule `(0, 201, 500×7)`, left accent `(230, 56, 10×72)`, clear backdrop `(0, 208, 384×48)`.
- **`cf_rader00.xtx/00` & `01` (field radar):**
  - `00.png` (palette `0x338`): `128×128` radar grid at `(0, 0)`.
  - `01.png` (palette `0x33C`): left bar `(128, 0, 8×144)` and right bar `(136, 0, 8×144)`.

### 4.3 Battle HUD, Bars, Gauges, Cursor & Button Prompts — Track: Procedural Art (`#14`)
- **`stat.xtx/00` (100% procedural, 4 button variants `""`, `#xbox`, `#swap`, `#xbox-swap`):**
  - Big digits `0..9` (`(i*12, 144, 12×16)`), small digits `0..9` + `?/-` (`(i*10, 160, 10×13)`), damage digits `0..9` (`(i*15, 106, 15×22)`), `/` (`(122, 144, 8×16)`).
  - Labels `HP`, `EP`, `AP`, `BG` (`(i*18, 174, 18×12)`).
  - Foot bar `L1 ◀ CHANGE   BOOST ▶ R1` (`LB`/`RB` in `#xbox`/`#xbox-swap`): `(76, 175, 179×12)`.
  - Face buttons (`24×24`, lit `y=192`, dim `y=216`, `x=0..96`, `ROUND` aspect-corrected).
  - Name plate top-left quarter (mirrored/tinted by engine): `(131, 195, 58×13)`.
  - Battle callout words: `CRTC` `(132,209,43×14)`, `ST` `(132,223,43×14)`, `MISS` `(132,237,43×14)`, `REV` `(175,209,31×14)`, `DEF` `(175,223,31×14)`.
  - AP arrows & BP bar frame: `(0,240,24×16)`, `(24,240,24×16)`, `(48,240,60×16)`.
  - Acting-unit rotating arrow (8 frames, `16×16`): `(i*16, 128, 16×16)`.
- **`stat.xtx/01` (procedural portion):**
  - HI-CRITICAL pill `(124, 0, 132×24)`, `HI-CRITICAL` `(155, 25, 97×16)`, `POINT x` `(177, 42, 65×16)`, multipliers `02`/`04`/`10` `(177 + i*24, 59, 24×16)`.
- **`stat.xtx/02` & `04` (100% procedural):**
  - Battle formation map panel quarter `(0, 0, 64×63)` + mirrored group connectors `(0, 64, 12×11)` and `(0, 75, 12×11)`.
- **`stat.xtx/03` (procedural portion):**
  - `B`/`G`/`M` indicators `(240,32)`, `(224,48)`, `(240,48)` (`16×16` ea); turn-order frames `(192,32,25×29)` & `(216,64,28×33)`; turn triangles `(192,62,16×16)` & `(192,78,16×16)`; event slot frame `(128,50,24×78)` + 4 event cards `18×46` at `(154,1)`, `(173,1)`, `(154,48)`, `(173,48)`.
- **`stat.xtx/05` (procedural portion):**
  - Pulsing active-unit glow box at `(200, 160, 55×80)`.
- **`stat.xtx/06` (100% procedural):**
  - Battle name font (`25` cols of `10×18`): indices `1..62` (`0..9 A..Z a..z`), **plus** `.` (`idx 147`, `(220,90)`), `'` (`idx 152–154`, `(20..40,108)`), `/` (`idx 177`, `(20,126)`), `-` (`idx 197`, `(220,126)`).
- **`manu.xtx/00` (100% procedural):**
  - 4 command bar expansion frames `(0, i*32, 142×32)` + 7 labels `(143, i*20, 105×20)` (`ETHER`, `ITEM`, `MOVE`, `A.G.W.S. ▲`, `A.G.W.S. ▼`, `GUARD`, `W-ACT`).
- **`cur.xtx/00` (enemy) & `01` (ally) (100% procedural — NEW):**
  - 6 animated target arrow frames (`36×50` in 3×2 grid: `(0..108, 0..100)`).
  - 1 spinning ground ring (`29×29` at `(99, 99)` to `(128, 128)`, sampled at UV `0.7795..1.0`).

### 4.4 Small UI Icons & Emblems — Track: Offline AI Upscaling (`#15` / `#16`)
Every cell below MUST be **cropped individually → edge-padded (replicate/alpha-aware) → upscaled at 4× via Spandrel/OpenModelDB (`4x-AnimeSharp` / `4x_IllustrationJaNai_V1` / `4x-UltraSharp` / `4x-PixelPerfectV4`) → cleanly alpha-processed → pasted back at exact `w*4 × h*4`** so zero neighbor bleed occurs:
- **`menu01.xtx/02` (`icom_uv` — 41 item/equip/ether/skill icons, `20×24`):**
  - Rows: `(388,67)×6`, `(388,91)×6`, `(388,115)×4`, `(388,139)×6`, `(388,163)×6`, `(388,187)×4`, `(256,162)×6`, `(256,186)×3`.
  - *(Note: tile backdrop can optionally be standardized to match the procedural theme in `#16`, replacing v0.7's brittle brightness-thresholding `icon()` hack with clean alpha/edge-preserving AI upscaling or segmented matte extraction.)*
- **`stat.xtx/01` (22 battle status icons, `22×24`):**
  - Row 0: `(0,0)×5`; Row 1: `(0,24)×6`; Row 2: `(0,48)×6`; Row 3: `(22,72)×5` *(col 0 `(0,72)` is a mini-face — see Portraits)*.
- **`cfwin.xtx/02` (`btl_msg_uv[0..22]` — 23 battle message icons, `22×24`):**
  - `(256,47)×5`, `(256,71)×6`, `(256,95)×6`, `(256,119)×6`.
- **`cfwin.xtx/04` (`btl_msg_uv3[0..5]` — 6 battle message mini-icons):**
  - 3× `20×24` at `(160,0)`, `(180,0)`, `(200,0)`; plus `(160,24,9×10)`, `(169,24,13×10)`, `(182,24,11×10)`.
- **`stat.xtx/03` (2 battle HUD emblems):**
  - Boost marker `(128, 32, 24×15)` and Boost gauge plate `(154, 96, 85×31)`.
- **`menu02.xtx/00, 01, 02, 03` (Secondary UI icons & Segment File / U.M.N. / Ether art):**
  - `ether_uv[0..4]` (`menu02/00`), `umn_uv[0..11]` (`menu02/00`), `seg_uv[0..23]` (`menu02/01`), `umn3_uv[0..3]` (`menu02/01`), `umn2_uv[0..3]` (`menu02/02`).

### 4.5 Character & A.G.W.S. Portraits — Track: Nano Banana Image Editing (`#17` / `#18`)
Never pass full sprite sheets to image editing models. Crop each portrait cell individually, run style-consistent Nano Banana restoration with deterministic alignment/alpha post-processing, and paste back at exact `w*4 × h*4`:
- **`menu01.xtx/05..09` — 10 Hero Character Portraits (`64×93` → `256×372` at 4×):**
  - `05.png` (`face00_uv`, palette `0x38C`): `(512, 0, 64×93)`, `(576, 0, 64×93)`
  - `06.png` (`face01_uv`, palette `0x398`): `(640, 0, 64×93)`, `(704, 0, 64×93)`
  - `07.png` (`face02_uv`, palette `0x39C`): `(512, 93, 64×93)`, `(576, 93, 64×93)`
  - `08.png` (`face03_uv`, palette `0x3A8`): `(640, 93, 64×93)`, `(704, 93, 64×93)`
  - `09.png` (`face04_uv`, palette `0x3AC`): `(768, 0, 64×93)`, `(832, 0, 64×93)`
  - *(Note: POC v0.7 mistakenly looped over ALL 10 portrait rectangles on ALL 5 sheets `05..09` — only the 2 cells matching each sheet's palette actually have valid colors on that sheet!)*
- **`menu01.xtx/04` — 8 A.G.W.S. Portraits (`63×48` → `252×192` at 4×):**
  - `face_agws_uv[0..7]` (palette `0x3B8`): `(768 + i*64, 93, 63×48)` and `(768 + i*64, 141, 63×48)` for `i = 0..3`.
- **`stat.xtx/05` — 17 Battle HUD Portraits (`40×80` → `160×320` at 4×) *(NEW — missed by v0.7)*:**
  - `chrId 0..16` (palette `0x2F0`): `(col*40, row*80, 40×80)` for `(row 0, col 0..5)`, `(row 1, col 0..5)`, `(row 2, col 0..4)`.
- **Mini-Faces (`20×24` → `80×96` at 4×) — Evaluate `#16` AI Upscaling vs `#18` Nano Banana:**
  - `menu01.xtx/03` (`face_puti_uv[0..9]`, palette `0x3BC`): 10 mini-faces at `(896 + i*20, 0)` (`i=0..5`) and `(896 + i*20, 24)` (`i=0..4`, incl. col 4 at `(976, 24)`).
  - `stat.xtx/03` (turn-order mini-faces, palette `0x2E4`): 18 mini-faces at `(65 + col*21, row*25 + 1)` (`row 0..4, col 0..2`) and `(193 + col*21, 1)` (`col 0..2`).
  - `stat.xtx/01` (status mini-face, palette `0x2E0`): 1 mini-face at `(0, 72, 22×24)`.

---

## 5. v0.7 POC Code Audit: Reuse vs. Clean Rewrite

| POC File | Keep / Adapt | Rewrite Cleanly |
| --- | --- | --- |
| `generate.py` | Baseline font cell math (`CW=20, CH=24, FIRST=704`), `ink_of()` bounding concept, `S=4, SS=4` supersampling. | **Full rewrite in `#12`:** Remove hardcoded `REPO/app/ui/fonts` path (declare permissive bundled/fetched fonts in `xenosaga-modern-ui`); remove extracted PS2 `03.png` dependency for clean-room builds; cover all 314 proportional slots on `03.png` + targeted symbols on `00.png` + `#xbox/00.png` strip; design around `font_shadow` / `font_margin` (`mod.toml`) and full typography redesign. |
| `draw.py` | `ROUND = (512/448)/(4/3)` 4:3 aspect-correction constant, `Brush` supersampled drawing helpers (`poly`, `rect`, `ring`, `path`, `text`), `cell()` premultiplied downsample & rim-bleed hygiene. | **Refactor into clean-room `Canvas` / `AtlasBuilder` (`#11`):** Start from **blank `(W*S, H*S)` transparent RGBA** in procedural mode (never copy PS2 base pixels!); support optional extracted-base compositing ONLY in `--mode hybrid`; **delete** `scale2x()`, `trace()`, `soften()`, `picture()` heuristics (replaced by `#15`/`#16` Spandrel AI upscaling and `#17`/`#18` Nano Banana portraits); parameterize all 4 button modes (`""`, `#xbox`, `#swap`, `#xbox-swap`). |
| `menus.py` | Exact verified coordinates for `window()`, `arrows()`, `face_buttons()`, `tabs()`, `pads()`, `others2_uv` help bar. | **Refactor in `#13`:** Generate all 4 button variants (`""`, `#xbox`, `#swap`, `#xbox-swap`) including `menu01.xtx#xbox-swap/02.png` and `cfwin.xtx{,#xbox,#swap,#xbox-swap}/03.png`; add `cfwin.xtx/01` pause credit & `cf_rader00.xtx/00..01`; **remove** brightness-thresholding `icon()` hack and portrait `picture()` loop (delegate to `#16` and `#18`); stop painting all 10 portraits onto every `menu01/05..09` sheet. |
| `battle.py` | Exact verified coordinates for `stat.xtx/00,01,02,03,04,06`, `manu.xtx/00`, `cfwin/01` & `menu01/01` lettering, opaque-outline strategy (`cut=True` for `MENU_BLEND_OPAQUE`). | **Refactor in `#14`:** Generate all 4 button variants (`""`, `#xbox`, `#swap`, `#xbox-swap`) for `stat.xtx/00`; add `cur.xtx/00..01` (6 arrow frames + ground ring); add missing `stat.xtx/06` punctuation (`. ' / -`); split `stat.xtx/05` into procedural glow `(200,160,55×80)` + portrait track `17× 40×80`; remove `trace()`/`soften()`/`smooth=True` calls (delegate icons/faces to `#16`/`#18`). |

---

## 6. Architecture, Legal Guardrails & Packaging Recommendations

1. **Dual-Mode Build Architecture (`#11`):**
   - `python -m modern_ui build --mode procedural --out dist/xenosaga-modern-ui` → **100% clean-room**, zero PS2 inputs required, produces a legally distributable `.zpk` containing all purely procedural sheets (`font0/1`, `cfwin/00,01,03`, `menu01/00,01`, `menu02/02` help bar, `cf_rader00/00,01`, `stat/00,02,04,06`, `manu/00`, `cur/00,01`, plus all `#xbox`/`#swap`/`#xbox-swap` variants).
   - `python -m modern_ui build --mode hybrid --extracted <zmod-extract-dir> --upscaled <cache> --portraits <cache> --out dist/xenosaga-modern-ui-full` → User-run local build that also builds mixed/asset sheets (`menu01/02..09`, `stat/01,03,05`, `cfwin/02,04`, `menu02/00,01,03`, `umn00/00..10`) cleanly on the user's machine.
2. **PNG + Optional DDS (`BC7` / `BC3`) Pipeline (`#11`):**
   - Default output: 8-bit RGBA PNG (fast iteration, lossless).
   - Optional `--format dds` (via `texconv` / `compressonatorcli` / `cuttlefish`): encode 4× `4096×1024` sheets as **BC7 (`DXGI_FORMAT_BC7_UNORM`)** — cuts VRAM and `.zpk` footprint by ~4× with near-lossless UI edges and full 8-bit alpha (safe for both standard and `128 opaque` console-alpha sheets).
   - Always validate with `zmod check --game x1` and pack with `zmod pack --game x1`.
3. **Strict Public Legal Guardrail:**
   - Never commit extracted PS2 PNGs, upscaled copyrighted sprites, Nano Banana outputs derived from PS2 faces, or in-game screenshots to git or public GitHub issues/artifacts.
   - All local caches (`extracted/`, `cache/upscaled/`, `cache/portraits/`, `dist/`) stay gitignored.
4. **Downstream Issue Handoff:**
   - **`#11` (Build Harness):** Consume [`docs/ep1-atlas-manifest.json`](ep1-atlas-manifest.json) to scaffold the clean-room/hybrid CLI, `mod.toml` generator, PNG/DDS encoder hook, and `zmod check`/`pack` runner.
   - **`#12` (Fonts):** Redesign `font0.tex`/`font1.tex` (`03.png` all 314 slots, `00.png` PS2 symbols, `#xbox/00.png` 4-cell strip) + evaluate `font_shadow`/`font_margin`.
   - **`#13` (Menus & Windows):** Implement clean-room `cfwin/00,01,03`, `menu01/00,01`, `menu01/02` (`pad2_uv`), `menu02/02` (`others2_uv`), `cf_rader00/00,01` with all 4 button modes.
   - **`#14` (Battle HUD):** Implement clean-room `stat/00,02,04,06`, `stat/01,03,05` procedural layers, `manu/00`, and `cur/00,01` with all 4 button modes.
   - **`#15` / `#16` (AI Upscaling):** Use manifest cell coords to crop, edge-pad, benchmark, upscale, and reassemble `menu01/02` (`icom_uv`), `stat/01` (status icons), `cfwin/02,04`, `stat/03` emblems, and `menu02/00..03`.
   - **`#17` / `#18` (Portraits):** Use manifest cell coords to crop, Nano-Banana-edit, alpha-matte, and reassemble `menu01/05..09` (`64×93` × 10), `menu01/04` (`63×48` × 8), `stat/05` (`40×80` × 17), and evaluate mini-faces (`menu01/03`, `stat/03`, `stat/01`).
