# Design: cutting limbs by geodesic distance with outline barriers, rig drawn in a natural pose

Date: 2026-09-23. Status: approved through brainstorming, awaiting an implementation plan.
Replaces §2.2 (rig pose), §2.3 (partition) and §2.4 (`check_rig`) of
`2026-09-22-rig-cutout-animation-design.md`; the rest of that spec stays.

In parallel with `2026-09-23-motion-grounding-design.md` (spec B). This spec changes `animate/rig.py`,
`animate/asset_check.py`, `produce/gems_assets.py`, `config/style.yaml` (block
`styles.gems-cutout`), `config/rig.yaml` (new `cut` block, delete `gap_pairs`/`touch_pairs`). The only
overlap with spec B is `config/rig.yaml`, in different keys.

**Reverses an old decision.** D-040 settled that the rig must be drawn with limbs spread apart so it can be cut, and
`check_rig` measures that separation. This spec drops both. `docs/DECISIONS.md` must be updated **before
changing code**, per rule 6 and the convention in `CLAUDE.md`.

## 0. Problem

The drawn pose of the rig is being used as the animation's **rest** pose. `POSE_BY_BODY` requires "both
arms spread FULLY away from the body, angled down about 40 degrees",
while `rig.yaml` sets `poses.standing: {angles: {}}` — no compensation at all. So every animation layer is adding on top of a
posed-for-the-viewer figure. Measured on the real rigs of `co-be-quang-khan-do` (angle from vertical, 2026-09-23):

| character | near arm | far arm | near thigh | far thigh |
|---|---|---|---|---|
| co-be | +41,6° | −48,7° | +38,3° | −60,4° |
| ba | +62.9° | −43.6° | — (dress) | — |
| tho-san | +6,5° | −31,5° | +21,8° | −29,5° |

`co-be` stands with legs spread almost 100° in every frame of every scene.

The spread pose is not a bug — it is what lets `rig.partition()` cut the limbs. `partition()`
assigns each pixel to the nearest bone by point-to-segment distance divided by `weight`. With the arm hanging close to the body,
arm pixels are nearer the `torso` segment (weight 1.6) than the `upper_arm` segment, and the torso swallows the
arm. To get a natural-pose rig, the cutter must change first.

An angle-compensation table in software (keep the spread image, rotate back to natural when building the puppet) was considered and
**rejected** — see "Rejected approaches".

## 1. Goals

- The rig is drawn in a **natural pose**, and the rest pose on screen is that pose.
- The cutter separates limbs even when a limb **touches the body**.
- The cutter **degenerates exactly to the current behaviour** when the image has no outlines, so what
  works now loses nothing.
- No new libraries.
- `check_rig` measures the **cutting result**, not the drawn pose.
- The four real characters of `co-be-quang-khan-do` cut cleanly.

### Out of scope

Finger rigs; separating hair from head; several characters in one rig image; rest-pose angle compensation (rejected).

### Rejected approaches

- **Angle compensation from keypoints** (keep the spread-arm image, measure the drawn angles and rotate limbs to the natural rest pose
  in `build_puppet`). Cheapest, costs no image generation, and because the gems style is flat colour
  with no gradients, rotating a limb doesn't reveal wrong shading. The project owner chose not to go this way after it was
  presented twice; recorded here so it isn't argued again next time.
- **Fixed rest angles in `rig.yaml`**: wrong for off-standard rigs — `tho-san`, drawn with arms at 6.5°,
  would be rotated into arms crossing the body.
- **Absolute brightness threshold to find outlines**: measured broken. With `ba` (pale outlines) a threshold < 70 catches only
  4.3 % and leaves a region swallowing 93 % of the body; with `soi` (grey wolf) a threshold < 100 treats 88 % of the
  wolf as outline. The palette is earth colours; a character may be darker than another character's outline.
- **Quantise to the story palette then cut by colour region**: gives 20–30 large regions per character,
  but colour regions follow **clothing, not bones** — `co-be`'s red hood covers head and
  shoulders, the dress is one region over both thighs.
- **Cut by regions enclosed by outlines**: outlines are **not** closed. After subtracting outlines, the largest
  remaining region still takes 73–98 % of the body in three of four rigs. Outlines work only as a **priced**
  barrier, not as a wall.
- **Body-part map image (image-to-image)**: semantic separation, independent of outlines, but doubles
  image cost per rig and risks geometry drifting between the two generations.
- **Divide each Dijkstra step cost by `weight`**: measured on the prototype, `soi`'s `tail` lost
  all its pixels (0.0 %). Dividing the step cost makes the weight **accumulate with path length** — `body`
  (1.8) spreads at 0.56/step while `tail` (1.0) spreads at 1.0, and over a few hundred pixels body flattens
  the tail. Very different from dividing a Euclidean distance once as the current `partition()` does. See §2.2.

## 2. Changes

### 2.1 Outline detection (`animate/rig.py`)

An outline is a spot **darker than its neighbourhood**, not an absolutely dark spot. Use a black top-hat:

