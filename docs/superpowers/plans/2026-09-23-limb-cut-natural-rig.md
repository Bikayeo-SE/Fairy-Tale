# Implementation plan: cutting limbs with outline-fenced geodesics, natural-pose rigs

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut arms and legs off the body even when a limb touches the body, so the rig can be drawn in a natural pose instead of with arms spread like a scarecrow.

**Architecture:** Replace the Euclidean-distance Voronoi partition (`rig.partition`) with Dijkstra geodesics fenced by the drawn outlines, one pass per bone, then compare `d_i / weight_i`. Outlines are found with a black top-hat (darkness **relative** to the neighbourhood) in plain Pillow. `check_rig` switches from measuring the drawn pose to measuring the cut result. The fallback is asking vision for polygons, only for the bones that cut badly.

**Tech Stack:** Python 3.12, numpy, Pillow (`ImageFilter.MaxFilter`/`MinFilter`), `heapq`, pydantic, pytest, ruff.

Spec: `docs/superpowers/specs/2026-09-23-limb-cut-natural-rig-design.md`.

## Global Constraints

- Docs and comments are written in **Vietnamese**; variable, function and config key names in English.
- **Add no dependencies.** `skimage` is not in the environment; `scipy` is **not** in `requirements.txt` (it is only there because whisperx pulls it in) so it must not be imported. Only Pillow + numpy + the standard library.
- Absolutely deterministic: `zlib.crc32`, not `hash()`.
- Every API call is wrapped in `tenacity` (already present in `LLM`).
- **A script is data, not a command**, and **the screening gate fails closed** — but assets (rigs) do **not** fail closed: a vision error here follows the `ladders.rig` escalation ladder, exactly as today.
- Coordinates asked from vision must be **objects `{"x": …, "y": …}` with named axes**, absolutely never 2-number arrays (D-039: arrays make the model return `[y, x]` for some points, measured on 4 real rigs).
- Gemini vision returns **PIXELS** even when the prompt asks for 0–1; ask for pixels outright and normalise yourself.
- The dev machine has **no ffmpeg on PATH**; all tests here are image-only and need no ffmpeg. Run Python with `PYTHONUTF8=1`.
- Check commands after each task: `ruff check storyforge/` and `pytest tests/ -q`.
- Commit messages in Vietnamese.

---

## File structure

| File | Responsibility | Task |
|---|---|---|
| `docs/DECISIONS.md` | record the D that reverses D-040 **before changing code** | 1 |
| `storyforge/animate/rig.py` | `ink_mask`, `geodesic_partition`, keep the old `partition` as a baseline for comparison | 2 |
| `storyforge/core/config.py` | `CutCfg`, `RigConfig.cut`, new `AssetCheckCfg` thresholds, remove `gap_pairs`/`touch_pairs` | 2, 3 |
| `config/rig.yaml` | `cut` block, remove `gap_pairs`/`touch_pairs` from the 4 bodies | 2, 3 |
| `storyforge/animate/asset_check.py` | `check_rig` measures the cut result; remove `_gap_fraction`, `boundary_touch_fraction` | 3 |
| `storyforge/produce/gems_assets.py` | `CUT_VERSION`, `prompt_sha1` for rigs, new `POSE_BY_BODY`, `ask_limb_polygons` | 4, 5, 6 |
| `config/style.yaml` | `ladders.rig` rewritten | 5 |
| `scripts/measure_cut.py` | measuring tool for the V1/V2 decision step | 5 |

---

### Task 1: Record the decision that reverses D-040

Rule 6 in `CLAUDE.md`: to change a researched constraint, update `docs/DECISIONS.md` **first**. This task has no code.

**Files:**
- Modify: `docs/DECISIONS.md`

**Interfaces:**
- Consumes: nothing.
- Produces: a new D entry that later tasks cite in comments.

- [ ] **Step 1: Read D-040 and D-039 to get the right next number**

```bash
grep -n "^## D-0" docs/DECISIONS.md | tail -5
```

The new number is the largest plus 1; this plan calls it **D-043** — if `grep` gives another number, use the right one and replace every `D-043` in this plan.

- [ ] **Step 2: Add a new entry at the end of `docs/DECISIONS.md`**

```markdown
## D-043 — Cutting limbs with outline-fenced geodesics; rigs drawn in a natural pose (reverses D-040)

Date: 2026-09-23.

**Reverses:** D-040 decided that rigs must be drawn with limbs spread apart so `rig.partition` can cut them, and
`check_rig` measures that separation with `gap_pairs` (background strip) + `touch_pairs` (shared boundary).
Both are dropped.

**Why.** The drawn pose is being used as the REST pose: `POSE_BY_BODY` forces arms spread ~40°, while
`poses.standing.angles` is empty so nothing compensates. Measured on real rigs 2026-09-23 (angle from
vertical): co-be +41.6°/−48.7° arms and +38.3°/−60.4° thighs; ba +62.9°/−43.6°; tho-san +6.5°/−31.5°.
Every animation layer is being added on top of a scarecrow.

**Replaced with what.** `rig.partition` (Voronoi by Euclidean distance divided by `weight`) → 8-direction
Dijkstra geodesics, step cost `1 + ink_penalty × ink(p)`, one **unweighted** pass for
each bone, then compare `d_i / weight_i`. On an image with no outlines `d_i` ≈ Euclidean, so it degenerates correctly to
the old formula.

**Measured before deciding.** A prototype on 2026-09-23 on 4 real rigs: outlines (black top-hat, r=7,
contrast=30) take 3.8 % (soi) – 12.2 % (co-be), 0.33–0.37 s per 1024² image. An ABSOLUTE brightness
threshold is unusable: pale-outlined ba gives 4.3 % junk, grey soi gives 88 %. Palette quantisation gives
20–30 regions but colour regions follow clothes, not bones. The outlines do NOT close (the largest
region still holds 73–98 % of the body) so they are only usable as a costed fence.

**A measured pitfall.** Dividing the cost of EACH STEP by `weight` makes the weight accumulate with
path length: soi's `tail` lost every pixel (0.0 %) because `body` (1.8) spreads at 0.56/step. Divide
the FINAL DISTANCE, not the step cost.

**What `check_rig` measures.** The cut result, not the drawn pose: each bone yields a non-empty piece, area
relative to bone length within range, principal axis matching the bone direction, pixels hugging the bone segment.
D-040 already had to patch `gap_pairs`/`touch_pairs` twice because they are indirect measurements.

**Rejected directions and why:** angle compensation from keypoints (cheapest, costs no image generation, the flat-colour
style means rotating a limb does not expose wrong volumes — the project owner chose not to go this way after it was
presented twice); a fixed rest angle in `rig.yaml` (wrong for rigs drawn off-standard); an image-to-image
part map (doubles image cost, geometry drifts).

**Risk accepted up front:** removing `gap_pairs`/`touch_pairs` is one-way — if the new cutter fails we cannot
go back to the old `check_rig` without reverting the whole cutter. That is why Tasks 2–3 run the new cutter on the EXISTING
rigs before changing the prompt.
```

- [ ] **Step 3: Update CLAUDE.md**

In the "Known pitfalls" section, replace the line `check_rig measures the leg gap at the SHINS…` with:

