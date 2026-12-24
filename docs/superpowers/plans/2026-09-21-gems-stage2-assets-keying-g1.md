# Stage 2 — gems-cutout assets: backgrounds, poses, mouths, keying, G1 asset tier

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `style_key: gems-cutout` script produces (stub and real) the full asset set — a background per scene × format, an RGBA pose per `(character, pose)`, six mouth sprites per character, mouth anchors — passes the G1 asset tier (local checks, no model) then the frame tier (the existing VLM rubric), and still produces video (Ken Burns on the background, characters not yet composited — that is stage 3). The `textbook-2color` style comes out as before.

**Architecture:** `config/style.yaml` adds a `styles.gems-cutout` block (prompts per asset type, six palettes, keying and asset check thresholds); `StyleConfig.known_styles()` replaces the hard `style_key` comparison. `storyforge/animate/keying.py` (HSV around magenta → alpha, erode, feather) and `storyforge/animate/asset_check.py` (background grain, alpha coverage, bbox, colour count, mouth cells) are pure functions on images, tested with synthetic images. `storyforge/produce/gems_assets.py` generates + caches + runs the safety ladder for backgrounds/sheets/poses/mouths, calling Gemini vision through the existing `LLM` interface to get mouth anchors. `storyforge/comply/gate_assets.py` is the G1 asset tier: fail → regenerate with a note up to `asset_check.max_attempts` times, then the human queue (D-020), recording `screenings` like the existing G1. The pipeline branches on `style_key`; stubs (`FakeGemsGen`, `StubVision`) write to `work/assets/`, real ones to `assets/`.

**Tech Stack:** Python 3.12, pydantic v2, Pillow + numpy (no opencv), google-genai (images + vision), ffmpeg via subprocess, pytest, ruff.

Spec: `docs/superpowers/specs/2026-09-21-gems-cutout-animation-design.md` (sections 4, the G1 part of 6, 7). Stage 1 is done (`7334537..0baf805`): `lines` parser, `SceneChar(pose,pos,depth,motion,facing)`, `Script.palette_key`, `Script.check_visuals()`, `vocab.POSES`.

## Global Constraints

- Documentation, comments, docstrings, error messages: Vietnamese. Variable/function/config key names: English.
- Pipeline order unchanged: `ingest → G0 → chars → images → G1 → voice → align → assemble → G2`. Every paid image/vision call comes AFTER G0. API errors → `ProviderError` propagates (fail closed), it is not a content block.
- Every API call is wrapped in `api_retry()` (tenacity) — `GeminiImageGen.generate` and `GeminiLLM.generate_json` already are; do not call the client directly elsewhere.
- Safety ladder when blocked: 3 steps `images.yaml.safety_ladder`, exhausted → human queue, the job does NOT hang (D-020).
- Prompts only describe technique; do NOT name studios/series/directors; no reference images from the sample video (spec section 6).
- Magenta `#FF00FF` is the key colour: forbidden in every palette; poses and mouths are generated on a magenta background.
- Poses: facing **right**, mouth closed, full body. Mouth set: 2×3 grid, cells in order A B C D E F.
- Asset checks (no model): the background has grain (local standard deviation ≥ threshold); pose alpha covers 15–70% of the frame, bbox does not touch the edge, colour count after quantisation ≤ N; every mouth cell has strokes. Thresholds in `style.yaml`, not hard-coded.
- Record `ruleset_version` and `model_version` in every `screenings` record (rule 7) — including the asset tier (model_version = algorithm name + parameters).
- No `git add -A`. Another session is in the middle of editing `storyforge/comply/gate_script.py`, `ip_check.py`, `rewriter.py`, `ruleset.py`, `tests/test_gate_script.py` — **do not touch**. `gate_image.py`, `gate_upload.py`, `llm.py`, `screenings.py`, `models.py` are not on that list and may be edited. Read `docs/04-CONTENT-RULES.md` before editing any file in `comply/`.
- Run tests in PowerShell: `$env:PYTHONUTF8 = "1"; $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User"); python -m pytest <files> -v` (a bare `pytest` cannot import `storyforge`). Read the `skipped` count — e2e skips silently when ffmpeg is missing; it must be 0.
- `.py`/`.yaml` files containing Vietnamese: use the Write/Edit tool, not a bash heredoc.
- Commit: write the message to `.superpowers/sdd/task-N-commit.txt` then `git commit -F`.
- After every task: `examples/co-be-quang-khan-do.json`, `tests/fixtures/lines-script.json`, `tests/regression/cases/*.json` still load; the textbook e2e and dialogue e2e (stage 1) still pass; `ruff check storyforge/ tests/ scripts/` clean.
- Stubs do not write into the repo's `assets/`: everything stubbed lives under `work/assets/`. After e2e `git status` must not show new files in `assets/`.

## File map

| File | Role |
|---|---|
| `config/style.yaml` | Adds `styles.gems-cutout`: `prompt_suffix`, `sheet_suffix`, `background_suffix`, `pose_suffix`, `mouth_suffix`, `keying`, `asset_check`, `palettes` (6). |
| `config/images.yaml` | `models.asset`, `sizes.asset` (flash 1K for backgrounds/poses/mouths). |
| `storyforge/core/config.py` | `KeyingCfg`, `AssetCheckCfg`, `PaletteDef`, `GemsStyleCfg`; `StyleConfig.styles/known_styles()/gems()`; `ImagesModels.asset`, `ImagesSizes.asset`. |
| `storyforge/ingest/script_parser.py` | `Scene.visual_prompt` (image_prompt or background). |
| `storyforge/animate/keying.py` (new) | `key_color(img, cfg) -> RGBA`, `AlphaStats`, `alpha_stats(rgba, margin)`. |
| `storyforge/animate/asset_check.py` (new) | `local_std`, `check_background`, `check_pose`, `split_grid`, `check_mouth_cells`. |
| `storyforge/produce/stubs.py` | `FakeGemsGen` (fake images per asset type), `StubVision` (mouth anchor from bbox), `stub_gems_palette`. |
| `storyforge/produce/gems_assets.py` (new) | Prompts per type; `build_backgrounds`, `build_poses`, `build_mouths`, `regenerate_*`; cache + manifest; `Background`, `PoseAsset`, `MouthSet`. |
| `storyforge/produce/chars.py` | `build_sheets(..., suffix=None, subdir="")` so gems sheets do not overwrite textbook sheets. |
| `storyforge/produce/images.py` | `queue_for_human(..., prompts=None, assets=None)`. |
| `storyforge/comply/gate_assets.py` (new) | G1 asset tier: `screen_assets`, `run`, `AssetGateDeps`, `AssetGateOutcome`. |
| `storyforge/comply/gate_image.py` | `ImageGateDeps.check_colors`, `.regenerate`; the VLM reads `scene.visual_prompt`. |
| `storyforge/produce/pipeline.py` | Gems branch: gems sheets, poses, mouths, backgrounds per format, two-tier G1, Ken Burns on the background. |
| `tests/fixtures/gems-script.json` (new) | Gems script with 3 scenes, 3 characters, with dialogue. |
| `tests/test_keying.py`, `tests/test_asset_check.py`, `tests/test_gems_assets.py`, `tests/test_gate_assets.py` (new), `tests/test_produce_pure.py`, `tests/test_script_parser.py`, `tests/test_render_e2e.py` | Tests. |
| `docs/01-SPEC.md`, `docs/05-ART-DIRECTION.md`, `docs/DECISIONS.md` | Gems steps 02/03; gems-cutout section; D-034. |

---

### Task 1: gems-cutout style config, palettes, thresholds; the pipeline accepts multiple styles

**Files:**
- Modify: `config/style.yaml` (add a `styles:` block at the end of the file)
- Modify: `config/images.yaml` (`models`, `sizes`)
- Modify: `storyforge/core/config.py:169-215` (`StyleConfig`), `:409-417` (`ImagesModels`, `ImagesSizes`)
- Modify: `storyforge/ingest/script_parser.py` (`Scene.visual_prompt`)
- Modify: `storyforge/produce/pipeline.py:132-133`
- Test: `tests/test_produce_pure.py`, `tests/test_script_parser.py`

**Interfaces:**
- Produces: `KeyingCfg(hue_center_deg, hue_tol_deg, sat_min, val_min, erode_px, feather_px)`; `AssetCheckCfg(bg_min_local_std, bg_block_px, pose_alpha_min, pose_alpha_max, pose_edge_margin_px, pose_max_colors, mouth_min_ink_fraction, mouth_max_ink_fraction, max_attempts)`; `PaletteDef(key, name_vi, colors: list[str])`; `GemsStyleCfg(prompt_suffix, sheet_suffix, background_suffix, pose_suffix, mouth_suffix, key_color, keying, asset_check, palettes).palette(key) -> PaletteDef`, `.style_text(palette) -> str`; `StyleConfig.styles: dict[str, GemsStyleCfg]`, `.known_styles() -> list[str]`, `.gems(key) -> GemsStyleCfg`; `ImagesModels.asset`, `ImagesSizes.asset`; `Scene.visual_prompt -> str`.

- [ ] **Step 1: Failing test** — add to `tests/test_produce_pure.py`:

```python
def test_style_config_has_gems_style_and_palettes():
    from storyforge.core.config import load_style

    st = load_style()
    assert st.known_styles() == ["textbook-2color", "gems-cutout"]
    g = st.gems("gems-cutout")
    assert [p.key for p in g.palettes] == ["warm-ochre", "teal-dusk", "olive-moss", "plum-night", "slate-blue", "rust-clay"]
    for p in g.palettes:
        assert 5 <= len(p.colors) <= 6
    assert g.key_color == "#FF00FF"
    assert 0 < g.asset_check.pose_alpha_min < g.asset_check.pose_alpha_max < 1
    assert "{palette_hex}" in g.prompt_suffix
    txt = g.style_text(g.palette("warm-ochre"))
    assert "{" not in txt and "#C8973E" in txt


def test_gems_palette_rejects_magenta_and_unknown_key():
    from storyforge.core.config import ConfigError, GemsStyleCfg, load_style

    g = load_style().gems("gems-cutout")
    with pytest.raises(ConfigError, match="palette_key"):
        g.palette("neon")
    bad = g.model_dump()
    bad["palettes"][0]["colors"][0] = "#FF00FF"
    with pytest.raises(ValueError, match="magenta"):
        GemsStyleCfg.model_validate(bad)


def test_unknown_style_key_rejected():
    from storyforge.core.config import ConfigError, load_style

    with pytest.raises(ConfigError, match="style_key"):
        load_style().gems("watercolor")
```

Add to `tests/test_script_parser.py`:

```python
def test_scene_visual_prompt_prefers_image_prompt_then_background(tmp_path):
    d = _lines_script()
    d["scenes"][0]["image_prompt"] = "a little girl on a footpath"
    sc = load_script(_write(tmp_path, d))
    assert sc.scenes[0].visual_prompt == "a little girl on a footpath"
    d = _lines_script()
    d["style_key"] = "gems-cutout"
    d["palette_key"] = "warm-ochre"
    for s in d["scenes"]:
        s.pop("image_prompt", None)
        s["background"] = "sparse woods in the early morning"
    sc = load_script(_write(tmp_path, d))
    assert sc.scenes[1].visual_prompt == "sparse woods in the early morning"
```

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_produce_pure.py -k "gems or style_key" tests/test_script_parser.py -k visual_prompt -v`
Expected: FAIL (`known_styles` does not exist; `visual_prompt` does not exist).

- [ ] **Step 3: Append to `config/style.yaml`**

```yaml
# ---------------------------------------------------------------- the second style
# Each story picks its style with `style_key` in the script: `textbook-2color` (all the keys above)
# or a key in `styles`. Prompts ONLY describe technical characteristics (docs/05-ART-DIRECTION.md).
styles:
  gems-cutout:
    # {palette_hex} = list of colour codes of the story's palette
    prompt_suffix: |
      handmade 2D cut-out animation,
      characters are flat color areas with thin dark outlines, simple round faces, dot eyes,
      gouache painted background with visible brush texture and slightly smudged paint,
      earthy palette limited to {palette_hex},
      no text in the picture
    sheet_suffix: "one single character, full body, three-quarter view, empty beige paper background"
    background_suffix: "only scenery and objects, NO people, NO creatures, NO text, composition leaves empty space in the middle ground for the characters"
    pose_suffix: "full body from head to feet, facing RIGHT, mouth closed, placed on an absolutely flat magenta background #FF00FF, no shadow cast on the background, nothing else besides the character"
    mouth_suffix: "a grid of 2 rows x 3 columns, six MOUTH shapes of exactly this character, only the mouth area seen from the front, order left to right then down: A closed, B slightly open, C half open, D round, E wide open, F pursed; every cell on a flat magenta background #FF00FF, no letters, no numbers"
    key_color: "#FF00FF"
    keying:
      hue_center_deg: 300
      hue_tol_deg: 25
      sat_min: 0.45
      val_min: 0.35
      erode_px: 1
      feather_px: 1
    # Thresholds of the G1 asset tier (no model). Recalibrate once there are real Gemini images (like merge_distance).
    asset_check:
      bg_min_local_std: 6.0        # mean grey standard deviation in bg_block_px cells; flat background ≈ 0
      bg_block_px: 32
      pose_alpha_min: 0.15
      pose_alpha_max: 0.70
      pose_edge_margin_px: 4
      pose_max_colors: 12          # counted on the raw image (with magenta) after median-cut 16 + merge 40
      mouth_min_ink_fraction: 0.02
      mouth_max_ink_fraction: 0.60
      max_attempts: 3
    palettes:
      - {key: warm-ochre, name: đất vàng ấm,   colors: ["#C8973E", "#8C5A2B", "#E8D6A8", "#4F3A1E", "#A34A2A", "#F1E8D2"]}
      - {key: teal-dusk,  name: lam chàm chiều, colors: ["#2F6F73", "#1E3F45", "#B8C9B4", "#E4D9B8", "#8A4B3C"]}
      - {key: olive-moss, name: rêu ô liu,      colors: ["#6B7A3A", "#3E4A22", "#C9C08A", "#8E5A3B", "#EFE6CC", "#2B2A20"]}
      - {key: plum-night, name: mận đêm,        colors: ["#5A3A5C", "#2E2233", "#C89AA6", "#E6D5C3", "#8B6B3D"]}
      - {key: slate-blue, name: xám lam,        colors: ["#4F6B8A", "#2C3E55", "#B9C4CF", "#E8E1D3", "#A8703F", "#7A2E2E"]}
      - {key: rust-clay,  name: gạch nung,      colors: ["#A6462E", "#5E2A1C", "#D9A066", "#F0DEC0", "#3F4A3C"]}