```
lum   = 0.299R + 0.587G + 0.114B, outside alpha counts as 255
close = MaxFilter(r) then MinFilter(r)      # Pillow, same function family dilate() already uses
ink   = alpha ∧ (close − lum > contrast)
```

No new library: `skimage` isn't in the environment, and `scipy` is **not** in
`requirements.txt` (it is only present because whisperx pulls it in) so it can't be relied on. Pillow + numpy are
enough, as `rig.py` already does.

Measured on 4 real rigs with `r = 7`, `contrast = 30`: outlines take 3.8 % (`soi`) – 12.2 % (`co-be`),
0.33–0.37 s per 1024² image. Works on both pale-outlined `ba` and grey `soi` — exactly the two places the absolute
threshold dies.

New config in `rig.yaml`, measured on a 1024 image and scaled by real width like `joint_overlap_px`:

```yaml
cut:
  ink_radius_px: 7
  ink_contrast: 30
  ink_penalty: 40.0     # step cost when crossing an outline pixel
```

### 2.2 Geodesic with barriers, one pass per bone (`animate/rig.py`)

Replaces `partition()`:

For **each** bone `i`, run 8-direction Dijkstra over the alpha pixels:
- sources = pixels on the bone segment (rasterise `from → to`), `d = 0`;
- cost of stepping into pixel `p` = `c × (1 + ink_penalty × ink(p))`, with `c = 1` for the four straight
  directions and `1.414` for the four diagonals;
- **no** weight here.

When all are done, each pixel belongs to the bone with the smallest `d_i / weight_i`.

Separating the two is the important part. The prototype measured 2026-09-23 showed that putting `weight`
into the step cost makes it accumulate with path length, and "big" bones flatten distant small bones —
`soi`'s `tail` went to 0.0 % pixels. Dividing the **final distance** by `weight` is the right geodesic form of
the current Euclidean formula.

The needed consequence: on an image without outlines, `d_i` ≈ Euclidean distance (8-direction chamfer error,
at most ≈ 6 % around 22.5°), so `d_i / weight_i` ≈ exactly the formula running now. **The new cutter
degenerates to the old one.** Boundaries shifting a few pixels is acceptable because `CUT_VERSION` forces a full
re-cut.

Real measured cost: 2.1–2.2 s for **one** Dijkstra pass covering 200–235 k alpha pixels (each pixel
popped exactly once — verified). Times the bone count: ≈ 21 s/rig for the 10-bone `humanoid`, ≈ 15 s for the
7-bone `quadruped`. Each character is cut once then cached, 4 characters ≈ 85 s once for the whole
story. Acceptable; if it later feels slow, speed it up by running Dijkstra only within each bone's
dilated bbox, without changing results.

`dilate(mask, ov)` for joint overlap and `cut_part` stay.

### 2.3 New rig pose (`produce/gems_assets.py`, `config/style.yaml`)

`POSE_BY_BODY` rewritten for a natural pose (exact degree decided by §2.4), with a new requirement
replacing the spread-limbs one: **where an arm touches the body there must be a clearly visible continuous dark ink line separating the two
shapes**. That is the condition §2.2 actually needs.

`styles.gems-cutout.ladders.rig` currently has three rungs, all escalating toward *spreading the arms further*
("move both arms FURTHER from the body", "arms and legs clearly spread"). The exact opposite of the new goal — rewrite
it to escalate toward *clearer separating lines*: heavier outline where the limb touches the body, then arm slightly
away from the body, then the simplest shape.

Changing words in `POSE_BY_BODY` or `ladders.rig` must invalidate old cache by itself. Today **rigs have no
such mechanism**: `load_rig_asset` keys on `raw_sha1` + `ANCHOR_VERSION`, not the prompt, so
editing prompt text while the old image exists still accepts the cache. Extend the `prompt_sha1` that D-041
set up for `mouth_suffix` to rigs: write the `prompt_sha1` of the **rung 0** prompt into `rig.json`; on mismatch,
don't accept the cache.

### 2.4 Measurement step to decide how natural

Not decided by argument. Generate **two variants** for all 4 real characters (`co-be`, `ba`, `soi`,
`tho-san`):

- **V1 — arms fully down, legs standing normally.** Most natural.
- **V2 — A-pose ~15°.** To the eye it still reads as "arms hanging naturally", but the wrist is still ~80 px
  from the body on a 1024 rig, so §2.2 still has a background band to hold on to.

Run both through the new cutter, score with §2.5, record **the fraction of bones needing the §2.6 fallback**.

Decision threshold, fixed before measuring: **fallback > 30 % of bones means take V2.** The result and the real
numbers go into `docs/DECISIONS.md` as a new D.

### 2.5 `check_rig` measures the cutting result (`animate/asset_check.py`, `config/rig.yaml`)

Today `check_rig` measures the *background band between two limbs* (`gap_pairs`) and the *shared boundary after partition*
(`touch_pairs`) — two **indirect** measurements of the real question, "does the cutter produce a
reasonable piece for every bone". D-040 had to patch them twice for measuring wrongly (thighs instead of shins; background
band is the wrong invariant for arm/body pairs).

Measure what is needed directly, after running §2.2. For each bone:

1. **Not empty.** The piece has pixels. (Today `build_puppet` finds this a step later and raises
   `ValueError`; move it into `check_rig` so it becomes a regeneration reason instead of a crash.)
2. **Area within the expected range.** `area / (bone_length²)` is within `[lo, hi]` configured
   per bone type. A torso that swallowed an arm shows here: `torso` bloats, `upper_arm` withers.
3. **Principal axis matches the bone direction.** The angle between the largest eigenvector of the pixel cloud and the
   `from → to` vector is below a threshold. A piece of "arm + a patch of body" has a clearly off axis.
4. **Hugs the bone.** Mean perpendicular distance from pixels to the bone segment, divided by
   `bone_length`, below a threshold.

These four replace `gap_pairs` and `touch_pairs`; those two keys are **removed from `rig.yaml`** along with
`BodyCfg`, and `_gap_fraction` is removed from `asset_check.py`. Thresholds go in `AssetCheckCfg`,
calibrated on the four real rigs of §2.4.

Unrelated checks stay: alpha coverage, touching the frame edge, colour count on the raw image,
keypoints inside alpha.

### 2.6 Polygon fallback (`produce/gems_assets.py`)

Runs **after** cutting and only for bones failing §2.5, so it is a second vision call and costs money
only on rigs that are really broken.

`ask_limb_polygons(vision, raw_path, bones_failed)` asks for an enclosing polygon (4–10 vertices) for each
failed bone, in **pixels** on the W×H image and normalises them itself — same template as `rig_anchor`, because Gemini
vision returns pixels even when the prompt asks for 0–1. Each vertex is an **object `{"x": …, "y": …}` with named axes**,
never a 2-number array: D-039 measured on 4 real rigs that arrays make the model return `[y, x]` for
some points.

Merge: piece = `alpha ∧ polygon`; leftover pixels rerun §2.2 with the settled pieces frozen
(they take no more pixels, and give none up).

Vision error or polygon still failing §2.5 → escalate on `ladders.rig` as now. This is an asset,
not content screening, so it does not fail closed.

### 2.7 Migration (`produce/gems_assets.py`)

Add `CUT_VERSION` (starting at `1`), written into `rig.json` and the manifest next to `ANCHOR_VERSION`.
`load_rig_asset` rejects the cache on mismatch, following the existing pattern — so changing the cutting method makes every old rig
cache-miss by itself, no manual deletion of `assets/chars/`.

The four current rigs are regenerated once with the new pose prompt. That cost was accepted when
choosing this direction.

## 3. Testing

Unit:

- `ink_mask` on a synthetic image: a light rectangle with a 3 px dark outline → the outline is fully caught,
  the interior is not; a **uniformly dark** rectangle without outline → catches nothing (this is the `soi` case).
- Degeneration: image with no outline pixels → §2.2 matches the old `partition()` on ≥ 95 % of pixels
  (differences concentrate on boundaries, since 8-direction chamfer is not exact Euclidean).
- Outline barrier: two touching rectangles with a 3 px dark line between, one bone each → each piece is
  its own rectangle within a few pixels. Remove the line → the barrier has no effect (this is the case that needs
  the fallback).
- Weight does not accumulate: a synthetic `quadruped` rig with a thin `tail` next to a `body` of weight 1.8 →
  `tail` receives pixels, non-zero. This is the regression case for the bug found in the prototype.
- `check_rig` §2.5: a synthetic "arm swallowed by body" piece → fails checks 2 and 3; a correct piece → passes.
- `CUT_VERSION` mismatch → `load_rig_asset` returns `None`.

On real assets (run by hand, not in `pytest` since it needs vision calls):
`python scripts/measure_assets.py co-be-quang-khan-do-gems-01 --fmt horizontal --json out/measure-cut.json --rekey`
for both V1 and V2 of §2.4.

## 4. Order of work

1. `docs/DECISIONS.md`: record the D reversing D-040 **before changing code**.
2. §2.1 + §2.2 + synthetic tests — the new cutter works on the **existing** rigs (spread pose),
   results nearly identical to the old cutter. Prompts untouched.
3. §2.5 new `check_rig`, calibrate thresholds on the four existing rigs.
4. §2.7 `CUT_VERSION`.
5. §2.3 new prompts, §2.4 generate two variants and measure → settle V1 or V2, record in `docs/DECISIONS.md`.
6. §2.6 fallback — last, since only §2.4 tells how often it needs to run.

Steps 2 and 3 keep the new cutter running on old rigs before the prompts change. If the new cutter misbehaves, it
is found there, before a cent is spent generating images.

## 5. Known risks

- **V1 may not be cuttable.** §2.4 will say so with numbers; the fallback is V2 (A-pose ~15°), close to
  the rejected angle-compensation direction but backed by data.
- **Deleting the D-040 machinery is one-way.** After step 3 there is no way back to the old `check_rig` without
  reverting §2.2 too. That is why steps 2 and 3 run on old rigs first — to find out early.
- **21 s/rig.** Accepted because of per-character caching. If it becomes a problem, use per-bone dilated
  bboxes (same results), don't speed it up by lowering resolution.