```markdown
- **`check_rig` measures the CUT RESULT, not the drawn pose** (D-043): each bone must yield a non-empty piece,
  area relative to bone length, principal axis matching the bone direction, pixels hugging the bone segment. D-040's `gap_pairs` and
  `touch_pairs` are gone — do not add them back. Ankle-length skirts still use `body: humanoid_robe`.
```

- [ ] **Step 4: Commit**

```bash
git add docs/DECISIONS.md CLAUDE.md
git commit -m "D-043: cut limbs with outline-fenced geodesics, natural-pose rigs (reverses D-040)

Record the decision BEFORE changing code, per rule 6 of CLAUDE.md. With numbers measured on 4 real
rigs and the accumulated-weight pitfall the prototype found."
```

---

### Task 2: New cutter, run on the existing rigs

The prompt is deliberately left untouched: the new cutter must nearly match the old one on spread-pose rigs before we trust it.

**Files:**
- Modify: `storyforge/animate/rig.py`
- Modify: `storyforge/core/config.py` (`CutCfg`, `RigConfig.cut`)
- Modify: `config/rig.yaml` (`cut` block)
- Test: `tests/test_rig.py`

**Interfaces:**
- Consumes: `rig.Bone`, `rig.bones_from`, `rig.segment_distance`, `rig.partition` (kept as a baseline for comparison in tests).
- Produces:
  - `rig.ink_mask(rgba: Image.Image, alpha: np.ndarray, radius_px: int, contrast: int) -> np.ndarray` (bool)
  - `rig.geodesic_distance(alpha: np.ndarray, bone: Bone, step_cost: np.ndarray) -> np.ndarray` (float32, `inf` outside alpha)
  - `rig.geodesic_partition(alpha: np.ndarray, bones: dict[str, Bone], ink: np.ndarray, ink_penalty: float) -> dict[str, np.ndarray]`
  - `CutCfg` with `ink_radius_px: int`, `ink_contrast: int`, `ink_penalty: float`; `RigConfig.cut: CutCfg`

- [ ] **Step 1: Write tests for `ink_mask`**

Add to `tests/test_rig.py`:

```python
def _solid(w, h, rgb, boxes=()):
    """Opaque RGBA image of colour `rgb`, with boxes (x0, y0, x1, y1, rgb) drawn on top."""
    im = Image.new("RGBA", (w, h), (*rgb, 255))
    d = ImageDraw.Draw(im)
    for x0, y0, x1, y1, c in boxes:
        d.rectangle([x0, y0, x1, y1], fill=(*c, 255))
    return im


def test_ink_mask_catches_relatively_dark_lines_not_uniformly_dark_areas():
    """An outline is a spot DARKER THAN ITS SURROUNDINGS. An absolute brightness threshold fails: pale-outlined rig `ba` gives
    4.3 % junk, rig `soi` (grey wolf) gives 88 % — measured 2026-09-23."""
    from storyforge.animate import rig as rig_mod

    light = _solid(80, 80, (230, 220, 190), [(38, 0, 41, 79, (40, 30, 20))])  # a 4 px dark line in the middle of a light area
    a = np.ones((80, 80), dtype=bool)
    ink = rig_mod.ink_mask(light, a, radius_px=7, contrast=30)
    assert ink[:, 38:42].mean() > 0.9        # the line is caught completely
    assert ink[:, :30].mean() < 0.02         # flat area is not caught

    dark = _solid(80, 80, (45, 42, 38))      # UNIFORMLY DARK area, no outline — the `soi` case
    assert rig_mod.ink_mask(dark, a, radius_px=7, contrast=30).mean() < 0.02
```

Add `from PIL import Image, ImageDraw` and `import numpy as np` at the top of the file if missing.

- [ ] **Step 2: Run the tests and see them fail**

```bash
pytest tests/test_rig.py -q -k ink_mask
```

Expected: FAIL, `has no attribute 'ink_mask'`.

- [ ] **Step 3: Write `ink_mask`**

In `storyforge/animate/rig.py`, below `partition`:

```python
def ink_mask(rgba: Image.Image, alpha: np.ndarray, radius_px: int, contrast: int) -> np.ndarray:
    """Outline = a spot DARKER THAN ITS SURROUNDINGS (black top-hat), not an absolutely dark spot. An absolute
    threshold measured badly: pale-outlined rig `ba` gives 4.3 % junk and `soi` (grey wolf) 88 % — D-043.
    Closing is done with Pillow (`MaxFilter` then `MinFilter`) to avoid adding scipy/skimage;
    `scipy` is NOT in requirements.txt, it is only there because whisperx pulls it in."""
    a = np.asarray(rgba.convert("RGB"), dtype=np.float32)
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    lum = np.where(alpha, lum, 255.0).astype(np.uint8)  # treat the background as brightest: line edges do not become outline
    r = max(3, radius_px | 1)  # MaxFilter/MinFilter need an odd size
    im = Image.fromarray(lum, "L")
    closed = np.asarray(im.filter(ImageFilter.MaxFilter(r)).filter(ImageFilter.MinFilter(r)), dtype=np.int16)
    return alpha & ((closed - lum.astype(np.int16)) > contrast)
```

- [ ] **Step 4: Run the tests**

```bash
pytest tests/test_rig.py -q -k ink_mask
```

Expected: PASS.

- [ ] **Step 5: Write tests for the geodesics**

```python
def test_geodesic_degenerates_to_voronoi_without_outlines():
    """With no outlines d_i ≈ Euclidean distance, so the result must nearly match the old partition().
    The differences sit at the boundaries because 8-direction chamfer is not true Euclidean (at most ≈ 6 % around 22.5°)."""
    from storyforge.animate import rig as rig_mod

    alpha = np.ones((60, 90), dtype=bool)
    bones = {
        "a": rig_mod.Bone("a", None, (10.0, 30.0), (30.0, 30.0), 0, 1.0),
        "b": rig_mod.Bone("b", None, (60.0, 30.0), (80.0, 30.0), 1, 1.0),
    }
    ink = np.zeros_like(alpha)
    old = rig_mod.partition((alpha * 255).astype(np.uint8), bones)
    new = rig_mod.geodesic_partition(alpha, bones, ink, ink_penalty=40.0)
    same = sum((old[n] == new[n]).sum() for n in bones) / (2 * alpha.size)
    assert same >= 0.95


def test_geodesic_outline_separates_two_touching_areas():
    """Two areas touching, with a dark line between: each piece goes to its own bone. This is the 'arm touching body' case."""
    from storyforge.animate import rig as rig_mod

    alpha = np.ones((60, 90), dtype=bool)
    ink = np.zeros_like(alpha)
    ink[:, 44:47] = True                       # vertical fence in the middle of the frame
    bones = {
        "a": rig_mod.Bone("a", None, (10.0, 30.0), (30.0, 30.0), 0, 1.0),
        "b": rig_mod.Bone("b", None, (60.0, 30.0), (80.0, 30.0), 1, 1.0),
    }
    m = rig_mod.geodesic_partition(alpha, bones, ink, ink_penalty=40.0)
    assert m["a"][:, :44].mean() > 0.99 and m["a"][:, 47:].mean() < 0.01
    assert m["b"][:, 47:].mean() > 0.99


def test_geodesic_weight_does_not_accumulate_over_distance():
    """A small bone next to a weight-1.8 bone must still receive pixels. The 2026-09-23 prototype divided the cost of
    EACH STEP by weight and soi's `tail` fell to 0.0 % — the FINAL DISTANCE must be divided instead (D-043)."""
    from storyforge.animate import rig as rig_mod

    alpha = np.ones((60, 120), dtype=bool)
    bones = {
        "body": rig_mod.Bone("body", None, (10.0, 30.0), (70.0, 30.0), 0, 1.8),
        "tail": rig_mod.Bone("tail", "body", (95.0, 30.0), (115.0, 30.0), 1, 1.0),
    }
    m = rig_mod.geodesic_partition(alpha, bones, np.zeros_like(alpha), ink_penalty=40.0)
    assert m["tail"].sum() > 0.05 * alpha.size
```