```

- [ ] **Step 4: Edit `config/images.yaml`**

```yaml
models:
  character_sheet: gemini-3-pro-image      # 2K, 5 character ref + 3 style ref
  scene: gemini-3.1-flash-image            # 1K, aspect 9:16
  asset: gemini-3.1-flash-image            # gems-cutout: backgrounds, poses, mouth grid (1K)

sizes:
  character_sheet: "2K"
  scene: "1K"
  asset: "1K"
```

- [ ] **Step 5: Edit `storyforge/core/config.py`**

Add `import colorsys` at the top of the file. Insert BEFORE `class StyleConfig`:

```python
class KeyingCfg(StrictModel):
    """HSV thresholds around magenta → alpha (animate/keying.py)."""

    hue_center_deg: float = Field(ge=0, lt=360, default=300)
    hue_tol_deg: float = Field(gt=0, le=90, default=25)
    sat_min: float = Field(ge=0, le=1, default=0.45)
    val_min: float = Field(ge=0, le=1, default=0.35)
    erode_px: int = Field(ge=0, default=1)
    feather_px: int = Field(ge=0, default=1)


class AssetCheckCfg(StrictModel):
    """G1 asset tier thresholds (no model) for gems-cutout."""

    bg_min_local_std: float = Field(ge=0)
    bg_block_px: int = Field(ge=8, default=32)
    pose_alpha_min: float = Field(gt=0, lt=1)
    pose_alpha_max: float = Field(gt=0, lt=1)
    pose_edge_margin_px: int = Field(ge=0)
    pose_max_colors: int = Field(ge=2)
    mouth_min_ink_fraction: float = Field(gt=0, lt=1)
    mouth_max_ink_fraction: float = Field(gt=0, lt=1, default=0.6)
    max_attempts: int = Field(ge=1)

    @model_validator(mode="after")
    def _ranges(self):
        if not self.pose_alpha_min < self.pose_alpha_max:
            raise ValueError("pose_alpha_min must be < pose_alpha_max")
        if not self.mouth_min_ink_fraction < self.mouth_max_ink_fraction:
            raise ValueError("mouth_min_ink_fraction must be < mouth_max_ink_fraction")
        return self


def _is_magenta_like(hex_color: str, tol_deg: float = 25, sat_min: float = 0.45) -> bool:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    hue, sat, _ = colorsys.rgb_to_hsv(r, g, b)
    d = abs(hue * 360 - 300)
    return min(d, 360 - d) <= tol_deg and sat >= sat_min


class PaletteDef(StrictModel):
    key: str
    name_vi: str
    colors: list[str] = Field(min_length=5, max_length=6)

    @field_validator("colors")
    @classmethod
    def _hex_no_magenta(cls, v: list[str]) -> list[str]:
        out = [_check_hex(c) for c in v]
        bad = [c for c in out if _is_magenta_like(c)]
        if bad:
            raise ValueError(f"palette has a colour close to magenta (the key colour) {bad} — forbidden")
        return out


class GemsStyleCfg(StrictModel):
    prompt_suffix: str
    sheet_suffix: str
    background_suffix: str
    pose_suffix: str
    mouth_suffix: str
    key_color: str = "#FF00FF"
    keying: KeyingCfg = KeyingCfg()
    asset_check: AssetCheckCfg
    palettes: list[PaletteDef] = Field(min_length=1)

    @field_validator("key_color")
    @classmethod
    def _key_hex(cls, v: str) -> str:
        return _check_hex(v)

    @field_validator("palettes")
    @classmethod
    def _unique_keys(cls, v: list[PaletteDef]) -> list[PaletteDef]:
        keys = [p.key for p in v]
        if len(keys) != len(set(keys)):
            raise ValueError(f"duplicate palette keys: {keys}")
        return v

    def palette(self, key: str | None) -> PaletteDef:
        for p in self.palettes:
            if p.key == key:
                return p
        raise ConfigError(f"palette_key {key!r} is not in style.yaml; available: {[p.key for p in self.palettes]}")

    def style_text(self, palette: PaletteDef) -> str:
        """prompt_suffix with the palette filled in, whitespace collapsed — the common tail of every gems prompt."""
        return " ".join(self.prompt_suffix.format(palette_hex=", ".join(palette.colors)).split())
```

In `class StyleConfig` add the field and two methods:

```python
    default_formats: list[str] = Field(min_length=1)
    styles: dict[str, GemsStyleCfg] = {}
```

```python
    def known_styles(self) -> list[str]:
        """style_keys valid for a script: the base style + the keys in `styles`."""
        return [self.style_key, *self.styles]

    def gems(self, key: str) -> GemsStyleCfg:
        if key not in self.styles:
            raise ConfigError(f"style_key {key!r} is not in style.yaml `styles`; available: {self.known_styles()}")
        return self.styles[key]
```

`ImagesModels` and `ImagesSizes` gain the field `asset: str`.

Check that `_check_hex` (line ~47) returns an uppercase string and raises `ValueError` — if it raises `ConfigError` the validator still runs but with a different message; leave the function as it is.

- [ ] **Step 6: `Scene.visual_prompt`** — in `storyforge/ingest/script_parser.py`, add to `class Scene` right after `char_ids`:

```python
    @property
    def visual_prompt(self) -> str:
        """Visual description for G1/VLM: `image_prompt` (textbook) or `background` (gems-cutout)."""
        return self.image_prompt.strip() or (self.background or "").strip()
```

- [ ] **Step 7: The pipeline accepts multiple styles** — in `storyforge/produce/pipeline.py` replace:

```python
    if script.style_key != base_style.style_key:
        raise ConfigError(f"style_key {script.style_key!r} differs from style.yaml ({base_style.style_key!r})")
```

with:

```python
    if script.style_key not in base_style.known_styles():
        raise ConfigError(f"style_key {script.style_key!r} is not in style.yaml; available: {base_style.known_styles()}")
    gems = base_style.gems(script.style_key) if script.style_key in base_style.styles else None
    palette = gems.palette(script.palette_key) if gems else None  # ConfigError if missing/unknown
```

(`gems`/`palette` are used in Task 8; for now only to check early, before the work dir and every paid step.)

- [ ] **Step 8: Run the tests**

Run: `python -m pytest tests/test_produce_pure.py tests/test_script_parser.py tests/test_images_g1.py tests/test_render_e2e.py -v`
Expected: all PASS; 0 skipped.

- [ ] **Step 9: ruff + commit**

```bash
ruff check storyforge/ tests/ scripts/
git add config/style.yaml config/images.yaml storyforge/core/config.py storyforge/ingest/script_parser.py storyforge/produce/pipeline.py tests/test_produce_pure.py tests/test_script_parser.py
git commit -F .superpowers/sdd/task-1-commit.txt   # "style.yaml: styles.gems-cutout block — palette, per-asset prompts, keying/check thresholds; pipeline accepts several styles"
```

---

### Task 2: `animate/keying.py` — magenta → alpha, alpha statistics

**Files:**
- Create: `storyforge/animate/keying.py`
- Test: `tests/test_keying.py`

**Interfaces:**
- Consumes: `KeyingCfg`.
- Produces: `key_color(img: Image.Image, cfg: KeyingCfg) -> Image.Image` (RGBA, same size); `AlphaStats(coverage: float, bbox: tuple[int,int,int,int] | None, touches_edge: bool)` (frozen dataclass; bbox `(x0, y0, x1, y1)` half-open); `alpha_stats(rgba: Image.Image, edge_margin_px: int) -> AlphaStats`; `hflip_anchor(x: float) -> float` (= `1 - x`).

- [ ] **Step 1: Failing test** — create `tests/test_keying.py`:

```python
"""Keying on synthetic images: a colour block on a magenta background."""

from PIL import Image, ImageDraw

from storyforge.animate import keying
from storyforge.core.config import KeyingCfg

MAGENTA = (255, 0, 255)


def blob_on_magenta(size=(200, 300), box=(50, 60, 150, 260), color=(120, 80, 40)):
    img = Image.new("RGB", size, MAGENTA)
    ImageDraw.Draw(img).rectangle(box, fill=color, outline=(30, 20, 10), width=3)
    return img


def test_key_color_makes_magenta_transparent_and_keeps_blob():
    rgba = keying.key_color(blob_on_magenta(), KeyingCfg(erode_px=0, feather_px=0))
    assert rgba.mode == "RGBA" and rgba.size == (200, 300)
    a = rgba.getchannel("A")
    assert a.getpixel((5, 5)) == 0                # magenta background → transparent
    assert a.getpixel((100, 160)) == 255          # block body → opaque
    assert rgba.getpixel((100, 160))[:3] == (120, 80, 40)


def test_key_color_tolerates_near_magenta_but_not_indigo_character():
    img = Image.new("RGB", (40, 40), (240, 20, 235))   # slightly off magenta (JPEG compression)
    ImageDraw.Draw(img).rectangle([10, 10, 30, 30], fill=(80, 40, 160))  # indigo (hue 260°) = character, outside the ±25° band
    a = keying.key_color(img, KeyingCfg(erode_px=0, feather_px=0)).getchannel("A")
    assert a.getpixel((2, 2)) == 0
    assert a.getpixel((20, 20)) == 255


def test_erode_and_feather_shrink_then_soften_edge():
    hard = keying.key_color(blob_on_magenta(), KeyingCfg(erode_px=0, feather_px=0)).getchannel("A")
    soft = keying.key_color(blob_on_magenta(), KeyingCfg(erode_px=1, feather_px=1)).getchannel("A")
    # left edge of the block at x=50: a 1 px erode fades column x=50; feather gives intermediate values
    assert hard.getpixel((50, 160)) == 255
    assert 0 < soft.getpixel((51, 160)) < 255
    assert soft.getpixel((100, 160)) == 255


def test_alpha_stats_coverage_bbox_and_edge():
    rgba = keying.key_color(blob_on_magenta(), KeyingCfg(erode_px=0, feather_px=0))
    st = keying.alpha_stats(rgba, edge_margin_px=4)
    assert abs(st.coverage - (101 * 201) / (200 * 300)) < 0.01
    assert st.bbox == (50, 60, 151, 261)
    assert st.touches_edge is False
    edge = keying.key_color(blob_on_magenta(box=(0, 60, 150, 260)), KeyingCfg(erode_px=0, feather_px=0))
    assert keying.alpha_stats(edge, edge_margin_px=4).touches_edge is True
    empty = keying.key_color(Image.new("RGB", (20, 20), MAGENTA), KeyingCfg())
    st0 = keying.alpha_stats(empty, 2)
    assert st0.coverage == 0 and st0.bbox is None and st0.touches_edge is False


def test_hflip_anchor():
    assert keying.hflip_anchor(0.3) == 0.7
```

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_keying.py -v`
Expected: FAIL `ModuleNotFoundError: storyforge.animate.keying`.

- [ ] **Step 3: Create `storyforge/animate/keying.py`**

```python
"""Magenta colour key → alpha for poses and mouth sprites (gems-cutout spec section 4).

HSV thresholds around magenta (hue 300°) instead of comparing RGB: the images Gemini returns are lightly compressed so
magenta is no longer exactly #FF00FF. After thresholding: erode 1 px (drop the smeared magenta fringe) then feather
1 px (soft edge when overlaying). No despill — the style's dark outline covers it.

"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

from storyforge.core.config import KeyingCfg


@dataclass(frozen=True)
class AlphaStats:
    coverage: float  # fraction of opaque pixels (alpha > 127) over the whole frame
    bbox: tuple[int, int, int, int] | None  # (x0, y0, x1, y1) half-open; None if there is no opaque pixel
    touches_edge: bool  # bbox intrudes into the edge_margin_px margin


def key_color(img: Image.Image, cfg: KeyingCfg) -> Image.Image:
    """Returns RGBA: pixels in the magenta band → alpha 0, the rest 255; then erode, feather."""
    rgb = img.convert("RGB")
    hsv = np.asarray(rgb.convert("HSV")).astype(np.int16)  # PIL: H, S, V are all 0..255
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    center = round(cfg.hue_center_deg * 255 / 360)
    tol = cfg.hue_tol_deg * 255 / 360
    dh = np.abs(h - center)
    dh = np.minimum(dh, 255 - dh)  # circular hue
    background = (dh <= tol) & (s >= cfg.sat_min * 255) & (v >= cfg.val_min * 255)
    alpha = Image.fromarray(np.where(background, 0, 255).astype(np.uint8), "L")
    if cfg.erode_px:
        alpha = alpha.filter(ImageFilter.MinFilter(2 * cfg.erode_px + 1))
    if cfg.feather_px:
        alpha = alpha.filter(ImageFilter.GaussianBlur(cfg.feather_px))
    out = rgb.copy()
    out.putalpha(alpha)
    return out


def alpha_stats(rgba: Image.Image, edge_margin_px: int) -> AlphaStats:
    a = np.asarray(rgba.getchannel("A")) > 127
    coverage = float(a.mean()) if a.size else 0.0
    ys, xs = np.nonzero(a)
    if len(xs) == 0:
        return AlphaStats(0.0, None, False)
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    w, h = rgba.size
    m = edge_margin_px
    touches = x0 < m or y0 < m or x1 > w - m or y1 > h - m
    return AlphaStats(coverage, (x0, y0, x1, y1), touches)


def hflip_anchor(x: float) -> float:
    """Mouth anchor when a pose is mirrored (placed on the right of the frame): x → 1 − x."""
    return 1.0 - x
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_keying.py -v`
Expected: 5 tests PASS. If `test_erode_and_feather_shrink_then_soften_edge` fails at value (51,160): print `soft.getpixel` around x=49..53 and adjust the test coordinates to the correct edge pixel after erode 1 + blur 1 (expected: column 50 near 0, columns 51–52 intermediate, column 53 onwards 255) — do not change the algorithm.

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/animate/keying.py tests/test_keying.py
git commit -F .superpowers/sdd/task-2-commit.txt   # "animate/keying: magenta → alpha (HSV, erode, feather), alpha statistics"
```

---

### Task 3: `animate/asset_check.py` — local asset checks (no model)

**Files:**
- Create: `storyforge/animate/asset_check.py`
- Test: `tests/test_asset_check.py`

**Interfaces:**
- Consumes: `keying.alpha_stats`, `AssetCheckCfg`, `gate_image.count_dominant_colors(path, quantize_colors, min_fraction=..., merge_distance=...)`.
- Produces: `local_std(img, block_px) -> float`; `check_background(path: Path, cfg: AssetCheckCfg) -> list[str]` (list of reasons, empty = pass); `check_pose(raw_path: Path, rgba_path: Path, cfg) -> list[str]`; `split_grid(img, rows=2, cols=3) -> list[Image.Image]` (order left→right, top→bottom); `check_mouth_cells(cells: list[Image.Image], cfg) -> list[str]` (cells are keyed RGBA); `MOUTH_KEYS = ("A","B","C","D","E","F")`.

- [ ] **Step 1: Failing test** — create `tests/test_asset_check.py`:

```python
"""gems-cutout asset checks on synthetic images — no model, deterministic."""