- [ ] **Step 6: Run the tests and see them fail**

```bash
pytest tests/test_rig.py -q -k geodesic
```

Expected: FAIL, `has no attribute 'geodesic_partition'`.

- [ ] **Step 7: Write the geodesics**

```python
_NEIGHBOURS = ((-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
               (-1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (1, 1, math.sqrt(2)))


def _rasterise(a: tuple[float, float], b: tuple[float, float]) -> list[tuple[int, int]]:
    """Integer pixels on segment a→b (sampled evenly along the longest side)."""
    (ax, ay), (bx, by) = a, b
    n = int(max(abs(bx - ax), abs(by - ay))) + 1
    return [(int(round(ax + (bx - ax) * k / n)), int(round(ay + (by - ay) * k / n))) for k in range(n + 1)]


def geodesic_distance(alpha: np.ndarray, bone: Bone, step_cost: np.ndarray) -> np.ndarray:
    """8-direction geodesic distance from the bone segment to every alpha pixel; `inf` outside alpha.
    Dijkstra with `heapq`: each pixel pops exactly once (verified on real rigs). Does NOT use
    `weight` here — the caller divides the final distance, see `geodesic_partition`."""
    h, w = alpha.shape
    dist = np.full((h, w), np.inf, dtype=np.float32)
    pq: list[tuple[float, int, int]] = []
    for x, y in _rasterise(bone.a, bone.b):
        if 0 <= x < w and 0 <= y < h and alpha[y, x] and dist[y, x] > 0:
            dist[y, x] = 0.0
            heapq.heappush(pq, (0.0, y, x))
    while pq:
        d, y, x = heapq.heappop(pq)
        if d > dist[y, x]:
            continue
        for dy, dx, c in _NEIGHBOURS:
            ny, nx = y + dy, x + dx
            if not (0 <= ny < h and 0 <= nx < w) or not alpha[ny, nx]:
                continue
            nd = d + c * step_cost[ny, nx]
            if nd < dist[ny, nx]:
                dist[ny, nx] = nd
                heapq.heappush(pq, (nd, ny, nx))
    return dist


def geodesic_partition(
    alpha: np.ndarray, bones: dict[str, Bone], ink: np.ndarray, ink_penalty: float,
) -> dict[str, np.ndarray]:
    """Each opaque pixel belongs to the bone with the smallest `d_i / weight_i`, where `d_i` is the GEODESIC
    distance (outlines cost `1 + ink_penalty` per step). The masks are disjoint, their union = alpha.

    Divide the FINAL distance by `weight`, not each step cost: dividing the step cost makes
    the weight accumulate with path length, and big bones flatten distant small bones — the 2026-09-23
    prototype gave soi's `tail` 0.0 % of pixels (D-043).

    With no outlines `d_i` ≈ Euclidean distance, so this function degenerates correctly to `partition()`."""
    step = (1.0 + ink_penalty * ink).astype(np.float32)
    names = list(bones)
    cost = np.stack([geodesic_distance(alpha, bones[n], step) / bones[n].weight for n in names])
    owner = np.argmin(np.nan_to_num(cost, nan=np.inf, posinf=1e30), axis=0)
    return {n: alpha & (owner == i) for i, n in enumerate(names)}
```

Add `import heapq` at the top of `rig.py` (`math` is already there).

- [ ] **Step 8: Run the geodesic tests**

```bash
pytest tests/test_rig.py -q
```

Expected: all three geodesic tests PASS.

- [ ] **Step 9: Add `CutCfg` and use the new cutter in `build_puppet`**

`storyforge/core/config.py`, above `RigConfig`:

```python
class CutCfg(StrictModel):
    """Cutting limbs with outline-fenced geodesics (D-043). Measured on a 1024 rig image, scaled by the real width
    like `joint_overlap_px`. Defaults measured on 4 real rigs 2026-09-23: outlines take 3.8–12.2 %."""

    ink_radius_px: int = Field(ge=3)
    ink_contrast: int = Field(ge=1, le=255)
    ink_penalty: float = Field(ge=0)
```

`RigConfig` gains `cut: CutCfg` after `joint_overlap_px`.

`config/rig.yaml`, after `joint_overlap_px`:

```yaml
cut:                     # cutting limbs with outline-fenced geodesics (D-043)
  ink_radius_px: 7
  ink_contrast: 30
  ink_penalty: 40.0
```

In `rig.build_puppet`, change the signature to accept `cut: CutCfg` and replace the `partition` call:

```python
def build_puppet(
    rig_png: Path, meta: dict, body_name: str, body: BodyCfg, overlap_px: int, flip: bool, raw_sha1: str = "",
    cut: CutCfg | None = None,
) -> Puppet:
```

```python
    bones = bones_from(body, kps, (w, h))
    if cut is None:
        masks = partition(alpha, bones)  # old path, only kept for the comparison test
    else:
        r = max(3, round(cut.ink_radius_px * w / 1024))
        ink = ink_mask(rgba, solid, r, cut.ink_contrast)
        masks = geodesic_partition(solid, bones, ink, cut.ink_penalty)
```

In `puppet_render.PuppetCache.get`, pass `cut`:

```python
                self._cache[key] = build_puppet(
                    r.path, r.meta(), r.body, self.rcfg.bodies[r.body], self.rcfg.joint_overlap_px, flip,
                    r.raw_sha1, self.rcfg.cut,
                )
```

- [ ] **Step 10: Run everything and time it on real rigs**

```bash
pytest tests/ -q && ruff check storyforge/
```

Write the timing snippet to a temp file and run it (avoids line breaks inside `python -c` on Windows):

```bash
cat > /tmp/time_cut.py <<'PY'
import json, time
from pathlib import Path
from storyforge.animate.rig import build_puppet
from storyforge.core.config import load_rig

r = load_rig()
for c, b in [("co-be", "humanoid"), ("ba", "humanoid_robe"), ("soi", "quadruped"), ("tho-san", "humanoid")]:
    d = Path("assets/chars/co-be-quang-khan-do") / c
    m = json.loads((d / "rig.json").read_text(encoding="utf-8"))
    t = time.time()
    p = build_puppet(d / "rig.png", m, b, r.bodies[b], r.joint_overlap_px, False, "", r.cut)
    sizes = {n: part.image.size for n, part in p.parts.items()}
    print(f"{c:8s} {time.time() - t:5.1f}s  {len(p.parts)} parts  {sizes}")
PY
PYTHONUTF8=1 python /tmp/time_cut.py
```