import numpy as np
from PIL import Image, ImageDraw

from storyforge.animate import asset_check, keying
from storyforge.core.config import KeyingCfg, load_style

CFG = load_style().gems("gems-cutout").asset_check
KEY = KeyingCfg(erode_px=0, feather_px=0)
MAGENTA = (255, 0, 255)


def textured(size=(256, 256), seed=1, amp=30):
    rng = np.random.default_rng(seed)
    base = np.full((size[1], size[0], 3), (200, 150, 80), dtype=np.int16)
    noise = rng.integers(-amp, amp + 1, size=(size[1], size[0], 1))
    return Image.fromarray(np.clip(base + noise, 0, 255).astype(np.uint8), "RGB")


def test_local_std_flat_is_zero_and_texture_is_high():
    flat = Image.new("RGB", (256, 256), (200, 150, 80))
    assert asset_check.local_std(flat, 32) == 0
    assert asset_check.local_std(textured(), 32) > CFG.bg_min_local_std


def test_check_background_flat_fails_textured_passes(tmp_path):
    p = tmp_path / "bg.png"
    Image.new("RGB", (256, 256), (200, 150, 80)).save(p)
    assert asset_check.check_background(p, CFG) == [f"flat background: local_std 0.00 < {CFG.bg_min_local_std}"]
    textured().save(p)
    assert asset_check.check_background(p, CFG) == []


def pose_pair(tmp_path, box=(60, 40, 196, 236), color=(120, 80, 40)):
    raw = Image.new("RGB", (256, 256), MAGENTA)
    ImageDraw.Draw(raw).rectangle(box, fill=color, outline=(30, 20, 10), width=3)
    rp, kp = tmp_path / "standing.raw.png", tmp_path / "standing.png"
    raw.save(rp)
    keying.key_color(raw, KEY).save(kp)
    return rp, kp


def test_check_pose_good_passes(tmp_path):
    rp, kp = pose_pair(tmp_path)
    assert asset_check.check_pose(rp, kp, CFG) == []


def test_check_pose_too_small_touching_edge_and_too_many_colors(tmp_path):
    rp, kp = pose_pair(tmp_path, box=(120, 120, 140, 140))
    assert any("alpha" in r for r in asset_check.check_pose(rp, kp, CFG))
    rp, kp = pose_pair(tmp_path, box=(0, 40, 196, 236))
    assert any("touches" in r for r in asset_check.check_pose(rp, kp, CFG))
    import colorsys

    raw = Image.new("RGB", (256, 256), MAGENTA)
    d = ImageDraw.Draw(raw)
    for i in range(14):  # 14 colour bands ~26° of hue apart (RGB distance > 40) + magenta = 15 > 12 + 1
        r, g, b = (int(v * 255) for v in colorsys.hsv_to_rgb(i / 14, 1.0, 0.9))
        d.rectangle([60 + i * 9, 40, 68 + i * 9, 236], fill=(r, g, b))
    rp2, kp2 = tmp_path / "many.raw.png", tmp_path / "many.png"
    raw.save(rp2)
    keying.key_color(raw, KEY).save(kp2)
    assert any("colors" in r for r in asset_check.check_pose(rp2, kp2, CFG))