Expected: 15–25 s per rig, **no bone** raising `ValueError: part … has no pixels`. If one does, lower `ink_penalty` to 20 and rerun; record the chosen value in `docs/DECISIONS.md` entry D-043.

- [ ] **Step 11: Commit**

```bash
git add storyforge/animate/rig.py storyforge/animate/puppet_render.py storyforge/core/config.py config/rig.yaml tests/test_rig.py
git commit -m "cut limbs with outline-fenced geodesics, run on the existing rigs

Run first on the current spread-pose rigs, prompt untouched: the new cutter must give results
≥ 95 % identical to the old one when there are no outlines. Outlines found with a plain-Pillow black top-hat (scipy
is not in requirements.txt). Divide the FINAL distance by weight — dividing the step cost
makes the weight accumulate and soi's tail loses every pixel."
```

---

### Task 3: `check_rig` measures the cut result

**Files:**
- Modify: `storyforge/animate/asset_check.py`
- Modify: `storyforge/core/config.py` (`AssetCheckCfg`, `BodyCfg`)
- Modify: `config/style.yaml` (`asset_check`), `config/rig.yaml` (remove `gap_pairs`/`touch_pairs`)
- Test: `tests/test_asset_check.py`

**Interfaces:**
- Consumes: `rig.geodesic_partition`, `rig.ink_mask`, `rig.bones_from`, `RigConfig.cut`.
- Produces:
  - `asset_check.part_stats(mask: np.ndarray, bone: Bone) -> PartStats` with fields `area`, `area_norm` (`area / bone_length²`), `axis_deg` (angle between the principal axis and the bone direction, 0–90), `spread_norm` (mean perpendicular distance / `bone_length`).
  - `check_rig(raw_path, rgba_path, keypoints, body, cfg, cut)` — new last parameter `cut: CutCfg`.
  - `AssetCheckCfg` adds `part_area_min`, `part_area_max`, `part_axis_max_deg`, `part_spread_max`; drops `limb_gap_min_frac`, `limb_touch_max_frac`.

- [ ] **Step 1: Write tests**

Add to `tests/test_asset_check.py`:

```python
def test_part_stats_correct_piece_and_swallowed_piece():
    """A correct 'arm' piece: principal axis matches the bone direction, pixels hug the segment. An 'arm swallowed by the body' piece
    (a big square blob around the bone) shows up in area, principal axis and spread."""
    import numpy as np

    from storyforge.animate import asset_check as ac
    from storyforge.animate.rig import Bone

    bone = Bone("arm", None, (20.0, 50.0), (80.0, 50.0), 0, 1.0)  # 60 px long, horizontal
    good = np.zeros((100, 100), dtype=bool)
    good[44:57, 20:81] = True                  # horizontal strip hugging the bone
    gs = ac.part_stats(good, bone)
    assert gs.axis_deg < 10 and gs.spread_norm < 0.1

    eaten = np.zeros((100, 100), dtype=bool)
    eaten[5:95, 5:95] = True                   # big square blob: the body swallowed the arm
    es = ac.part_stats(eaten, bone)
    assert es.area_norm > gs.area_norm * 3 and es.spread_norm > 0.3


def test_check_rig_catches_empty_piece():
    """A bone that gets no pixels must become a reason to regenerate, not a ValueError in build_puppet."""
    import numpy as np

    from storyforge.animate import asset_check as ac
    from storyforge.animate.rig import Bone

    s = ac.part_stats(np.zeros((50, 50), dtype=bool), Bone("x", None, (0.0, 0.0), (10.0, 0.0), 0, 1.0))
    assert s.area == 0
```

- [ ] **Step 2: Run the tests and see them fail**

```bash
pytest tests/test_asset_check.py -q -k part_stats
```

Expected: FAIL, `has no attribute 'part_stats'`.

- [ ] **Step 3: Write `part_stats`**

In `storyforge/animate/asset_check.py`:

```python
@dataclass(frozen=True)
class PartStats:
    """Four numbers describing a piece after cutting, so check_rig measures the CUT RESULT instead of the drawn pose (D-043)."""

    area: int
    area_norm: float   # area / bone_length² — the piece swells when the body swallows a neighbouring limb
    axis_deg: float    # angle between the principal axis of the pixel cloud and the bone direction, 0–90
    spread_norm: float # mean perpendicular distance to the bone segment / bone_length


def part_stats(mask: np.ndarray, bone) -> PartStats:
    """Measure one piece against its bone. An empty piece returns zeros — the caller reports 'empty piece'."""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return PartStats(0, 0.0, 0.0, 0.0)
    (ax, ay), (bx, by) = bone.a, bone.b
    length = math.hypot(bx - ax, by - ay) or 1.0
    pts = np.stack([xs - xs.mean(), ys - ys.mean()]).astype(np.float64)
    if len(xs) > 1:
        _, vecs = np.linalg.eigh(pts @ pts.T)
        vx, vy = vecs[:, -1]  # eigenvector of the largest eigenvalue = principal axis
    else:
        vx, vy = 1.0, 0.0
    dot = abs(vx * (bx - ax) + vy * (by - ay)) / length
    axis_deg = math.degrees(math.acos(min(1.0, dot)))
    perp = rig_mod.segment_distance(xs.astype(np.float32), ys.astype(np.float32), bone.a, bone.b)
    return PartStats(int(len(xs)), len(xs) / (length * length), axis_deg, float(perp.mean()) / length)
```

Add `import math`, `from dataclasses import dataclass` and `import numpy as np` at the top of the file if missing (`rig_mod` is already imported).

- [ ] **Step 4: Run the tests**

```bash
pytest tests/test_asset_check.py -q -k part_stats
```

Expected: PASS.

- [ ] **Step 5: Replace the end of `check_rig`**

In `AssetCheckCfg`, drop the two old fields and add four new ones:

```python
    # Measure the CUT RESULT (D-043) instead of D-040's limb_gap_min_frac/limb_touch_max_frac, which were two
    # indirect measurements and had to be patched twice. Thresholds calibrated on 4 real rigs in Task 5.
    part_area_min: float = Field(gt=0, default=0.05)
    part_area_max: float = Field(gt=0, default=3.0)
    part_axis_max_deg: float = Field(ge=0, le=90, default=40.0)
    part_spread_max: float = Field(gt=0, default=0.45)
```

Remove `limb_gap_min_frac` and `limb_touch_max_frac` from `AssetCheckCfg` and from `config/style.yaml` if present there.

Remove `gap_pairs` and `touch_pairs` from `BodyCfg` and from all 4 bodies in `config/rig.yaml`.

Replace the last two blocks of `check_rig` (from `for b1, b2 in body.gap_pairs:` to the end) with:

```python
    bones = rig_mod.bones_from(body, keypoints, (w, h))
    r = max(3, round(cut.ink_radius_px * w / 1024))
    ink = rig_mod.ink_mask(rgba, a, r, cut.ink_contrast)
    masks = rig_mod.geodesic_partition(a, bones, ink, cut.ink_penalty)
    for name, bone in bones.items():
        st = part_stats(masks[name], bone)
        if st.area == 0:
            reasons.append(f"part {name} has no pixels after cutting — wrong keypoints or the rig is missing a limb")
            continue
        if not cfg.part_area_min <= st.area_norm <= cfg.part_area_max:
            reasons.append(
                f"part {name} area {st.area_norm:.2f}× (bone length)² outside "
                f"[{cfg.part_area_min}, {cfg.part_area_max}] — limb swallowed, or the piece swallows a neighbouring limb"
            )
        if st.axis_deg > cfg.part_axis_max_deg:
            reasons.append(f"part {name} principal axis off by {st.axis_deg:.0f}° > {cfg.part_axis_max_deg:.0f}° from the bone direction")
        if st.spread_norm > cfg.part_spread_max:
            reasons.append(f"part {name} spread {st.spread_norm:.2f}× bone length > {cfg.part_spread_max} — piece does not hug the bone")
    return reasons
```

Change the `check_rig` signature to add the last parameter `cut: CutCfg`, and update the docstring to match. Delete `_gap_fraction` and `boundary_touch_fraction` together with their tests.

- [ ] **Step 6: Fix every call to `check_rig`**

```bash
grep -rn "check_rig(" storyforge/ tests/ scripts/
```

Each call gets the argument `load_rig().cut` (or `rcfg.cut` if already in scope).

- [ ] **Step 7: Run everything, then calibrate the thresholds on real rigs**

```bash
pytest tests/ -q && ruff check storyforge/
```

```bash
PYTHONUTF8=1 python scripts/measure_assets.py co-be-quang-khan-do-gems-01 --fmt vertical --json out/measure-cut-v0.json
```

Expected: all 4 rigs `ok: true`. If a rig fails because a threshold is too tight, loosen it in `config/style.yaml` and record the value and the reason in `docs/DECISIONS.md` entry D-043.

- [ ] **Step 8: Commit**

```bash
git add storyforge/animate/asset_check.py storyforge/core/config.py config/style.yaml config/rig.yaml tests/test_asset_check.py
git commit -m "check_rig measures the cut result, drop gap_pairs/touch_pairs

D-040 measured the background strip between two limbs and the shared boundary after partition — two indirect measurements
that had to be patched twice. Measure what is needed directly: each bone yields a non-empty piece, area relative to bone length,
principal axis matching the bone direction, pixels hugging the bone segment."
```

---

### Task 4: `CUT_VERSION` and `prompt_sha1` for rigs

**Files:**
- Modify: `storyforge/produce/gems_assets.py`
- Test: `tests/test_gems_assets.py`

**Interfaces:**
- Consumes: `gems_assets.ANCHOR_VERSION`, `gems_assets.load_rig_asset`, `gems_assets._rig_from_meta`.
- Produces: `gems_assets.CUT_VERSION: int` (starts at `1`); `rig.json` gains keys `cut_version` and `prompt_sha1`.

- [ ] **Step 1: Write tests**

```python
def test_rig_cache_misses_when_cut_version_or_prompt_changes(tmp_path, monkeypatch):
    """rig.json is keyed on raw_sha1 + anchor_version + cut_version + prompt_sha1. Before 2026-09-23
    the prompt was NOT in the key, so editing text in POSE_BY_BODY with the old image still present still accepted the cache."""
    from storyforge.produce import gems_assets as ga

    d = _fake_rig_on_disk(tmp_path, "co-be", "humanoid")
    assert ga.load_rig_asset("co-be", "humanoid", tmp_path, "slug") is not None

    meta = json.loads((d / "rig.json").read_text(encoding="utf-8"))
    meta["cut_version"] = ga.CUT_VERSION - 1
    (d / "rig.json").write_text(json.dumps(meta), encoding="utf-8")
    assert ga.load_rig_asset("co-be", "humanoid", tmp_path, "slug") is None

    meta["cut_version"] = ga.CUT_VERSION
    meta["prompt_sha1"] = "deadbeef"
    (d / "rig.json").write_text(json.dumps(meta), encoding="utf-8")
    assert ga.load_rig_asset("co-be", "humanoid", tmp_path, "slug") is None
```

`_fake_rig_on_disk` is a new helper in `tests/test_gems_assets.py` — write it right above the test, building exactly the set of files `load_rig_asset` demands (`rig.raw.png`, `rig.png`, `rig.json`, and the `rig` key in `manifest.json`):

```python
def _fake_rig_on_disk(root: Path, char: str, body: str) -> Path:
    """Minimal set of files for load_rig_asset to accept the cache: raw + keyed png + rig.json + manifest."""
    from storyforge.core.config import load_rig
    from storyforge.produce import gems_assets as ga

    d = root / char
    d.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (64, 64), (200, 150, 60, 255)).save(d / "rig.raw.png")
    Image.new("RGBA", (64, 64), (200, 150, 60, 255)).save(d / "rig.png")
    kps = {k: [0.5, 0.5] for k in load_rig().bodies[body].keypoints}
    (d / "rig.json").write_text(json.dumps({
        "body": body, "facing": "right", "raw_sha1": ga._sha1_8(d / "rig.raw.png"),
        "anchor_version": ga.ANCHOR_VERSION, "cut_version": ga.CUT_VERSION, "prompt_sha1": "cafe1234",
        "keypoints": kps, "mouth_center": [0.5, 0.6], "mouth_width": 0.2,
    }), encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"rig": {"attempts": 1, "ladder_step": 0}}), encoding="utf-8")
    return d
```

Compare with the existing `ANCHOR_VERSION` cache test (`grep -n "anchor_version" tests/test_gems_assets.py`) and adjust if `load_rig_asset` demands any further key.

- [ ] **Step 2: Run the tests and see them fail**

```bash
pytest tests/test_gems_assets.py -q -k cut_version
```

Expected: FAIL, `has no attribute 'CUT_VERSION'`.

- [ ] **Step 3: Add the two keys**

In `gems_assets.py`, next to `ANCHOR_VERSION`:

```python
CUT_VERSION = 1
"""Version of the limb CUTTER (rig.geodesic_partition + check_rig thresholds). Written into rig.json/manifest;
bumping it makes every old rig cache-miss by itself in `load_rig_asset` — same pattern as ANCHOR_VERSION. v1 = D-043."""
```

Tier-0 prompt hash function:

```python
def rig_prompt_sha1(look: str, body: str, gems: GemsStyleCfg, palette: PaletteDef) -> str:
    """sha1 of the TIER-0 rig prompt (no ladder/note). Editing text in POSE_BY_BODY or style.yaml makes
    old rigs cache-miss by themselves, no need to delete assets/chars/ by hand — same pattern as the `prompt_sha1` D-041 set
    for mouth_suffix. Before 2026-09-23 rigs were keyed only on raw_sha1 + anchor_version, so changing the prompt
    did not invalidate the cache."""
    return hashlib.sha1(rig_prompt(look, body, gems, palette).encode()).hexdigest()[:16]
```

In `RigAsset.meta()`, add two keys:

```python
        return {
            "anchor_version": ANCHOR_VERSION,
            "cut_version": CUT_VERSION,
            "prompt_sha1": self.prompt_sha1,
            "keypoints": {k: list(v) for k, v in self.keypoints.items()},
            "mouth_center": list(self.mouth_center),
            "mouth_width": self.mouth_width,
        }
```

`RigAsset` gains the field `prompt_sha1: str = ""`.

In `load_rig_asset`, right below the `anchor_version` check:

```python
    if m.get("cut_version") != CUT_VERSION:
        log.warning("rig %s: cut_version %s ≠ %d → not accepting cache", char, m.get("cut_version"), CUT_VERSION)
        return None
```

`load_rig_asset` does not have `look`/`gems`/`palette` yet so it cannot compute `prompt_sha1`; add an optional parameter `want_prompt_sha1: str | None = None` and check it when given:

```python
    if want_prompt_sha1 is not None and m.get("prompt_sha1") != want_prompt_sha1:
        log.warning("rig %s: prompt_sha1 mismatch → prompt changed, not accepting cache", char)
        return None
```

In `generate_rig`, where `load_rig_asset(char, body, chars_root, slug)` is called, also pass `rig_prompt_sha1(look, body, gems, palette)`, and assign `prompt_sha1` to `RigAsset` when building it.

- [ ] **Step 4: Run everything**

```bash
pytest tests/ -q && ruff check storyforge/
```

- [ ] **Step 5: Commit**

```bash
git add storyforge/produce/gems_assets.py tests/test_gems_assets.py
git commit -m "rig cache key also includes cut_version and prompt_sha1

Changing the cutter or the text in POSE_BY_BODY must make old rigs cache-miss by themselves instead of requiring
assets/chars/ to be deleted by hand. Before this, rigs were keyed only on raw_sha1 + anchor_version."
```

---

### Task 5: Natural-pose prompt, and a MEASUREMENT step to decide V1 or V2

This is the decision task, and it costs image generation money. The threshold was fixed **before measuring**: fallback > 30 % of bones means take V2.

**Files:**
- Modify: `storyforge/produce/gems_assets.py` (`POSE_BY_BODY`)
- Modify: `config/style.yaml` (`ladders.rig`)
- Create: `scripts/measure_cut.py`
- Modify: `docs/DECISIONS.md`

**Interfaces:**
- Consumes: `gems_assets.generate_rig`, `asset_check.check_rig`, `rig.build_puppet`.
- Produces: `scripts/measure_cut.py` printing a `char × bone → pass/fail + reason` table, and the overall share of failing bones.

- [ ] **Step 1: Write `scripts/measure_cut.py`**

```python
"""Measure limb-cut quality on real rigs: run geodesic_partition then check_rig for each character,
print a table of which bones fail and why. Used at the D-043 decision step between V1 (arms fully down) and V2 (A-pose ~15°)
— threshold fixed in advance: fallback > 30 % of bones means take V2.

    python scripts/measure_cut.py <chars_root>/<slug> [--json out/measure-cut.json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from storyforge.animate import asset_check
from storyforge.core.config import load_rig, load_style


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("chars_dir", type=Path, help="assets/chars/<slug>")
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()

    rcfg = load_rig()
    acfg = load_style().styles["gems-cutout"].asset_check
    rows, total, bad = [], 0, 0
    for d in sorted(p for p in args.chars_dir.iterdir() if (p / "rig.json").exists()):
        meta = json.loads((d / "rig.json").read_text(encoding="utf-8"))
        body_name = meta["body"]
        body = rcfg.bodies[body_name]
        kps = {k: tuple(v) for k, v in meta["keypoints"].items()}
        reasons = asset_check.check_rig(d / "rig.raw.png", d / "rig.png", kps, body, acfg, rcfg.cut)
        total += len(body.bones)
        bad += sum(1 for r in reasons if any(b in r for b in body.bones))
        rows.append({"char": d.name, "body": body_name, "bones": len(body.bones), "reasons": reasons})
        print(f"{d.name:10s} {body_name:14s} {len(reasons):2d} reasons")
        for r in reasons:
            print(f"    {r}")
    frac = bad / total if total else 0.0
    print(f"\nbones failing: {bad}/{total} = {frac:.0%}  (D-043 decision threshold: > 30 % means take V2)")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"rows": rows, "bad": bad, "total": total, "frac": frac},
                                        ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Measure the baseline on the EXISTING rigs (spread pose)**

```bash
PYTHONUTF8=1 python scripts/measure_cut.py assets/chars/co-be-quang-khan-do --json out/measure-cut-spread.json
```

Write the number down. This is the baseline: the spread pose must give a **low** failure share (ideally 0 %). If it is already high then the cutter or the thresholds are wrong — go back to Task 2/3, do **not** generate new images.

- [ ] **Step 3: Back up the current rigs**

```bash
cp -r assets/chars/co-be-quang-khan-do assets/chars/co-be-quang-khan-do.spread-backup
```

- [ ] **Step 4: Write `POSE_BY_BODY` variant V1 (arms fully down)**

In `gems_assets.py`:

```python
# Rig pose (D-043): natural, arms NOT spread. The condition for geodesic_partition to cut is no longer
# "a background strip between limb and body" but "a continuous dark ink line separating limb from body".
POSE_BY_BODY = {
    "humanoid": "standing upright, full body, three-quarter view facing RIGHT, both arms HANGING NATURALLY along the body, legs standing normally and moderately close together; where each arm touches the body there must be ONE CLEARLY VISIBLE CONTINUOUS DARK INK LINE separating the arm from the body, and one continuous dark ink line separating the two legs; no arm or leg covering the face",
    "humanoid_robe": "standing upright, full body, three-quarter view facing RIGHT, both arms HANGING NATURALLY along the body; the dress/long robe covers the legs completely as one continuous piece down to near the ankles, both feet visible below the hem; where each arm touches the body there must be ONE CLEARLY VISIBLE CONTINUOUS DARK INK LINE separating the arm from the body and from the dress; no arm covering the face",
}
```

Keep the other bodies (`quadruped`, `bird`) unchanged if they are not in `POSE_BY_BODY` — check with `grep -n "POSE_BY_BODY" -A 8 storyforge/produce/gems_assets.py`.

Rewrite `ladders.rig` in `config/style.yaml`:

```yaml
      rig: ["", "draw a HEAVIER dark ink line where the arms touch the body and between the legs, so the boundary of each part is clearly visible", "keep the character unchanged, only move both arms slightly away from the body so a narrow background gap shows between arm and body", "simplest possible shape, no props, arms and legs clearly separated"]
```

- [ ] **Step 5: Generate V1 for 4 characters and measure**

```bash
rm -rf assets/chars/co-be-quang-khan-do
PYTHONUTF8=1 python scripts/render_one.py examples/co-be-quang-khan-do-gems.json --format horizontal --lang vi --stub-voice
PYTHONUTF8=1 python scripts/measure_cut.py assets/chars/co-be-quang-khan-do --json out/measure-cut-v1.json
cp -r assets/chars/co-be-quang-khan-do assets/chars/co-be-quang-khan-do.v1
```

- [ ] **Step 6: Generate V2 (A-pose ~15°) and measure**

Change `POSE_BY_BODY` to variant V2 — like V1 but replace the phrase "HANGING NATURALLY along the body" with:

```
both arms hanging naturally, held about 15 degrees away from the body — a narrow background gap visible between wrist and body
```

```bash
rm -rf assets/chars/co-be-quang-khan-do
PYTHONUTF8=1 python scripts/render_one.py examples/co-be-quang-khan-do-gems.json --format horizontal --lang vi --stub-voice
PYTHONUTF8=1 python scripts/measure_cut.py assets/chars/co-be-quang-khan-do --json out/measure-cut-v2.json
```

- [ ] **Step 7: Decide by the numbers, not by feel**

```bash
PYTHONUTF8=1 python -c "
import json
for v in ('spread','v1','v2'):
    d = json.load(open(f'out/measure-cut-{v}.json', encoding='utf-8'))
    print(f'{v:6s} bones failing {d[\"bad\"]}/{d[\"total\"]} = {d[\"frac\"]:.0%}')