def mouth_grid(missing=()):
    img = Image.new("RGB", (300, 200), MAGENTA)
    d = ImageDraw.Draw(img)
    for i in range(6):
        if i in missing:
            continue
        cx, cy = 50 + (i % 3) * 100, 50 + (i // 3) * 100
        d.ellipse([cx - 25, cy - 10, cx + 25, cy + 10], fill=(60, 20, 20))
    return img


def test_split_grid_order_and_mouth_check():
    cells = asset_check.split_grid(mouth_grid(), 2, 3)
    assert len(cells) == 6 and all(c.size == (100, 100) for c in cells)
    keyed = [keying.key_color(c, KEY) for c in cells]
    assert asset_check.check_mouth_cells(keyed, CFG) == []
    keyed = [keying.key_color(c, KEY) for c in asset_check.split_grid(mouth_grid(missing=(4,)), 2, 3)]
    assert asset_check.check_mouth_cells(keyed, CFG) == ["mouth cell E has no strokes (alpha 0.0%)"]
```

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_asset_check.py -v`
Expected: FAIL `ModuleNotFoundError: storyforge.animate.asset_check`.

- [ ] **Step 3: Create `storyforge/animate/asset_check.py`**

```python
"""G1 asset tier for gems-cutout — local checks, deterministic, no model (spec section 6).

Each function returns a list of failure reasons (empty = pass) for gate_assets to record in screenings and feed into
the regeneration note. Thresholds come from `style.yaml styles.gems-cutout.asset_check`.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from storyforge.animate.keying import alpha_stats
from storyforge.comply.gate_image import count_dominant_colors
from storyforge.core.config import AssetCheckCfg

MOUTH_KEYS = ("A", "B", "C", "D", "E", "F")
QUANTIZE_COLORS = 16
MERGE_DISTANCE = 40.0


def local_std(img: Image.Image, block_px: int) -> float:
    """Mean grey standard deviation within each block_px × block_px cell (the remainder at the edges is dropped).
    A grainy gouache background → a few units; a flat or very smooth gradient background → ≈ 0."""
    g = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = g.shape
    bh, bw = h // block_px, w // block_px
    if bh == 0 or bw == 0:
        return float(g.std())
    blocks = g[: bh * block_px, : bw * block_px].reshape(bh, block_px, bw, block_px)
    return float(blocks.std(axis=(1, 3)).mean())


def check_background(path: Path, cfg: AssetCheckCfg) -> list[str]:
    std = local_std(Image.open(path), cfg.bg_block_px)
    if std < cfg.bg_min_local_std:
        return [f"flat background: local_std {std:.2f} < {cfg.bg_min_local_std}"]
    return []


def check_pose(raw_path: Path, rgba_path: Path, cfg: AssetCheckCfg) -> list[str]:
    """raw = Gemini image on magenta (for counting colours); rgba = keyed (for measuring alpha/bbox)."""
    reasons: list[str] = []
    st = alpha_stats(Image.open(rgba_path).convert("RGBA"), cfg.pose_edge_margin_px)
    if not cfg.pose_alpha_min <= st.coverage <= cfg.pose_alpha_max:
        reasons.append(f"alpha covers {st.coverage:.0%}, outside [{cfg.pose_alpha_min:.0%}, {cfg.pose_alpha_max:.0%}]")
    if st.touches_edge:
        reasons.append(f"character touches the frame edge (bbox {st.bbox}, margin {cfg.pose_edge_margin_px}px)")
    n = count_dominant_colors(raw_path, QUANTIZE_COLORS, merge_distance=MERGE_DISTANCE)
    if n > cfg.pose_max_colors + 1:  # +1: magenta
        reasons.append(f"{n - 1} colors > {cfg.pose_max_colors} — has gradient/shading")
    return reasons


def split_grid(img: Image.Image, rows: int = 2, cols: int = 3) -> list[Image.Image]:
    w, h = img.size
    cw, ch = w // cols, h // rows
    return [img.crop((c * cw, r * ch, (c + 1) * cw, (r + 1) * ch)) for r in range(rows) for c in range(cols)]


def check_mouth_cells(cells: list[Image.Image], cfg: AssetCheckCfg) -> list[str]:
    reasons: list[str] = []
    for key, cell in zip(MOUTH_KEYS, cells):
        cov = alpha_stats(cell.convert("RGBA"), 0).coverage
        if cov < cfg.mouth_min_ink_fraction:
            reasons.append(f"mouth cell {key} has no strokes (alpha {cov:.1%})")
        elif cov > cfg.mouth_max_ink_fraction:
            reasons.append(f"mouth cell {key} is too full (alpha {cov:.1%}) — may have drawn the whole face")
    return reasons
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_asset_check.py tests/test_keying.py -v`
Expected: PASS. If the "colour" part of `test_check_pose_too_small_touching_edge_and_too_many_colors` fails: print `count_dominant_colors(raw, 16, merge_distance=40)` — 14 hue bands 26° apart at S=1, V=0.9 are > 40 RGB apart so it must come to 15; if median-cut with 16 bins merges some, reduce to 13 bands 10 px wide (still > 13).

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/animate/asset_check.py tests/test_asset_check.py
git commit -F .superpowers/sdd/task-3-commit.txt   # "animate/asset_check: background texture, pose alpha coverage/bbox/color count, mouth cells — G1 asset tier"
```

---

### Task 4: Stub gems — `FakeGemsGen`, `StubVision`

**Files:**
- Modify: `storyforge/produce/stubs.py`
- Test: `tests/test_produce_pure.py`

**Interfaces:**
- Consumes: `ImageGen` protocol, `GenRequest`, `LLM` protocol (`generate_json(prompt, schema, temperature, images) -> (dict, str)`), `keying.key_color/alpha_stats`, `PaletteDef`, `KeyingCfg`.
- Produces: prompt prefix constants `BG_PREFIX = "Scene background"`, `POSE_PREFIX = "Character pose"`, `MOUTH_PREFIX = "Mouth shape grid"`, `SHEET_PREFIX = "Character sheet"` (placed in `stubs.py` in this task, Task 5 imports them back from here — one source); `FakeGemsGen(palette: PaletteDef, key_color="#FF00FF", flat_bg_for: set[int] = frozenset(), block_if=None)` with `.calls: list[GenRequest]`; `StubVision(keying: KeyingCfg)` with `.model = "stub-vision"`, `.calls`.

- [ ] **Step 1: Failing test** — add to `tests/test_produce_pure.py`:

```python
def test_fake_gems_gen_draws_each_asset_kind(tmp_path):
    from storyforge.animate import asset_check, keying
    from storyforge.core.config import KeyingCfg, load_style
    from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
    from storyforge.produce.stubs import BG_PREFIX, MOUTH_PREFIX, POSE_PREFIX, FakeGemsGen

    g = load_style().gems("gems-cutout")
    gen = FakeGemsGen(g.palette("warm-ochre"))
    bg = png_bytes_to_file(gen.generate(GenRequest("m", f"{BG_PREFIX} 2: forest", (), "9:16", "1K")), tmp_path / "bg.png")
    assert Image.open(bg).size == (1080, 1920)
    assert asset_check.check_background(bg, g.asset_check) == []

    raw = png_bytes_to_file(gen.generate(GenRequest("m", f"{POSE_PREFIX} co-be standing", (), "1:1", "1K")), tmp_path / "p.raw.png")
    rgba = keying.key_color(Image.open(raw), KeyingCfg())
    rgba.save(tmp_path / "p.png")
    assert asset_check.check_pose(raw, tmp_path / "p.png", g.asset_check) == []

    grid = png_bytes_to_file(gen.generate(GenRequest("m", f"{MOUTH_PREFIX} co-be", (), "1:1", "1K")), tmp_path / "m.png")
    cells = [keying.key_color(c, KeyingCfg()) for c in asset_check.split_grid(Image.open(grid))]
    assert asset_check.check_mouth_cells(cells, g.asset_check) == []
    assert len(gen.calls) == 3


def test_fake_gems_gen_flat_background_for_selected_scene(tmp_path):
    from storyforge.animate import asset_check
    from storyforge.core.config import load_style
    from storyforge.produce.imagegen import GenRequest, png_bytes_to_file
    from storyforge.produce.stubs import BG_PREFIX, FakeGemsGen

    g = load_style().gems("gems-cutout")
    gen = FakeGemsGen(g.palette("warm-ochre"), flat_bg_for={2})
    p = png_bytes_to_file(gen.generate(GenRequest("m", f"{BG_PREFIX} 2: forest", (), "9:16", "1K")), tmp_path / "bg.png")
    assert asset_check.check_background(p, g.asset_check) != []
    p = png_bytes_to_file(gen.generate(GenRequest("m", f"{BG_PREFIX} 2: forest. Note: previous version was flat", (), "9:16", "1K")), tmp_path / "bg2.png")
    assert asset_check.check_background(p, g.asset_check) == []  # has a regeneration note → draws with grain


def test_stub_vision_anchors_top_of_blob(tmp_path):
    from storyforge.core.config import KeyingCfg
    from storyforge.produce.stubs import StubVision

    raw = Image.new("RGB", (200, 400), (255, 0, 255))
    ImageDraw.Draw(raw).rectangle([50, 100, 150, 380], fill=(120, 80, 40))
    raw.save(tmp_path / "raw.png")
    data, ver = StubVision(KeyingCfg(erode_px=0, feather_px=0)).generate_json("anchor", {}, 0.0, (tmp_path / "raw.png",))
    assert ver == "stub-vision"
    cx, cy = data["mouth_center"]
    assert abs(cx - 0.5) < 0.01 and abs(cy - (100 + 0.18 * 280) / 400) < 0.01
    assert abs(data["mouth_width"] - 0.25 * 100 / 200) < 0.01
```

Add `from PIL import Image, ImageDraw` at the top of the test file if not already there.

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_produce_pure.py -k "fake_gems or stub_vision" -v`
Expected: FAIL `ImportError: FakeGemsGen`.

- [ ] **Step 3: Add to `storyforge/produce/stubs.py`**

Extra imports at the top of the file:

```python
import io

import numpy as np

from storyforge.animate import keying
from storyforge.core.config import ROOT, KeyingCfg, PaletteDef, StyleConfig, VoiceConfig
from storyforge.produce.imagegen import GenRequest
```

(merge with the existing `ROOT, StyleConfig, VoiceConfig` import line.) Append to the file:

```python
# ---------------------------------------------------------------- gems-cutout

# Prompt prefix per asset type — gems_assets builds prompts that start with these strings,
# FakeGemsGen looks at the prefix to know what to draw. One source for both sides.
BG_PREFIX = "Scene background"
POSE_PREFIX = "Character pose"
MOUTH_PREFIX = "Mouth shape grid"
SHEET_PREFIX = "Character sheet"

_ASPECT = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1024, 1024)}


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _hex_list(palette: PaletteDef) -> list[tuple[int, int, int]]:
    return [_rgb(c) for c in palette.colors]


class FakeGemsGen:
    """Fake images for gems-cutout, no API calls. Looks at the prompt prefix:
    background → grainy gouache noise in the palette colours; pose → torso + head block on magenta;
    mouth grid → 2×3 ellipse cells on magenta; sheet → block on a beige background.
    `flat_bg_for` = scene idx that will return a FLAT background (to make G1 fail in tests) unless the prompt has "Note:"
    (regeneration note) — simulates a successful regeneration."""

    def __init__(self, palette: PaletteDef, key_color: str = "#FF00FF", flat_bg_for: set[int] = frozenset(), block_if=None):
        self.colors = _hex_list(palette)
        self.key = _rgb(key_color)
        self.flat_bg_for = set(flat_bg_for)
        self.block_if = block_if
        self.calls: list[GenRequest] = []

    def generate(self, req: GenRequest) -> bytes:
        from storyforge.produce.imagegen import SafetyBlocked

        self.calls.append(req)
        if self.block_if and self.block_if(req.prompt):
            raise SafetyBlocked("fake block")
        w, h = _ASPECT.get(req.aspect_ratio, (1024, 1024))
        p = req.prompt
        if p.startswith(BG_PREFIX):
            idx = int(p[len(BG_PREFIX):].split(":")[0].strip() or 0)
            flat = idx in self.flat_bg_for and "Note:" not in p
            return _png(self._background(w, h, idx, flat))
        if p.startswith(POSE_PREFIX):
            return _png(self._pose(w, h, p))
        if p.startswith(MOUTH_PREFIX):
            return _png(self._mouth_grid(w, h))
        return _png(self._sheet(w, h))

    def _background(self, w: int, h: int, idx: int, flat: bool) -> Image.Image:
        sky, ground = self.colors[2 % len(self.colors)], self.colors[0]
        img = Image.new("RGB", (w, h), sky)
        ImageDraw.Draw(img).rectangle([0, int(h * 0.55), w, h], fill=ground)
        if flat:
            return img
        rng = np.random.default_rng(idx)
        arr = np.asarray(img).astype(np.int16)
        noise = rng.integers(-28, 29, size=(h, w, 1))
        return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8), "RGB")

    def _pose(self, w: int, h: int, prompt: str) -> Image.Image:
        img = Image.new("RGB", (w, h), self.key)
        d = ImageDraw.Draw(img)
        body, outline = self.colors[1], self.colors[3 % len(self.colors)]
        # torso ~ 40% wide × 55% tall, round head above: alpha coverage ≈ 25–30%
        x0, x1 = int(w * 0.30), int(w * 0.70)
        d.rectangle([x0, int(h * 0.38), x1, int(h * 0.92)], fill=body, outline=outline, width=6)
        r = int(w * 0.13)
        d.ellipse([w // 2 - r, int(h * 0.12), w // 2 + r, int(h * 0.12) + 2 * r], fill=body, outline=outline, width=6)
        return img

    def _mouth_grid(self, w: int, h: int) -> Image.Image:
        img = Image.new("RGB", (w, h), self.key)
        d = ImageDraw.Draw(img)
        cw, ch = w // 3, h // 2
        ink = self.colors[3 % len(self.colors)]
        for i in range(6):
            cx, cy = (i % 3) * cw + cw // 2, (i // 3) * ch + ch // 2
            ry = int(ch * (0.04 + 0.05 * i))
            d.ellipse([cx - cw // 4, cy - ry, cx + cw // 4, cy + ry], fill=ink)
        return img

    def _sheet(self, w: int, h: int) -> Image.Image:
        img = Image.new("RGB", (w, h), (232, 214, 168))
        ImageDraw.Draw(img).rectangle([w // 3, h // 4, 2 * w // 3, 3 * h // 4], fill=self.colors[1], outline=self.colors[3 % len(self.colors)], width=8)
        return img


class StubVision:
    """Fake Gemini vision for the mouth anchor: centre x = middle of the bbox, y = 18% below the top of the bbox (head),
    mouth width = 25% of the bbox width. Enough for compose (stage 3) to place the sprite correctly."""

    model = "stub-vision"

    def __init__(self, keying_cfg: KeyingCfg):
        self.keying_cfg = keying_cfg
        self.calls: list[str] = []

    def generate_json(self, prompt: str, schema: dict, temperature: float, images: tuple[Path, ...] = ()) -> tuple[dict, str]:
        self.calls.append(prompt)
        img = Image.open(images[0])
        st = keying.alpha_stats(keying.key_color(img, self.keying_cfg), 0)
        if st.bbox is None:
            return {"mouth_center": [0.5, 0.2], "mouth_width": 0.1}, self.model
        x0, y0, x1, y1 = st.bbox
        w, h = img.size
        return {
            "mouth_center": [((x0 + x1) / 2) / w, (y0 + 0.18 * (y1 - y0)) / h],
            "mouth_width": 0.25 * (x1 - x0) / w,
        }, self.model
```

Add `from pathlib import Path` if it is not at the top of the file (it already is).

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_produce_pure.py -v`
Expected: PASS. If `check_pose` on the fake image fails the alpha threshold: recompute — torso 0.40×0.54 = 0.216 + head π·0.13² ≈ 0.053 → ≈ 0.27, within [0.15; 0.70]; if it still fails, print `alpha_stats` and adjust the block proportions in `_pose`, do not loosen the yaml threshold.

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/produce/stubs.py tests/test_produce_pure.py
git commit -F .superpowers/sdd/task-4-commit.txt   # "stubs: FakeGemsGen (fake background/pose/mouth/sheet), StubVision anchors the mouth"
```

---

### Task 5: `produce/gems_assets.py` — backgrounds per format, gems sheets

**Files:**
- Create: `storyforge/produce/gems_assets.py`
- Modify: `storyforge/produce/chars.py:46-51` (`sheet_prompt`), `:54-99` (`build_sheets`)
- Modify: `storyforge/produce/images.py:143-165` (`queue_for_human`)
- Test: `tests/test_gems_assets.py`

**Interfaces:**
- Consumes: `GemsStyleCfg`, `PaletteDef`, `ImagesConfig`, `StyleConfig` (already `for_format`), `ImageGen`, `SafetyBlocked`, `png_bytes_to_file`, `CharSheet`, the prefixes from `stubs`.
- Produces: `Background(idx, path, prompt, attempts, ladder_step)` (dataclass); `background_prompt(scene, gems, palette, ladder="", note="") -> str` (starts with `BG_PREFIX + f" {scene.idx}: "`); `generate_background(scene, story_id, gems, palette, style, cfg, gen, scenes_root, *, force=False, note="") -> Background | None`; `build_backgrounds(script, gems, palette, style, cfg, gen, scenes_root, human_queue_dir) -> list[Background]` (raises `ImagesNeedHuman` if the ladder is exhausted); `chars.build_sheets(tale, chars, spot_hex, style, cfg, gen, *, suffix: str | None = None, subdir: str = "")`; `chars.sheet_prompt(desc, view_prompt, style, spot_hex, suffix=None)`; `images.queue_for_human(script, scenes, dir, reason, *, prompts=None, assets=None)`.
- Paths: backgrounds `scenes_root/<story_id>/<fmt>/bg_<idx:02d>.png` + `manifest.json` (key `bg_<idx>`); gems sheets `chars_root/<slug>/gems/<char>-<view>.png`.

- [ ] **Step 1: Failing test** — create `tests/test_gems_assets.py`:

```python
"""gems_assets with FakeGemsGen — cache, escalation ladder, human queue, gems sheets in a separate directory."""

import json

import pytest
from PIL import Image

from storyforge.core.config import load_images, load_style, load_tale
from storyforge.ingest.script_parser import load_script
from storyforge.produce import chars, gems_assets, images
from storyforge.produce.stubs import BG_PREFIX, SHEET_PREFIX, FakeGemsGen

ROOT_FIX = "tests/fixtures/gems-script.json"


@pytest.fixture
def env(tmp_path):
    style = load_style()
    gems = style.gems("gems-cutout")
    script = load_script(__import__("pathlib").Path(ROOT_FIX))
    return dict(
        style=style.for_format("vertical"), gems=gems, palette=gems.palette(script.palette_key),
        script=script, cfg=load_images(), tale=load_tale(script.slug),
        scenes_root=tmp_path / "scenes", chars_root=tmp_path / "chars", q=tmp_path / "q",
    )


def test_background_prompt_has_prefix_palette_and_no_people(env):
    p = gems_assets.background_prompt(env["script"].scenes[0], env["gems"], env["palette"])
    assert p.startswith(f"{BG_PREFIX} 1: ")
    assert env["palette"].colors[0] in p and "NO people" in p and "{" not in p


def test_backgrounds_generated_once_per_format_then_cached(env):
    gen = FakeGemsGen(env["palette"])
    bgs = gems_assets.build_backgrounds(env["script"], env["gems"], env["palette"], env["style"], env["cfg"], gen, env["scenes_root"], env["q"])
    assert [b.idx for b in bgs] == [1, 2, 3]
    assert bgs[0].path == env["scenes_root"] / env["script"].story_id / "vertical" / "bg_01.png"
    assert Image.open(bgs[0].path).size == (1080, 1920)
    m = json.loads((bgs[0].path.parent / "manifest.json").read_text(encoding="utf-8"))
    assert m["bg_1"]["ladder_step"] == 0 and m["bg_1"]["model"] == env["cfg"].models.asset
    n = len(gen.calls)
    gems_assets.build_backgrounds(env["script"], env["gems"], env["palette"], env["style"], env["cfg"], gen, env["scenes_root"], env["q"])
    assert len(gen.calls) == n  # cache
    horiz = load_style().for_format("horizontal")
    gems_assets.build_backgrounds(env["script"], env["gems"], env["palette"], horiz, env["cfg"], gen, env["scenes_root"], env["q"])
    assert len(gen.calls) == n + 3 and gen.calls[-1].aspect_ratio == "16:9"


def test_background_force_regenerates_with_note(env):
    gen = FakeGemsGen(env["palette"])
    gems_assets.build_backgrounds(env["script"], env["gems"], env["palette"], env["style"], env["cfg"], gen, env["scenes_root"], env["q"])
    bg = gems_assets.generate_background(env["script"].scenes[1], env["script"].story_id, env["gems"], env["palette"], env["style"], env["cfg"], gen, env["scenes_root"], force=True, note="previous version was flat")
    assert bg.attempts == 2 and "Note: previous version was flat" in gen.calls[-1].prompt


def test_background_ladder_exhausted_queues_human(env):
    gen = FakeGemsGen(env["palette"], block_if=lambda p: p.startswith(f"{BG_PREFIX} 2:"))
    with pytest.raises(images.ImagesNeedHuman) as ei:
        gems_assets.build_backgrounds(env["script"], env["gems"], env["palette"], env["style"], env["cfg"], gen, env["scenes_root"], env["q"])
    assert ei.value.scenes == [2]
    q = json.loads(next(env["q"].glob("*-images.json")).read_text(encoding="utf-8"))
    assert q["reason"] == "safety_ladder_exhausted" and "2" in q["image_prompts"]
    assert q["image_prompts"]["2"] == env["script"].scenes[1].background
    assert sum(1 for c in gen.calls if c.prompt.startswith(f"{BG_PREFIX} 2:")) == len(env["cfg"].safety_ladder)


def test_gems_sheets_use_gems_suffix_and_separate_dir(env):
    gen = FakeGemsGen(env["palette"])
    suffix = f"{env['gems'].style_text(env['palette'])} {env['gems'].sheet_suffix}"
    sheets = chars.build_sheets(env["tale"], ["co-be"], "#A6462E", env["style"], env["cfg"], gen, suffix=suffix, subdir="gems", chars_root=env["chars_root"])
    p = sheets["co-be"].paths["front"]
    assert p.parent == env["chars_root"] / "co-be-quang-khan-do" / "gems"
    assert gen.calls[0].prompt.startswith(SHEET_PREFIX) and "gouache" in gen.calls[0].prompt
    assert "two-colour offset print" not in gen.calls[0].prompt
```

The fixture `tests/fixtures/gems-script.json` is created in this step (reused by Task 8):

```json
{
  "story_id": "co-be-quang-khan-do-97",
  "style_key": "gems-cutout",
  "palette_key": "warm-ochre",
  "spot_color": "#A6462E",
  "target_age_tier": "younger",
  "characters": {
    "co-be": {"name_vi": "Cô bé", "name_en": "Little Red", "gender": "female", "age": "child",
              "personality": ["cheerful", "curious"], "look": "girl in a red hood, rough cloth dress, wicker basket"},
    "ba": {"name_vi": "Bà", "name_en": "Grandma", "gender": "female", "age": "elder",
           "personality": ["gentle"], "look": "old woman with silver hair in a bun, brown blouse, beaked headscarf"},
    "soi": {"name_vi": "Sói", "name_en": "Wolf", "gender": "male", "age": "adult",
            "personality": ["sly", "menacing"], "look": "thin grey wolf, old cloak, pricked ears"}
  },
  "scenes": [
    {"idx": 1, "background": "edge of the village in the early morning, bamboo fence, distant thatched roofs",
     "chars": [{"id": "co-be", "pose": "walking", "pos": "left", "depth": "mid", "motion": "enter_left"}],
     "camera": "push_in",
     "vi": "Ngày xưa có một cô bé quàng khăn đỏ. Em rất ngoan.", "en": "Once there was a girl in a red hood. She was kind."},
    {"idx": 2, "background": "forest path, big tree trunks, early sunlight through the leaves",
     "chars": [{"id": "co-be", "pose": "standing", "pos": "left"}, {"id": "soi", "pose": "leaning", "pos": "right", "depth": "near", "motion": "enter_right"}],
     "camera": "hold",
     "lines": [
       {"speaker": "narrator", "vi": "Giữa rừng, sói cất tiếng hỏi:", "en": "In the woods, the wolf asked:"},
       {"speaker": "soi", "vi": "Cháu đi đâu đấy?", "en": "Where are you going?", "emotion": "sly"},
       {"speaker": "co-be", "vi": "Cháu đi thăm bà. Bà đang ốm.", "en": "To visit grandma. She is ill.", "emotion": "happy"}
     ]},
    {"idx": 3, "background": "inside grandma's house, wooden bed, small window, kettle on the stove",
     "chars": [{"id": "ba", "pose": "sitting", "pos": "center", "depth": "mid"}],
     "camera": "pull_out",
     "lines": [{"speaker": "ba", "vi": "Cây rừng nghiêng ngả tựa hồ đang thì thầm.", "en": "The trees sway as if whispering.", "emotion": "neutral"}]}
  ]
}
```

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_gems_assets.py -v`
Expected: FAIL `ModuleNotFoundError: storyforge.produce.gems_assets` (the fixture must load — `load_script` must pass: gems → every scene has a background ✓, has palette_key ✓).

- [ ] **Step 3: Edit `storyforge/produce/images.py` `queue_for_human`**

```python
def queue_for_human(
    script: Script, scenes: list[int], human_queue_dir: Path, reason: str,
    *, prompts: dict[int, str] | None = None, assets: list[str] | None = None,
) -> Path:
    """Human queue for images: `scenes` = idx of failed scenes (background/painting); `assets` = assets
    not tied to a scene ("co-be/standing", "soi/mouth"). `prompts` overrides image_prompt (gems: background)."""
    d = human_queue_dir if human_queue_dir.is_absolute() else ROOT / human_queue_dir
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{script.story_id}-images.json"
    if prompts is None:
        prompts = {s.idx: s.image_prompt for s in script.scenes if s.idx in scenes}
    path.write_text(
        json.dumps(
            {
                "story_id": script.story_id, "reason": reason, "scenes": scenes,
                "assets": assets or [],
                "queued_at": datetime.now(UTC).isoformat(),
                "image_prompts": {str(k): v for k, v in prompts.items()},
            },
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    return path
```

(The `image_prompts` keys become strings — JSON coerces keys to strings anyway, reading behaviour unchanged.)

- [ ] **Step 4: Edit `storyforge/produce/chars.py`**

```python
def sheet_prompt(desc: str, view_prompt: str, style: StyleConfig, spot_hex: str, suffix: str | None = None) -> str:
    """`suffix` overrides the style suffix (gems-cutout); None = textbook (style.prompt_suffix)."""
    tail = suffix if suffix is not None else style_prompt(style, spot_hex)
    return (
        f"Character sheet of a children's fairy tale character: {' '.join(desc.split())}. "
        f"View: {view_prompt}. One single character, empty ivory paper background, no text. "
        f"{tail}"
    )


def build_sheets(
    tale: TaleConfig,
    chars: list[str],
    spot_hex: str,
    style: StyleConfig,
    cfg: ImagesConfig,
    gen: ImageGen,
    *,
    suffix: str | None = None,
    subdir: str = "",
    chars_root: Path | None = None,
) -> dict[str, CharSheet]:
    """`subdir` separates the cache by style (gems → assets/chars/<slug>/gems/); `chars_root`
    overrides the root (stub/test write into work)."""
    out_dir = (chars_root or ROOT / cfg.chars_dir) / tale.slug / subdir
```

The rest of `build_sheets` stays the same, only replace `sheet_prompt(desc, view.prompt, style, spot_hex)` with `sheet_prompt(desc, view.prompt, style, spot_hex, suffix)`.

- [ ] **Step 5: Create `storyforge/produce/gems_assets.py`** (background part; Task 6 adds poses/mouths to the same file)

```python
"""gems-cutout assets (spec section 4): a background per scene × format, an RGBA pose per (character, pose),
six mouth sprites per character, mouth anchor via Gemini vision.

Cache + manifest like images.py/chars.py. Safety-blocked → escalation ladder `images.yaml.safety_ladder`,
ladder exhausted → human queue (D-020). ProviderError propagates (fail closed). Prompts start with
the prefixes in stubs (BG_PREFIX…) so FakeGemsGen knows the type; real prompts ONLY describe technique.

Root directories (`scenes_root`, `chars_root`) are passed in by the pipeline: real = assets/, stub = work/assets/.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from storyforge.core.config import GemsStyleCfg, ImagesConfig, PaletteDef, StyleConfig
from storyforge.ingest.script_parser import Scene, Script
from storyforge.produce.imagegen import GenRequest, ImageGen, SafetyBlocked, png_bytes_to_file
from storyforge.produce.images import ImagesNeedHuman, queue_for_human
from storyforge.produce.stubs import BG_PREFIX

log = logging.getLogger(__name__)


@dataclass
class Background:
    idx: int
    path: Path
    prompt: str
    attempts: int
    ladder_step: int


def _load_manifest(d: Path) -> dict:
    p = d / "manifest.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_manifest(d: Path, m: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def _join(*parts: str) -> str:
    return " ".join(" ".join(p.split()) for p in parts if p and p.strip())


# ---------------------------------------------------------------- backgrounds


def background_prompt(scene: Scene, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{BG_PREFIX} {scene.idx}: {' '.join((scene.background or '').split())}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.background_suffix)


def generate_background(
    scene: Scene, story_id: str, gems: GemsStyleCfg, palette: PaletteDef, style: StyleConfig,
    cfg: ImagesConfig, gen: ImageGen, scenes_root: Path, *, force: bool = False, note: str = "",
) -> Background | None:
    """One background for one scene in the format of `style`. None = escalation ladder exhausted."""
    d = scenes_root / story_id / style.render.format
    path = d / f"bg_{scene.idx:02d}.png"
    manifest = _load_manifest(d)
    key = f"bg_{scene.idx}"
    if path.exists() and not force and key in manifest:
        m = manifest[key]
        return Background(scene.idx, path, m["prompt"], m["attempts"], m["ladder_step"])

    attempts = manifest.get(key, {}).get("attempts", 0) if force else 0
    prompt = ""
    for step, ladder in enumerate(cfg.safety_ladder):
        prompt = background_prompt(scene, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, (), style.render.aspect_ratio, cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("background scene %d blocked (step %d/%d): %s", scene.idx, step + 1, len(cfg.safety_ladder), e)
            continue
        png_bytes_to_file(data, path)
        manifest[key] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note,
            "model": cfg.models.asset, "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return Background(scene.idx, path, prompt, attempts, step)

    manifest[key] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def build_backgrounds(
    script: Script, gems: GemsStyleCfg, palette: PaletteDef, style: StyleConfig,
    cfg: ImagesConfig, gen: ImageGen, scenes_root: Path, human_queue_dir: Path,
) -> list[Background]:
    out: list[Background] = []
    blocked: list[int] = []
    for sc in script.scenes:
        bg = generate_background(sc, script.story_id, gems, palette, style, cfg, gen, scenes_root)
        if bg is None:
            blocked.append(sc.idx)
        else:
            out.append(bg)
    if blocked:
        prompts = {s.idx: s.background or "" for s in script.scenes if s.idx in blocked}
        path = queue_for_human(script, blocked, human_queue_dir, reason="safety_ladder_exhausted", prompts=prompts)
        raise ImagesNeedHuman(path, blocked)
    return out
```

- [ ] **Step 6: Run the tests**

Run: `python -m pytest tests/test_gems_assets.py tests/test_images_g1.py -v`
Expected: PASS (test_images_g1 still passes — `build_sheets` default as before, `queue_for_human` keeps its keys).

- [ ] **Step 7: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/produce/gems_assets.py storyforge/produce/chars.py storyforge/produce/images.py tests/test_gems_assets.py tests/fixtures/gems-script.json
git commit -F .superpowers/sdd/task-5-commit.txt   # "gems_assets: background per scene × format with cache/ladder; gems sheets in their own directory; gems-script fixture"
```

---

### Task 6: `gems_assets.py` — poses (key + mouth anchor) and mouth sets

**Files:**
- Modify: `storyforge/produce/gems_assets.py`
- Test: `tests/test_gems_assets.py`

**Interfaces:**
- Consumes: `keying.key_color`, `asset_check.split_grid`, `asset_check.MOUTH_KEYS`, `LLM` (vision), `CharSheet.refs`, `POSE_PREFIX`, `MOUTH_PREFIX`.
- Produces: `PoseAsset(char, pose, raw_path, path, meta_path, mouth_center: tuple[float, float], mouth_width: float, attempts, ladder_step)`; `MouthSet(char, raw_path, cells: dict[str, Path], attempts, ladder_step)`; `pose_prompt(look, pose, gems, palette, ladder="", note="")`; `mouth_prompt(look, gems, palette, ladder="", note="")`; `MOUTH_ANCHOR_SCHEMA`; `mouth_anchor(vision, raw_path) -> tuple[tuple[float,float], float]`; `generate_pose(char, pose, look, sheet_refs, slug, gems, cfg, gen, vision, chars_root, *, force=False, note="") -> PoseAsset | None`; `generate_mouths(char, look, sheet_refs, slug, gems, cfg, gen, chars_root, *, force=False, note="") -> MouthSet | None`; `needed_poses(script) -> list[tuple[str, str]]` (order of appearance, no duplicates); `character_look(script, tale, char) -> str`; `build_poses(script, tale, sheets, gems, palette, cfg, gen, vision, chars_root, human_queue_dir) -> dict[tuple[str,str], PoseAsset]`; `build_mouths(script, tale, sheets, gems, palette, cfg, gen, chars_root, human_queue_dir) -> dict[str, MouthSet]`.
- Paths: `chars_root/<slug>/<char>/<pose>.raw.png`, `<pose>.png` (RGBA), `<pose>.json`; `chars_root/<slug>/<char>/mouth_grid.raw.png`, `mouth_<A..F>.png`; manifest `chars_root/<slug>/<char>/manifest.json`.

- [ ] **Step 1: Failing test** — add to `tests/test_gems_assets.py`:

```python
from storyforge.comply.llm import FakeLLM
from storyforge.core.config import KeyingCfg
from storyforge.produce.stubs import MOUTH_PREFIX, POSE_PREFIX, StubVision


def test_needed_poses_and_look(env):
    assert gems_assets.needed_poses(env["script"]) == [("co-be", "walking"), ("co-be", "standing"), ("soi", "leaning"), ("ba", "sitting")]
    assert gems_assets.character_look(env["script"], env["tale"], "co-be").startswith("girl")
    sc = env["script"].model_copy(deep=True)
    sc.characters["co-be"].look = None
    assert gems_assets.character_look(sc, env["tale"], "co-be") == env["tale"].sheet_description("co-be")


def test_poses_keyed_anchored_cached(env):
    gen = FakeGemsGen(env["palette"])
    vision = StubVision(env["gems"].keying)
    poses = gems_assets.build_poses(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, vision, env["chars_root"], env["q"])
    p = poses[("co-be", "standing")]
    assert p.path == env["chars_root"] / "co-be-quang-khan-do" / "co-be" / "standing.png"
    assert Image.open(p.path).mode == "RGBA" and p.raw_path.exists()
    meta = json.loads(p.meta_path.read_text(encoding="utf-8"))
    assert meta["mouth_center"] == list(p.mouth_center) and 0 < p.mouth_width < 1
    assert 0.05 < p.mouth_center[1] < 0.5
    assert gen.calls[0].prompt.startswith(POSE_PREFIX) and "facing RIGHT" in gen.calls[0].prompt
    assert gen.calls[0].aspect_ratio == "1:1"
    n, v = len(gen.calls), len(vision.calls)
    gems_assets.build_poses(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, vision, env["chars_root"], env["q"])
    assert (len(gen.calls), len(vision.calls)) == (n, v)


def test_pose_uses_sheet_refs_and_bad_anchor_fails_closed(env):
    from storyforge.comply.models import ProviderError
    from storyforge.produce.chars import CharSheet

    gen = FakeGemsGen(env["palette"])
    sheet = CharSheet("co-be", {"front": env["chars_root"] / "x.png"})
    bad = FakeLLM(lambda p, s, i: {"mouth_center": [1.7, 0.2], "mouth_width": 0.1})
    with pytest.raises(ProviderError, match="mouth anchor"):
        gems_assets.generate_pose("co-be", "standing", "girl", sheet.refs, "co-be-quang-khan-do", env["gems"], env["palette"], env["cfg"], gen, bad, env["chars_root"])
    assert gen.calls[0].refs == sheet.refs


def test_pose_ladder_exhausted_queues_human_with_asset_name(env):
    gen = FakeGemsGen(env["palette"], block_if=lambda p: p.startswith(POSE_PREFIX) and "pricked ears" in p)  # the wolf's look
    with pytest.raises(images.ImagesNeedHuman):
        gems_assets.build_poses(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, StubVision(env["gems"].keying), env["chars_root"], env["q"])
    q = json.loads(next(env["q"].glob("*-images.json")).read_text(encoding="utf-8"))
    assert q["assets"] == ["soi/leaning"] and q["scenes"] == []


def test_mouths_split_into_six_sprites(env):
    gen = FakeGemsGen(env["palette"])
    mouths = gems_assets.build_mouths(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, env["chars_root"], env["q"])
    assert set(mouths) == {"co-be", "ba", "soi"}
    m = mouths["co-be"]
    assert list(m.cells) == ["A", "B", "C", "D", "E", "F"]
    assert m.cells["A"] == env["chars_root"] / "co-be-quang-khan-do" / "co-be" / "mouth_A.png"
    assert Image.open(m.cells["A"]).mode == "RGBA"
    assert gen.calls[0].prompt.startswith(MOUTH_PREFIX)
    n = len(gen.calls)
    gems_assets.build_mouths(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, env["chars_root"], env["q"])
    assert len(gen.calls) == n
```

Drop the `KeyingCfg` import if no test uses it (ruff F401).

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_gems_assets.py -v`
Expected: FAIL (`needed_poses`, `build_poses`, `build_mouths` do not exist).

- [ ] **Step 3: Add to `storyforge/produce/gems_assets.py`**

Extra imports:

```python
from PIL import Image

from storyforge.animate import asset_check, keying
from storyforge.comply.llm import LLM
from storyforge.comply.models import ProviderError
from storyforge.core.config import TaleConfig
from storyforge.produce.chars import CharSheet
from storyforge.produce.stubs import BG_PREFIX, MOUTH_PREFIX, POSE_PREFIX
```

Append to the file:

```python
# ---------------------------------------------------------------- poses


@dataclass
class PoseAsset:
    char: str
    pose: str
    raw_path: Path  # Gemini image on magenta (colour count, regeneration)
    path: Path  # keyed RGBA
    meta_path: Path
    mouth_center: tuple[float, float]  # normalised 0–1 on the pose frame
    mouth_width: float
    attempts: int
    ladder_step: int


@dataclass
class MouthSet:
    char: str
    raw_path: Path
    cells: dict[str, Path]  # "A".."F" → RGBA
    attempts: int
    ladder_step: int


MOUTH_ANCHOR_SCHEMA = {
    "type": "object",
    "properties": {
        "mouth_center": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2},
        "mouth_width": {"type": "number"},
    },
    "required": ["mouth_center", "mouth_width"],
}

MOUTH_ANCHOR_PROMPT = (
    "The image is a cartoon character on a magenta background. Return JSON: mouth_center = [x, y] mouth centre "
    "normalised 0–1 by image width/height (origin top-left); mouth_width = mouth width normalised "
    "by image width. Return numbers only."
)

_POSE_VI = {
    "standing": "standing upright", "walking": "walking", "sitting": "sitting", "pointing": "raising a hand to point forward",
    "surprised": "startled, both hands raised", "leaning": "leaning forward", "lying": "lying down",
}


def needed_poses(script: Script) -> list[tuple[str, str]]:
    """(char, pose) in order of appearance, no duplicates — reused across scenes and episodes."""
    seen: list[tuple[str, str]] = []
    for s in script.scenes:
        for c in s.chars:
            if (c.id, c.pose) not in seen:
                seen.append((c.id, c.pose))
    return seen


def character_look(script: Script, tale: TaleConfig, char: str) -> str:
    """`look` from the script; failing that, the story's character_sheets description."""
    prof = script.characters.get(char)
    if prof is not None and prof.look:
        return prof.look
    return tale.sheet_description(char)


def pose_prompt(look: str, pose: str, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{POSE_PREFIX} {' '.join(look.split())}, pose {_POSE_VI.get(pose, pose)}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.pose_suffix)


def mouth_prompt(look: str, gems: GemsStyleCfg, palette: PaletteDef, ladder: str = "", note: str = "") -> str:
    head = f"{MOUTH_PREFIX} of the character: {' '.join(look.split())}."
    return _join(head, f"{ladder}." if ladder else "", f"Note: {note}." if note else "", gems.style_text(palette), gems.mouth_suffix)


def mouth_anchor(vision: LLM, raw_path: Path) -> tuple[tuple[float, float], float]:
    """One vision call per pose. Values outside 0–1 → ProviderError (fail closed, no guessing)."""
    data, _ver = vision.generate_json(MOUTH_ANCHOR_PROMPT, MOUTH_ANCHOR_SCHEMA, 0.0, (raw_path,))
    try:
        cx, cy = (float(v) for v in data["mouth_center"])
        w = float(data["mouth_width"])
    except (KeyError, TypeError, ValueError) as e:
        raise ProviderError(f"mouth anchor: broken response {data!r}") from e
    if not (0 <= cx <= 1 and 0 <= cy <= 1 and 0 < w <= 1):
        raise ProviderError(f"mouth anchor outside 0–1: center=({cx}, {cy}) width={w} — {raw_path.name}")
    return (cx, cy), w


def _char_dir(chars_root: Path, slug: str, char: str) -> Path:
    d = chars_root / slug / char
    d.mkdir(parents=True, exist_ok=True)
    return d


```

Continue in the same file:

```python
def generate_pose(
    char: str, pose: str, look: str, sheet_refs: tuple[Path, ...], slug: str, gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, vision: LLM, chars_root: Path, *, force: bool = False, note: str = "",
) -> PoseAsset | None:
    """Generate on magenta → key → ask vision for the mouth anchor → write <pose>.png/.json. None = escalation ladder exhausted."""
    d = _char_dir(chars_root, slug, char)
    raw, out, meta = d / f"{pose}.raw.png", d / f"{pose}.png", d / f"{pose}.json"
    manifest = _load_manifest(d)
    key = f"pose_{pose}"
    if out.exists() and meta.exists() and not force and key in manifest:
        m = json.loads(meta.read_text(encoding="utf-8"))
        mm = manifest[key]
        return PoseAsset(char, pose, raw, out, meta, tuple(m["mouth_center"]), m["mouth_width"], mm["attempts"], mm["ladder_step"])

    attempts = manifest.get(key, {}).get("attempts", 0) if force else 0
    prompt = ""
    for step, ladder in enumerate(cfg.safety_ladder):
        prompt = pose_prompt(look, pose, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, sheet_refs, "1:1", cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("pose %s/%s blocked (step %d/%d): %s", char, pose, step + 1, len(cfg.safety_ladder), e)
            continue
        png_bytes_to_file(data, raw)
        keying.key_color(Image.open(raw), gems.keying).save(out, "PNG")
        center, width = mouth_anchor(vision, raw)
        meta.write_text(json.dumps({"mouth_center": list(center), "mouth_width": width, "facing": "right"}, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest[key] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note,
            "refs": [str(p) for p in sheet_refs], "model": cfg.models.asset, "vision": getattr(vision, "model", "?"),
            "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return PoseAsset(char, pose, raw, out, meta, center, width, attempts, step)

    manifest[key] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def generate_mouths(
    char: str, look: str, sheet_refs: tuple[Path, ...], slug: str, gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, chars_root: Path, *, force: bool = False, note: str = "",
) -> MouthSet | None:
    """One 2×3 grid on magenta → cut into 6 cells → key each cell → mouth_<A..F>.png."""
    d = _char_dir(chars_root, slug, char)
    raw = d / "mouth_grid.raw.png"
    cells = {k: d / f"mouth_{k}.png" for k in asset_check.MOUTH_KEYS}
    manifest = _load_manifest(d)
    key = "mouth"
    if all(p.exists() for p in cells.values()) and not force and key in manifest:
        mm = manifest[key]
        return MouthSet(char, raw, cells, mm["attempts"], mm["ladder_step"])

    attempts = manifest.get(key, {}).get("attempts", 0) if force else 0
    prompt = ""
    for step, ladder in enumerate(cfg.safety_ladder):
        prompt = mouth_prompt(look, gems, palette, ladder, note)
        attempts += 1
        try:
            data = gen.generate(GenRequest(cfg.models.asset, prompt, sheet_refs, "1:1", cfg.sizes.asset))
        except SafetyBlocked as e:
            log.warning("mouth grid %s blocked (step %d/%d): %s", char, step + 1, len(cfg.safety_ladder), e)
            continue
        png_bytes_to_file(data, raw)
        for k, cell in zip(asset_check.MOUTH_KEYS, asset_check.split_grid(Image.open(raw))):
            keying.key_color(cell, gems.keying).save(cells[k], "PNG")
        manifest[key] = {
            "prompt": prompt, "attempts": attempts, "ladder_step": step, "note": note,
            "refs": [str(p) for p in sheet_refs], "model": cfg.models.asset, "created_at": datetime.now(UTC).isoformat(),
        }
        _save_manifest(d, manifest)
        return MouthSet(char, raw, cells, attempts, step)

    manifest[key] = {"prompt": prompt, "attempts": attempts, "ladder_step": None, "blocked": True}
    _save_manifest(d, manifest)
    return None


def _refs(sheets: dict[str, CharSheet], char: str) -> tuple[Path, ...]:
    return sheets[char].refs if char in sheets else ()


def build_poses(
    script: Script, tale: TaleConfig, sheets: dict[str, CharSheet], gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, vision: LLM, chars_root: Path, human_queue_dir: Path,
) -> dict[tuple[str, str], PoseAsset]:
    out: dict[tuple[str, str], PoseAsset] = {}
    blocked: list[str] = []
    for char, pose in needed_poses(script):
        p = generate_pose(char, pose, character_look(script, tale, char), _refs(sheets, char), script.slug, gems, palette, cfg, gen, vision, chars_root)
        if p is None:
            blocked.append(f"{char}/{pose}")
        else:
            out[(char, pose)] = p
    if blocked:
        path = queue_for_human(script, [], human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=blocked)
        raise ImagesNeedHuman(path, [])
    return out


def build_mouths(
    script: Script, tale: TaleConfig, sheets: dict[str, CharSheet], gems: GemsStyleCfg, palette: PaletteDef,
    cfg: ImagesConfig, gen: ImageGen, chars_root: Path, human_queue_dir: Path,
) -> dict[str, MouthSet]:
    """Every character present in a scene (even silent ones — stage 3 still needs the closed mouth A)."""
    out: dict[str, MouthSet] = {}
    blocked: list[str] = []
    chars = list(dict.fromkeys(c for c, _ in needed_poses(script)))
    for char in chars:
        m = generate_mouths(char, character_look(script, tale, char), _refs(sheets, char), script.slug, gems, palette, cfg, gen, chars_root)
        if m is None:
            blocked.append(f"{char}/mouth")
        else:
            out[char] = m
    if blocked:
        path = queue_for_human(script, [], human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=blocked)
        raise ImagesNeedHuman(path, [])
    return out
```

`ImagesNeedHuman.__init__` takes `scenes: list[int]`; for assets not tied to a scene pass `[]` — the message "scenes [] exhausted the ladder" is acceptable, the queue path is what people read. If it should be clearer: add the parameter `assets: list[str] = ()` to `ImagesNeedHuman` in `images.py` and put it in the message — do it now (3 lines), the test `test_pose_ladder_exhausted_queues_human_with_asset_name` does not depend on it.

- [ ] **Step 4: Run the tests**

Run: `python -m pytest tests/test_gems_assets.py tests/test_produce_pure.py -v`
Expected: PASS.

- [ ] **Step 5: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/produce/gems_assets.py storyforge/produce/images.py tests/test_gems_assets.py
git commit -F .superpowers/sdd/task-6-commit.txt   # "gems_assets: RGBA poses + mouth anchor (vision), mouth grid → 6 sprites; cache, ladder, queue"
```

---

### Task 7: `comply/gate_assets.py` — G1 asset tier; `gate_image` accepts gems

**Files:**
- Create: `storyforge/comply/gate_assets.py`
- Modify: `storyforge/comply/gate_image.py:136-146` (`ImageGateDeps`), `:179-181` (colour count), `:187-189` (VLM items), `:245-249` (regeneration)
- Test: `tests/test_gate_assets.py`, `tests/test_images_g1.py`

Read `docs/04-CONTENT-RULES.md` and `docs/03-COMPLIANCE.md` first.

**Interfaces:**
- Consumes: `asset_check.*`, `gems_assets.generate_background/generate_pose/generate_mouths` (with `force=True, note=`), `ScreeningLog.write_screening(story_id, gate, LangScreening, texts)`, `Ruleset.ruleset_version`, `images.queue_for_human`.
- Produces: `gate_assets.GATE = "G1"`; `AssetGateDeps(log, rs, cfg: ComplyConfig, gems, palette, images_cfg, gen, vision, style, scenes_root, chars_root)` (dataclass); `AssetGateOutcome(verdict, backgrounds, poses, mouths, attempts, history, human_queue_path=None)` with `.passed`; `screen_assets(bgs, poses, mouths, gems, rs, attempt) -> LangScreening` (lang `"asset"`, `Reason.code` ∈ `asset_bg|asset_pose|asset_mouth`, `scene_idx` = background idx or 0, `rule` = `"co-be/standing"` for character assets); `run(script, tale, sheets, bgs, poses, mouths, deps) -> AssetGateOutcome`; `gate_image.ImageGateDeps.check_colors: bool = True`, `.regenerate: Callable[[Scene, str], SceneImage | None] | None = None`; `gate_image.build_deps(..., check_colors=True, regenerate=None)`.

- [ ] **Step 1: Failing test** — create `tests/test_gate_assets.py`:

```python
"""G1 asset tier: local checks, regeneration with a note, human queue, screenings records."""

import json
from pathlib import Path

import pytest

from storyforge.comply import gate_assets
from storyforge.comply.ruleset import load_ruleset
from storyforge.comply.screenings import ScreeningLog
from storyforge.core.config import load_comply, load_images, load_style, load_tale
from storyforge.ingest.script_parser import load_script
from storyforge.produce import gems_assets
from storyforge.produce.stubs import FakeGemsGen, StubVision

FIX = Path("tests/fixtures/gems-script.json")


@pytest.fixture
def env(tmp_path):
    style = load_style()
    gems = style.gems("gems-cutout")
    script = load_script(FIX)
    palette = gems.palette(script.palette_key)
    return dict(
        style=style.for_format("vertical"), gems=gems, palette=palette, script=script, tale=load_tale(script.slug),
        cfg=load_images(), q=tmp_path / "q", scenes_root=tmp_path / "scenes", chars_root=tmp_path / "chars",
        log=ScreeningLog(tmp_path / "screenings"), comply=load_comply().model_copy(update={"human_queue_dir": tmp_path / "q"}),
    )


def build(env, gen):
    vision = StubVision(env["gems"].keying)
    bgs = gems_assets.build_backgrounds(env["script"], env["gems"], env["palette"], env["style"], env["cfg"], gen, env["scenes_root"], env["q"])
    poses = gems_assets.build_poses(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, vision, env["chars_root"], env["q"])
    mouths = gems_assets.build_mouths(env["script"], env["tale"], {}, env["gems"], env["palette"], env["cfg"], gen, env["chars_root"], env["q"])
    deps = gate_assets.AssetGateDeps(
        log=env["log"], rs=load_ruleset(), cfg=env["comply"], gems=env["gems"], palette=env["palette"], images_cfg=env["cfg"],
        gen=gen, vision=vision, style=env["style"], scenes_root=env["scenes_root"], chars_root=env["chars_root"],
    )
    return bgs, poses, mouths, deps


def test_clean_assets_pass_and_log_versions(env):
    gen = FakeGemsGen(env["palette"])
    bgs, poses, mouths, deps = build(env, gen)
    out = gate_assets.run(env["script"], env["tale"], {}, bgs, poses, mouths, deps)
    assert out.passed and out.attempts == 0
    recs = [json.loads(line) for line in (env["log"].screenings).read_text(encoding="utf-8").splitlines()]
    assert recs[-1]["gate"] == "G1" and recs[-1]["lang"] == "asset" and recs[-1]["verdict"] == "pass"
    assert recs[-1]["ruleset_version"] and recs[-1]["model_version"]["asset_check"].startswith("local_std")


def test_flat_background_regenerated_with_note_then_passes(env):
    gen = FakeGemsGen(env["palette"], flat_bg_for={2})
    bgs, poses, mouths, deps = build(env, gen)
    out = gate_assets.run(env["script"], env["tale"], {}, bgs, poses, mouths, deps)
    assert out.passed and out.attempts == 1
    assert out.history[0].verdict == "blocked" and out.history[0].reasons[0].code == "asset_bg"
    assert out.history[0].reasons[0].scene_idx == 2
    regen = [c for c in gen.calls if "Note:" in c.prompt]
    assert len(regen) == 1 and "flat background" in regen[0].prompt
    assert out.backgrounds[1].attempts == 2


def test_max_attempts_then_human_queue(env):
    class AlwaysFlat(FakeGemsGen):
        def generate(self, req):
            self.flat_bg_for = {2}
            req = type(req)(req.model, req.prompt.replace("Note:", "Remark:"), req.refs, req.aspect_ratio, req.size)
            return super().generate(req)

    gen = AlwaysFlat(env["palette"])
    bgs, poses, mouths, deps = build(env, gen)
    out = gate_assets.run(env["script"], env["tale"], {}, bgs, poses, mouths, deps)
    assert out.verdict == "human_queue" and out.attempts == env["gems"].asset_check.max_attempts
    q = json.loads(out.human_queue_path.read_text(encoding="utf-8"))
    assert q["reason"] == "gate_assets" and q["scenes"] == [2]


def test_bad_pose_reason_names_asset(env, monkeypatch):
    gen = FakeGemsGen(env["palette"])
    bgs, poses, mouths, deps = build(env, gen)
    monkeypatch.setattr(gate_assets.asset_check, "check_pose", lambda raw, rgba, cfg: ["character touches the frame edge"] if "soi" in str(raw) else [])
    s = gate_assets.screen_assets(bgs, poses, mouths, env["gems"], load_ruleset(), 0)
    assert s.verdict == "blocked"
    assert [(r.code, r.scene_idx, r.rule) for r in s.reasons] == [("asset_pose", 0, "soi/leaning")]
```

Add to `tests/test_images_g1.py`:

```python
def test_g1_skips_color_count_when_disabled(g1, tmp_path):
    import random

    p = tmp_path / "grad.png"
    img = Image.new("RGB", (64, 64))
    img.putdata([(random.randint(0, 255), 100, 100) for _ in range(64 * 64)])
    img.save(p)
    script, imgs, sheets, deps, gen = g1()
    deps.check_colors = False
    s = gate_image.screen_images([images.SceneImage(1, p, "x", 1, 0)], script, deps, 0)
    assert not [r for r in s.reasons if r.code == "style_colors"]
    assert "color_count" not in s.model_version
    deps.check_colors = True
    s = gate_image.screen_images([images.SceneImage(1, p, "x", 1, 0)], script, deps, 0)
    assert [r for r in s.reasons if r.code == "style_colors"]
```

(The `g1` fixture returns a `make(moderator=None, llm=None) -> (script, imgs, sheets, deps, gen)` function; `deps` is an `ImageGateDeps` dataclass so fields can be assigned. The `regenerate` hook is tested indirectly through `tests/test_gate_assets.py` and the Task 8 e2e.)

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_gate_assets.py tests/test_images_g1.py -k "gate_assets or skips_color" -v`
Expected: FAIL (`gate_assets` does not exist; `check_colors` is not a field).

- [ ] **Step 3: Edit `storyforge/comply/gate_image.py`**

`ImageGateDeps` gains two trailing fields:

```python
    gen: ImageGen
    # gems-cutout: gouache backgrounds skip the colour count (the asset tier checks grain); regeneration goes through gems_assets
    check_colors: bool = True
    regenerate: Callable[[Scene, str], SceneImage | None] | None = None
```

(import `from collections.abc import Callable` and `Scene` from `script_parser`.) `build_deps` gains `check_colors: bool = True, regenerate=None` and passes them on.

Wrap lock 1 (colour count) in a condition:

```python
    if deps.check_colors:
        for im in images:
            n = count_dominant_colors(im.path, sc.quantize_colors, merge_distance=sc.merge_distance)
            if n > sc.max_distinct_colors:
                reasons.append(Reason("style_colors", im.idx, "style_check", f"{n} colors > {sc.max_distinct_colors}"))
        model_version["color_count"] = f"quantize{sc.quantize_colors}-merge{sc.merge_distance:g}"
```

Items VLM: `items = [(k + 1, by_idx[im.idx].visual_prompt) for k, im in enumerate(images)]`.

Regeneration in `run`:

```python
            if deps.regenerate is not None:
                new = deps.regenerate(by_idx[idx], note)
            else:
                new = images_mod.generate_scene(
                    by_idx[idx], script.story_id, sheets, script.spot_color, deps.style, deps.images_cfg, deps.gen,
                    force=True, note=note,
                )
```

- [ ] **Step 4: Create `storyforge/comply/gate_assets.py`**

```python
"""G1 asset tier for gems-cutout (spec section 6) — local checks, no model, deterministic.

Runs BEFORE the frame tier (gate_image VLM). Background: has grain; pose: alpha 15–70%, not touching the edge,
≤ N colours; mouth: all 6 cells have strokes. Fail → regenerate that very asset with a note giving the reason, up to
`asset_check.max_attempts`, then the human queue (D-020). Every attempt is recorded in screenings gate=G1
lang="asset" with ruleset_version + model_version (algorithm name + thresholds).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from storyforge.animate import asset_check
from storyforge.comply.llm import LLM
from storyforge.comply.models import LangScreening, Reason, Verdict
from storyforge.comply.ruleset import Ruleset
from storyforge.comply.screenings import ScreeningLog
from storyforge.core.config import ComplyConfig, GemsStyleCfg, ImagesConfig, PaletteDef, StyleConfig, TaleConfig
from storyforge.ingest.script_parser import Script
from storyforge.produce import gems_assets
from storyforge.produce.chars import CharSheet
from storyforge.produce.gems_assets import Background, MouthSet, PoseAsset
from storyforge.produce.imagegen import ImageGen
from storyforge.produce.images import queue_for_human

log = logging.getLogger(__name__)

GATE = "G1"
LANG = "asset"


@dataclass
class AssetGateDeps:
    log: ScreeningLog
    rs: Ruleset
    cfg: ComplyConfig
    gems: GemsStyleCfg
    palette: PaletteDef
    images_cfg: ImagesConfig
    gen: ImageGen
    vision: LLM
    style: StyleConfig  # already for_format — background per format
    scenes_root: Path
    chars_root: Path


@dataclass
class AssetGateOutcome:
    verdict: Verdict
    backgrounds: list[Background]
    poses: dict[tuple[str, str], PoseAsset]
    mouths: dict[str, MouthSet]
    attempts: int
    history: list[LangScreening] = field(default_factory=list)
    human_queue_path: Path | None = None

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"


def _version(gems: GemsStyleCfg) -> dict[str, str]:
    a = gems.asset_check
    return {
        "asset_check": f"local_std{a.bg_min_local_std:g}/b{a.bg_block_px}-alpha{a.pose_alpha_min:g}-{a.pose_alpha_max:g}"
        f"-edge{a.pose_edge_margin_px}-colors{a.pose_max_colors}-mouth{a.mouth_min_ink_fraction:g}",
        "keying": f"hsv{gems.keying.hue_center_deg:g}±{gems.keying.hue_tol_deg:g}",
    }


def screen_assets(
    bgs: list[Background], poses: dict[tuple[str, str], PoseAsset], mouths: dict[str, MouthSet],
    gems: GemsStyleCfg, rs: Ruleset, attempt: int,
) -> LangScreening:
    a = gems.asset_check
    reasons: list[Reason] = []
    for bg in bgs:
        for why in asset_check.check_background(bg.path, a):
            reasons.append(Reason("asset_bg", bg.idx, "asset_check", why))
    for (char, pose), p in poses.items():
        for why in asset_check.check_pose(p.raw_path, p.path, a):
            reasons.append(Reason("asset_pose", 0, f"{char}/{pose}", why))
    for char, m in mouths.items():
        from PIL import Image

        cells = [Image.open(m.cells[k]) for k in asset_check.MOUTH_KEYS]
        for why in asset_check.check_mouth_cells(cells, a):
            reasons.append(Reason("asset_mouth", 0, f"{char}/mouth", why))
    verdict: Verdict = "blocked" if reasons else "pass"
    return LangScreening(LANG, attempt, verdict, reasons, {}, [], None, _version(gems), rs.ruleset_version)


def _texts(bgs, poses, mouths) -> list[tuple[int, str]]:
    out = [(bg.idx, str(bg.path)) for bg in bgs]
    out += [(0, str(p.path)) for p in poses.values()]
    out += [(0, str(m.raw_path)) for m in mouths.values()]
    return out


def run(
    script: Script, tale: TaleConfig, sheets: dict[str, CharSheet],
    bgs: list[Background], poses: dict[tuple[str, str], PoseAsset], mouths: dict[str, MouthSet],
    deps: AssetGateDeps,
) -> AssetGateOutcome:
    max_attempts = deps.gems.asset_check.max_attempts
    history: list[LangScreening] = []
    attempt = 0
    cur_bg = {b.idx: b for b in bgs}
    cur_poses = dict(poses)
    cur_mouths = dict(mouths)
    by_idx = {s.idx: s for s in script.scenes}

    while True:
        s = screen_assets(list(cur_bg.values()), cur_poses, cur_mouths, deps.gems, deps.rs, attempt)
        history.append(s)
        deps.log.write_screening(script.story_id, GATE, s, _texts(list(cur_bg.values()), cur_poses, cur_mouths))
        if s.verdict == "pass":
            return AssetGateOutcome("pass", [cur_bg[i] for i in sorted(cur_bg)], cur_poses, cur_mouths, attempt, history)

        failed_scenes = sorted({r.scene_idx for r in s.reasons if r.code == "asset_bg"})
        failed_assets = sorted({r.rule for r in s.reasons if r.code in ("asset_pose", "asset_mouth")})
        if attempt >= max_attempts:
            path = queue_for_human(
                script, failed_scenes, deps.cfg.human_queue_dir, reason="gate_assets",
                prompts={i: by_idx[i].background or "" for i in failed_scenes}, assets=failed_assets,
            )
            log.warning("G1 assets: %d regeneration rounds did not pass → human queue: %s", attempt, path)
            return AssetGateOutcome("human_queue", list(cur_bg.values()), cur_poses, cur_mouths, attempt, history, path)

        def note_for(pred) -> str:
            return "the previous version was rejected because " + "; ".join(r.detail for r in s.reasons if pred(r))

        for idx in failed_scenes:
            new = gems_assets.generate_background(
                by_idx[idx], script.story_id, deps.gems, deps.palette, deps.style, deps.images_cfg, deps.gen,
                deps.scenes_root, force=True, note=note_for(lambda r, i=idx: r.code == "asset_bg" and r.scene_idx == i),
            )
            if new is None:
                path = queue_for_human(script, [idx], deps.cfg.human_queue_dir, reason="safety_ladder_exhausted", prompts={idx: by_idx[idx].background or ""})
                return AssetGateOutcome("human_queue", list(cur_bg.values()), cur_poses, cur_mouths, attempt, history, path)
            cur_bg[idx] = new
        for rule in failed_assets:
            char, what = rule.split("/", 1)
            look = gems_assets.character_look(script, tale, char)
            refs = sheets[char].refs if char in sheets else ()
            note = note_for(lambda r, ru=rule: r.rule == ru)
            if what == "mouth":
                m = gems_assets.generate_mouths(char, look, refs, script.slug, deps.gems, deps.palette, deps.images_cfg, deps.gen, deps.chars_root, force=True, note=note)
                if m is None:
                    path = queue_for_human(script, [], deps.cfg.human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=[rule])
                    return AssetGateOutcome("human_queue", list(cur_bg.values()), cur_poses, cur_mouths, attempt, history, path)
                cur_mouths[char] = m
            else:
                p = gems_assets.generate_pose(char, what, look, refs, script.slug, deps.gems, deps.palette, deps.images_cfg, deps.gen, deps.vision, deps.chars_root, force=True, note=note)
                if p is None:
                    path = queue_for_human(script, [], deps.cfg.human_queue_dir, reason="safety_ladder_exhausted", prompts={}, assets=[rule])
                    return AssetGateOutcome("human_queue", list(cur_bg.values()), cur_poses, cur_mouths, attempt, history, path)
                cur_poses[(char, what)] = p
        attempt += 1
```

Move `from PIL import Image` to the top of the file (do not import inside the loop).

- [ ] **Step 5: Run the tests**

Run: `python -m pytest tests/test_gate_assets.py tests/test_images_g1.py -v`
Expected: PASS. `test_max_attempts_then_human_queue`: the `AlwaysFlat` class turns "Note:" into "Remark:" so FakeGemsGen does not "fix" it — if this is clumsy, replace it with `FakeGemsGen(..., flat_bg_for={2})` + `monkeypatch.setattr(FakeGemsGen, "_background", lambda self, w, h, idx, flat: FakeGemsGen._background(self, w, h, idx, idx == 2))`; state it clearly in the report.

- [ ] **Step 6: ruff + commit**

```bash
ruff check storyforge/ tests/
git add storyforge/comply/gate_assets.py storyforge/comply/gate_image.py tests/test_gate_assets.py tests/test_images_g1.py
git commit -F .superpowers/sdd/task-7-commit.txt   # "G1 asset tier (gate_assets): background texture, pose alpha/bbox/colors, mouth cells; regeneration with a note; gate_image accepts gems"
```

---

### Task 8: Wire the pipeline, gems stub e2e, documentation

**Files:**
- Modify: `storyforge/produce/pipeline.py:171-199`
- Modify: `tests/test_render_e2e.py`
- Modify: `docs/01-SPEC.md` (steps 02, 03), `docs/05-ART-DIRECTION.md`, `docs/DECISIONS.md` (D-034)
- Modify: `.gitignore` (not needed — `assets/chars/*`, `assets/scenes/*` are already ignored; check that `assets/chars/<slug>/gems/` and `<char>/` fall under them)

**Interfaces:**
- Consumes: everything from Task 1–7. `RenderOptions.stub_images` (already exists) controls the gems stub.
- Produces: with `style_key == "gems-cutout"`: `work/assets/…` (stub) or `assets/…` (real); `image_paths[fmt]` = backgrounds → assemble Ken Burns as before; `gate_status["g1_passed"][fmt]` is True only when both the asset tier and the frame tier pass.

- [ ] **Step 1: Failing e2e test** — add to `tests/test_render_e2e.py`:

```python
def test_stub_render_gems_cutout_builds_assets_and_video(tmp_path):
    import render_one

    src = ROOT / "tests" / "fixtures" / "gems-script.json"
    out = tmp_path / "gems.mp4"
    work = tmp_path / "work"
    rc = render_one.main([str(src), "--stub-images", "--stub-voice", "--skip-gates", "--out", str(out), "--work-dir", str(work)])
    assert rc == 0 and out.exists()
    a = work / "assets"
    assert (a / "scenes" / "co-be-quang-khan-do-97" / "vertical" / "bg_01.png").exists()
    assert Image.open(a / "chars" / "co-be-quang-khan-do" / "co-be" / "standing.png").mode == "RGBA"
    assert json.loads((a / "chars" / "co-be-quang-khan-do" / "co-be" / "standing.json").read_text(encoding="utf-8"))["mouth_width"] > 0
    assert all((a / "chars" / "co-be-quang-khan-do" / "soi" / f"mouth_{k}.png").exists() for k in "ABCDEF")
    assert not (ROOT / "assets" / "scenes" / "co-be-quang-khan-do-97").exists()  # the stub does not write into the repo
    tl = json.loads((work / "vi" / "timeline.json").read_text(encoding="utf-8"))
    assert [c["speaker"] for c in tl["cues"]][-1] == "ba"
```

Add `from PIL import Image` at the top of the file if not there.

- [ ] **Step 2: Run, confirm failure**

Run: `python -m pytest tests/test_render_e2e.py -k gems -v`
Expected: FAIL (`stubs.stub_images` draws the textbook 3-colour images, no `work/assets/…`; or `ConfigError` if Task 1 had not widened style_key — it has).

- [ ] **Step 3: Edit `storyforge/produce/pipeline.py`** — replace the block from `# ---- chars (shared by every format)` to just before `(work / "gate_status.json")` with:

```python
    # ---- chars (shared by all formats) + images + G1 per format
    sheets: dict = {}
    image_paths: dict[str, list[Path]] = {}
    if gems is not None:
        # gems-cutout: gems sheets → poses + mouths (shared across formats) → backgrounds per format → two-tier G1.
        # Stage 2: the video is still Ken Burns on the background; compositing characters is stage 3.
        assets_root = work / "assets" if opts.stub_images else ROOT / "assets"
        chars_root, scenes_root = assets_root / "chars", assets_root / "scenes"
        if opts.stub_images:
            gen = FakeGemsGen(palette, gems.key_color)
            vision: LLM = StubVision(gems.keying)
        else:
            gen = GeminiImageGen(images_cfg.timeout_s)
            vision = g0deps.llm if g0deps is not None else build_llm(comply_cfg.llm)
            suffix = f"{gems.style_text(palette)} {gems.sheet_suffix}"
            sheets = chars.build_sheets(tale, list(script.characters), script.spot_color, base_style, images_cfg, gen, suffix=suffix, subdir="gems", chars_root=chars_root)
        poses = gems_assets.build_poses(script, tale, sheets, gems, palette, images_cfg, gen, vision, chars_root, comply_cfg.human_queue_dir)
        mouths = gems_assets.build_mouths(script, tale, sheets, gems, palette, images_cfg, gen, chars_root, comply_cfg.human_queue_dir)
        for fmt in formats:
            style = styles[fmt]
            bgs = gems_assets.build_backgrounds(script, gems, palette, style, images_cfg, gen, scenes_root, comply_cfg.human_queue_dir)
            if g0deps is not None:
                adeps = gate_assets.AssetGateDeps(g0deps.log, g0deps.rs, comply_cfg, gems, palette, images_cfg, gen, vision, style, scenes_root, chars_root)
                ga = gate_assets.run(script, tale, sheets, bgs, poses, mouths, adeps)
                if ga.verdict == "human_queue":
                    log.error("G1 assets (%s): not passed after %d rounds → human queue: %s", fmt, ga.attempts, ga.human_queue_path)
                    return RenderOutcome("human_queue", script, work, {}, gate_status, ga.human_queue_path, time.monotonic() - t0)
                bgs, poses, mouths = ga.backgrounds, ga.poses, ga.mouths
                # frame tier: VLM rubric on the background (stage 3: on the first frame of each scene after compositing)
                scene_images = [images.SceneImage(b.idx, b.path, b.prompt, b.attempts, b.ladder_step) for b in bgs]
                by_idx = {s.idx: s for s in script.scenes}

                def regen(scene, note, _style=style):
                    b = gems_assets.generate_background(scene, script.story_id, gems, palette, _style, images_cfg, gen, scenes_root, force=True, note=note)
                    return None if b is None else images.SceneImage(b.idx, b.path, b.prompt, b.attempts, b.ladder_step)

                g1 = gate_image.run(script, scene_images, sheets, gate_image.build_deps(g0deps, style, images_cfg, gen, check_colors=False, regenerate=regen))
                if g1.verdict == "error":
                    raise ConfigError(f"G1 ({fmt}) provider error → fail closed, stopping. See out/screenings/screenings.jsonl")
                if g1.verdict == "human_queue":
                    log.error("G1 (%s): backgrounds not passed after %d regeneration rounds → human queue: %s", fmt, g1.attempts, g1.human_queue_path)
                    return RenderOutcome("human_queue", script, work, {}, gate_status, g1.human_queue_path, time.monotonic() - t0)
                image_paths[fmt] = [im.path for im in g1.images]
                gate_status["g1_passed"][fmt] = True
                log.info("G1 (%s) PASS: assets %d rounds, frames %d rounds", fmt, ga.attempts, g1.attempts)
            else:
                image_paths[fmt] = [b.path for b in bgs]
        (work / "gems_assets.json").write_text(json.dumps({
            "poses": {f"{c}/{p}": {"path": str(a.path), "mouth_center": list(a.mouth_center), "mouth_width": a.mouth_width} for (c, p), a in poses.items()},
            "mouths": {c: {k: str(v) for k, v in m.cells.items()} for c, m in mouths.items()},
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        if opts.stub_images:
            gen = FakeImageGen(base_style.palette.paper, base_style.palette.ink, script.spot_color)
        else:
            gen = GeminiImageGen(images_cfg.timeout_s)
            sheets = chars.build_sheets(tale, list(script.characters), script.spot_color, base_style, images_cfg, gen)

        for fmt in formats:
            style = styles[fmt]
            if opts.stub_images:
                paths = stubs.stub_images(script, style, work / "scenes" / fmt)
                scene_images = [images.SceneImage(sc.idx, p, "stub", 0, 0) for sc, p in zip(script.scenes, paths)]
            else:
                scene_images = images.generate_all(script, sheets, style, images_cfg, gen, comply_cfg.human_queue_dir)

            if g0deps is not None:
                g1 = gate_image.run(script, scene_images, sheets, gate_image.build_deps(g0deps, style, images_cfg, gen))
                if g1.verdict == "error":
                    raise ConfigError(f"G1 ({fmt}) provider error → fail closed, stopping. See out/screenings/screenings.jsonl")
                if g1.verdict == "human_queue":
                    log.error("G1 (%s): images not passed after %d regeneration rounds → human queue: %s", fmt, g1.attempts, g1.human_queue_path)
                    return RenderOutcome("human_queue", script, work, {}, gate_status, g1.human_queue_path, time.monotonic() - t0)
                scene_images = g1.images
                gate_status["g1_passed"][fmt] = True
                log.info("G1 (%s) PASS after %d regeneration rounds", fmt, g1.attempts)
            image_paths[fmt] = [im.path for im in scene_images]
```

Also import: `from storyforge.comply import gate_assets`, `from storyforge.comply.llm import LLM, build_llm`, `from storyforge.produce import gems_assets`, `from storyforge.produce.stubs import FakeGemsGen, StubVision` (keep the existing `stubs` import). The textbook branch is the old block verbatim — verify with `git diff` that it is only indented one level.

Check that `gate_script.GateDeps` has an `llm` field (read `gate_script.py` READ ONLY — another session is editing it; if the field has another name use the right one).

- [ ] **Step 4: Run the e2e + the whole test suite**

Run:
```powershell
$env:PYTHONUTF8 = "1"; $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User"); python -m pytest tests/ -v
```
Expected: all PASS, `skipped` = 0. `git status` shows nothing new in `assets/`.

Also run by hand to see the stub backgrounds through Ken Burns:
```powershell
python scripts/render_one.py tests/fixtures/gems-script.json --lang vi --format vertical --stub-images --stub-voice --skip-gates --out out/renders/gems-test/gems-vi.mp4 --work-dir out/renders/gems-test/work
```

- [ ] **Step 5: Documentation**

`docs/01-SPEC.md` step 02 (character sheet), add the passage:

```markdown
**gems-cutout.** Sheets are generated separately with the suffix `styles.gems-cutout.prompt_suffix + sheet_suffix`, cached in
`assets/chars/<slug>/gems/` (does not overwrite textbook sheets). From the sheet, generate additionally, reused across all episodes:
- poses `assets/chars/<slug>/<char>/<pose>.raw.png` (on magenta) → `<pose>.png` (RGBA, HSV key
  around 300°, erode 1 px, feather 1 px) + `<pose>.json` (`mouth_center`, `mouth_width` normalised 0–1
  returned by Gemini vision, one call per pose; `facing: right`);
- the 2×3 mouth grid `mouth_grid.raw.png` → `mouth_A..F.png` (A closed … F pursed).
Only the `(char, pose)` pairs the script uses are generated. The stub writes into `work/assets/`.
```

Step 03 (scene images), add:

```markdown
**gems-cutout.** Each scene × format gets one BACKGROUND without characters: `assets/scenes/<story>/<fmt>/bg_<idx>.png`
(prompt = `background` + `background_suffix`, model `images.yaml.models.asset`). Two-tier G1:
(1) assets, no model — background has grain (`local_std` ≥ `asset_check.bg_min_local_std`), pose alpha
15–70% / not touching the edge / ≤ N colours, 6 mouth cells have strokes; fail → regenerate with the reason up to
`asset_check.max_attempts` → human queue; (2) frames — the existing VLM rubric on the background (stage 3: on
the first frame of each scene after compositing), NO colour count. In stage 2 the video is still Ken Burns on the background.
```

`docs/05-ART-DIRECTION.md`, add a final section:

```markdown
## The second style: `gems-cutout`

2D cut-out animation: characters are flat colour patches with a thin dark outline, simple round faces; gouache backgrounds with brush grain.
One `palette_key` per story (6 palettes in `style.yaml styles.gems-cutout.palettes`, 5–6 earth colour codes; magenta
`#FF00FF` is the key colour so it is forbidden). Prompts only describe technique — no studio, series or director names, no reference
images from films (P-3 applies to style, not only characters). Poses face right; placed on the right side of the
frame, both the pose and the mouth anchor are mirrored. Select the style with `style_key` in the script.
```

`docs/DECISIONS.md`, append:

```markdown
## D-034 · G1 for gems-cutout has two tiers; cut-out assets are generated on magenta and keyed locally
**2026-09-21**
gems-cutout backgrounds/poses/mouths go through a local, model-free check tier (background grain, alpha coverage, bbox,
colour count, mouth cells — thresholds in `style.yaml`) before the VLM rubric; fail → regenerate with the reason up to
`asset_check.max_attempts` then the human queue (as in D-020). Colour keying by HSV threshold around magenta
(Pillow + numpy, no opencv). The mouth anchor is returned by Gemini vision, one call per pose, outside 0–1 →
fail closed. Poses/mouths are cached by `(char, pose)` and reused across episodes; the stub writes `work/assets/`.
In stage 2 the video is still Ken Burns on the background; compositing characters + lip-sync is stage 3 (D-035).
*Revisit if:* real Gemini images give background `local_std` < 6 or poses usually > 12 colours — recalibrate
the thresholds, do not drop the tier.
```

- [ ] **Step 6: ruff + commit**

```bash
ruff check storyforge/ tests/ scripts/
git add storyforge/produce/pipeline.py tests/test_render_e2e.py docs/01-SPEC.md docs/05-ART-DIRECTION.md docs/DECISIONS.md
git commit -F .superpowers/sdd/task-8-commit.txt   # "gems-cutout pipeline: gems sheets, poses, mouths, backgrounds per format, two-tier G1; e2e stub; D-034"
```

---

## After stage 2

- Stage 3 (separate plan): `animate/layout.py`, `presets.py`, `lipsync.py` (Rhubarb), `compose.py`; `assemble` takes scene videos; the G1 frame tier moves to the first frame of each scene after compositing; D-035 "one filter_complex per scene + a finishing step".
- Stage 4: G0 speaker labels + `lines` rewriter (waiting for the `comply/` session to commit); `same_palette_max_streak`; migration `stories.palette_key`.
- Stage 5: real render of `co-be-quang-khan-do` in gems-cutout; calibrate `asset_check` on real images (record the measurements in `style.yaml` like `merge_distance`).
- Small debts left: the `ImagesNeedHuman` message with assets not tied to a scene; despill magenta edges if real images have pink fringes.