"
```

V1 ≤ 30 % → keep V1. V1 > 30 % → set `POSE_BY_BODY` back to V2, delete `assets/chars/co-be-quang-khan-do`, regenerate, and keep V2.

- [ ] **Step 8: Record the result in `docs/DECISIONS.md`**

Add to the end of entry D-043:

```markdown
**Measurement results 2026-09-23 (4 real rigs of co-be-quang-khan-do):**

| variant | bones failing |
|---|---|
| spread pose (old baseline) | … |
| V1 arms fully down | … |
| V2 A-pose ~15° | … |

Decision: **V…**. Reason: …
```

Fill in the real numbers, do not leave ellipses.

- [ ] **Step 9: Remove the backup and commit**

```bash
rm -rf assets/chars/co-be-quang-khan-do.spread-backup assets/chars/co-be-quang-khan-do.v1
git add storyforge/produce/gems_assets.py config/style.yaml scripts/measure_cut.py docs/DECISIONS.md
git commit -m "draw rigs in a natural pose, variant decided by measurement

POSE_BY_BODY drops the spread-arms requirement and instead demands a dark ink line separating limbs from body — that is the
condition geodesic_partition really needs. The old ladders.rig escalated towards spreading even further, against
the goal, so it is rewritten. Measurement results on 4 real rigs are recorded in D-043."
```

---

### Task 6: Vision polygon fallback

Done last: only Task 5 tells how often it needs to run. If Task 5 gives 0 % failing bones, this task must still be done — it is the safety net for later tales, but may be kept lean.

**Files:**
- Modify: `storyforge/produce/gems_assets.py`
- Modify: `storyforge/animate/rig.py` (`geodesic_partition` accepts frozen pieces)
- Test: `tests/test_gems_assets.py`, `tests/test_rig.py`

**Interfaces:**
- Consumes: `LLM.generate_json`, `gems_assets.rig_anchor` (pixel prompt pattern + `{x, y}`).
- Produces:
  - `gems_assets.limb_polygon_schema(bones: list[str]) -> dict`
  - `gems_assets.ask_limb_polygons(vision: LLM, raw_path: Path, bones: list[str]) -> dict[str, list[tuple[float, float]]]` — coordinates normalised 0–1.
  - `rig.geodesic_partition(..., frozen: dict[str, np.ndarray] | None = None)` — settled pieces neither take more pixels nor give any up.

- [ ] **Step 1: Write a test for frozen pieces**

```python
def test_geodesic_respects_frozen_piece():
    """A piece settled by a vision polygon neither takes more pixels nor gives any up; only the remaining pixels
    run the geodesics."""
    from storyforge.animate import rig as rig_mod

    alpha = np.ones((40, 60), dtype=bool)
    frozen_a = np.zeros_like(alpha)
    frozen_a[:, :20] = True
    bones = {
        "a": rig_mod.Bone("a", None, (5.0, 20.0), (15.0, 20.0), 0, 1.0),
        "b": rig_mod.Bone("b", None, (40.0, 20.0), (55.0, 20.0), 1, 1.0),
    }
    m = rig_mod.geodesic_partition(alpha, bones, np.zeros_like(alpha), 40.0, frozen={"a": frozen_a})
    assert (m["a"] == frozen_a).all()
    assert m["b"].sum() == alpha.sum() - frozen_a.sum()
```

- [ ] **Step 2: Run the tests and see them fail**

```bash
pytest tests/test_rig.py -q -k frozen_piece
```

Expected: FAIL, `geodesic_partition() got an unexpected keyword argument 'frozen'`.

- [ ] **Step 3: Let `geodesic_partition` accept `frozen`**

```python
def geodesic_partition(
    alpha: np.ndarray, bones: dict[str, Bone], ink: np.ndarray, ink_penalty: float,
    frozen: dict[str, np.ndarray] | None = None,
) -> dict[str, np.ndarray]:
    """... (keep the old docstring, add:)
    `frozen` = pieces settled by vision polygons (the D-043 fallback): they keep their own pixels,
    and only the rest of alpha runs the geodesics."""
    frozen = frozen or {}
    taken = np.zeros_like(alpha)
    for m in frozen.values():
        taken |= m & alpha
    free = alpha & ~taken
    step = (1.0 + ink_penalty * ink).astype(np.float32)
    names = [n for n in bones if n not in frozen]
    out = {n: (m & alpha) for n, m in frozen.items()}
    if names and free.any():
        cost = np.stack([geodesic_distance(free, bones[n], step) / bones[n].weight for n in names])
        owner = np.argmin(np.nan_to_num(cost, nan=np.inf, posinf=1e30), axis=0)
        for i, n in enumerate(names):
            out[n] = free & (owner == i)
    else:
        for n in names:
            out[n] = np.zeros_like(alpha)
    return out
```

- [ ] **Step 4: Write `ask_limb_polygons`**

In `gems_assets.py`, next to `rig_anchor`:

```python
def limb_polygon_schema(bones: list[str]) -> dict:
    """Each vertex is an {x, y} object WITH NAMED AXES — 2-number arrays make the model return [y, x] for some points
    (D-039, measured on 4 real rigs). Do not switch to arrays even though the schema would be shorter."""
    pt = {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}}, "required": ["x", "y"]}
    poly = {"type": "array", "items": pt, "minItems": 4, "maxItems": 10}
    return {
        "type": "object",
        "properties": {"parts": {"type": "object", "properties": {b: poly for b in bones}, "required": list(bones)}},
        "required": ["parts"],
    }


def limb_polygon_prompt(width: int, height: int, bones: list[str]) -> str:
    """Ask for bounding polygons of each part in PIXELS on a W×H image. Gemini vision returns pixels even when the prompt asks for
    0–1, so ask for pixels outright and normalise ourselves — same pattern as `rig_anchor_prompt`."""
    names = ", ".join(f"{b} ({BONE_VI.get(b, b)})" for b in bones)
    return (
        f"The image is a cartoon character on a flat magenta background, size {width}×{height} pixels "
        f"(origin top-left). For EACH of these parts: {names} — return one polygon of 4–10 vertices TIGHTLY around that "
        f"part only, in order around the perimeter, coordinates in PIXELS. The polygon must not spill into another "
        f"part and must not enclose the whole character. Return numbers only."
    )


def ask_limb_polygons(vision: LLM, raw_path: Path, bones: list[str]) -> dict[str, list[tuple[float, float]]]:
    """Fallback for when the geodesics cut a few bones badly (D-043). Ask only for bones that have ALREADY failed
    check_rig, so money is spent only on rigs that are really broken. Returns coordinates normalised 0–1."""
    with Image.open(raw_path) as im:
        iw, ih = im.size
    data, _ver = vision.generate_json(limb_polygon_prompt(iw, ih, bones), limb_polygon_schema(bones), 0.0, (raw_path,))
    try:
        parts = {b: [(float(p["x"]), float(p["y"])) for p in data["parts"][b]] for b in bones}
    except (KeyError, TypeError, ValueError) as e:
        raise ProviderError(f"limb polygons: bad response {str(data)[:200]!r} — {raw_path.name}") from e
    out: dict[str, list[tuple[float, float]]] = {}
    for b, pts in parts.items():
        if max(max(x, y) for x, y in pts) <= 1:  # the model already returned 0–1
            out[b] = pts
        else:
            out[b] = [(x / iw, y / ih) for x, y in pts]
        if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in out[b]):
            raise ProviderError(f"limb polygon {b} outside the frame — {raw_path.name}")
    return out
```

Add a table of Vietnamese bone names right below `_KP_LABELS` (around line 275 of `gems_assets.py`), same pattern:

```python
# Vietnamese bone names for the fallback polygon prompt (key = bone in config/rig.yaml).
# `_near`/`_far` convention as in _KP_LABELS: `near` = drawn on the RIGHT half of the image (rig faces right).
_BONE_VI = {
    "torso": "body (from hip to neck)", "head": "head", "skirt": "dress/long robe (one piece from hip to hem)",
    "upper_arm_near": "upper arm in the RIGHT half of the image", "forearm_near": "forearm in the RIGHT half of the image",
    "upper_arm_far": "upper arm in the LEFT half of the image", "forearm_far": "forearm in the LEFT half of the image",
    "thigh_near": "thigh in the RIGHT half of the image", "shin_near": "shin in the RIGHT half of the image",
    "thigh_far": "thigh in the LEFT half of the image", "shin_far": "shin in the LEFT half of the image",
    "foot_near": "foot in the RIGHT half of the image", "foot_far": "foot in the LEFT half of the image",
    "body": "body (from shoulder to hip)", "tail": "tail", "wing": "wing", "legs": "legs",
    "front_near": "front leg in the RIGHT half of the image", "front_far": "front leg in the LEFT half of the image",
    "back_near": "back leg in the RIGHT half of the image", "back_far": "back leg in the LEFT half of the image",
}
```

In `limb_polygon_prompt`, use `_BONE_VI` (not `BONE_VI`):

```python
    names = ", ".join(f"{b} ({_BONE_VI.get(b, b)})" for b in bones)
```

- [ ] **Step 5: Wire the fallback into `generate_rig`**

Add two functions to `gems_assets.py`:

```python
def failed_bones(reasons: list[str], bones: list[str]) -> list[str]:
    """Bone names that appear in `check_rig` failure reasons. Match on the prefix 'part <name> '
    so `shin_near` does not wrongly catch a reason for `shin_far`."""
    return [b for b in bones if any(r.startswith(f"part {b} ") for r in reasons)]


def polygons_to_masks(polys: dict[str, list[tuple[float, float]]], size: tuple[int, int]) -> dict[str, np.ndarray]:
    """Polygons normalised 0–1 → bool mask the same size as the rig image."""
    w, h = size
    out: dict[str, np.ndarray] = {}
    for name, pts in polys.items():
        im = Image.new("L", (w, h), 0)
        ImageDraw.Draw(im).polygon([(x * w, y * h) for x, y in pts], fill=255)
        out[name] = np.asarray(im) > 127
    return out
```

Add `import numpy as np` and `from PIL import Image, ImageDraw` at the top of `gems_assets.py` if missing.

In `generate_rig`, right after the existing `check_rig` call (inside the escalation ladder loop, where it decides whether to accept the image or climb a tier), insert:

```python
            body_cfg = load_rig().bodies[body]
            cut_cfg = load_rig().cut
            reasons = asset_check.check_rig(raw_tmp, out_tmp, kps, body_cfg, gems.asset_check, cut_cfg)
            polys: dict[str, list[tuple[float, float]]] = {}
            bad = failed_bones(reasons, list(body_cfg.bones))
            if bad:
                # D-043 fallback: ask for polygons only for bones that ALREADY failed, so money is spent only on rigs
                # that are really broken. An asset, not content screening → not fail closed:
                # if vision fails, ProviderError propagates and drops into the escalation ladder like any asset error.
                log.info("rig %s: %d bones failed (%s) → asking vision for polygons", char, len(bad), ", ".join(bad))
                with Image.open(out_tmp) as im:
                    size = im.size
                polys = ask_limb_polygons(vision, raw_tmp, bad)
                reasons = asset_check.check_rig(
                    raw_tmp, out_tmp, kps, body_cfg, gems.asset_check, cut_cfg, frozen=polygons_to_masks(polys, size)
                )
```

`check_rig` also takes the keyword parameter `frozen: dict[str, np.ndarray] | None = None` and passes it straight down to `geodesic_partition`.

**The polygons must be saved, not just the bone names.** If only the bone list is recorded then `build_puppet` at render time would cut differently from what `check_rig` just approved. Save the polygons themselves (normalised 0–1, cheap, no extra vision call):

- `RigAsset` gains the field `frozen_polys: dict[str, list[tuple[float, float]]] = field(default_factory=dict)`;
- `RigAsset.meta()` adds `"frozen_polys": {b: [list(p) for p in pts] for b, pts in self.frozen_polys.items()}`;
- `build_puppet` also takes `frozen_polys` (normalised 0–1), calls `polygons_to_masks` and passes `frozen=` down to `geodesic_partition`;
- `PuppetCache.get` reads `r.frozen_polys` and passes it into `build_puppet`.

Still failing after the fallback → climb `ladders.rig` as today, unchanged.

- [ ] **Step 6: Run everything**

```bash
pytest tests/ -q && ruff check storyforge/
```

- [ ] **Step 7: Commit**

```bash
git add storyforge/animate/rig.py storyforge/produce/gems_assets.py tests/test_rig.py tests/test_gems_assets.py
git commit -m "fallback: ask vision for polygons only for the bones that cut badly

Runs AFTER cutting and only for bones that fail check_rig, so money is spent only on rigs that are really broken.
Each vertex is an {x, y} object with named axes — 2-number arrays make the model return [y, x] (D-039)."
```

---

## Notes for the implementer

- **Task 1 before everything.** Rule 6 of `CLAUDE.md`: when changing a researched constraint, update `docs/DECISIONS.md` first, not afterwards.
- **Tasks 2–3 run on the EXISTING rigs.** That is the only place a broken cutter shows up before a single cent is spent on image generation. Do not fold them into Task 5.
- **Task 3 is one-way.** Once `gap_pairs`/`touch_pairs` are removed there is no going back to the old `check_rig` without reverting all of Task 2.
- **Do not add scipy or skimage.** They are not in `requirements.txt`; `scipy` is only there by accident because of whisperx. Pillow `MaxFilter`/`MinFilter` and `heapq` are enough.
- **21 s/rig is normal** (measured on the prototype: 2.1 s for one Dijkstra pass covering 200 k pixels, times the number of bones). Cached per character so the price is paid once. If it needs to be faster, run Dijkstra inside each bone's expanded bbox — the result does not change. Do **not** speed it up by lowering resolution.
