# 07 — Motion: why AI video is not used yet

**Conclusion: do not move the pipeline to AI image-to-video.** Intuition says flat art with
little detail is easier for a video model to keep characters consistent. Reality is the opposite — this style is
the *worst* case for AI video.

## Two hard blocks, more important than quality

1. **Veo 3.1 cannot be used for tales with child characters.** Google's documentation states:
   image-to-video, interpolation and reference images only run with
   `personGeneration: allow_adult` — that is, **children are excluded** — and there is no
   `allow_all` path at all for image-to-video. Non-photorealistic animation is not exempt either.
   There is an allowlist request mechanism but it is manual, with no SLA.
2. **This layer is not yet stable enough to build a production line on.** The Sora 2 API shuts down
   24/09/2026. The four latest Wan versions are API only, with no released weights.

## Four technical reasons

| Problem | Detail |
|---|---|
| **The prior is realistic physics** | Video models learn mostly from real footage, so they internalize "real world physics". Animation **deliberately violates physics**. The model either suppresses exaggeration to get smoothness, or collapses under stylistic variation |
| **Line boil** | A hard black ink line either lands on exactly the same pixel in the next frame, or **visibly jitters**. Flat art has **nowhere to hide** differences between frames |
| **Color crawl** | Large flat color areas are the harshest surface for noise — a tiny hue shift shows as flicker. An ivory paper background filling a 1080×1920 frame is the largest flat area possible |
| **Drift toward realism** | Lightricks itself notes in the LTX documentation that the model "can start in the right style and then drift toward photorealism", recommending clips of 2–4 seconds and adding a "not photorealistic" negative. That is the vendor saying up front that the model will add volume on its own |

Also: **smooth is wrong.** Even when technically successful, the model produces smoothly interpolated
motion. The two-color print aesthetic reads as it does partly thanks to held poses and cutting rhythm.

And on resolution: 1080×1920 is needed, but every model fine-tuned for 2D animation is
open source, needs a rented GPU, targets Japanese anime, and tops out at 720p.

---

## In return: this style gives us what AI video is trying to simulate

Every character-consistency feature of video models is an effort to **approximate** what we already have
for free: reusing exactly the same PNG file.

And because the palette is **closed** — black, one spot color, ivory paper — we can **separate layers with pure
color thresholds** in Pillow or OpenCV. No matting model, no chroma
key, fully repeatable. Watercolor art does not allow that.

## The deterministic animation path (phase 2)

| Tool | Headless Linux | Used for | Caveats |
|---|---|---|---|
| **python-lottie** | ✅ pure Python | Build motion in code, export straight to MP4/WebM/PNG | **Vector, so lines are preserved mathematically — boil is 0 by design.** Video export also needs `cairosvg`, `opencv` |
| Remotion | ✅ Node + headless Chrome | Build with React | ⚠️ source-available, not open source — free for individuals and organizations ≤3 people |
| Synfig CLI | ✅ separate package from the GUI | Vector cutout with real bones | Unclear whether it runs without X11 — must be tried in a container |
| **Rhubarb Lip Sync** | ✅ Linux CLI | Lip-sync | **Works for Vietnamese** via `--recognizer phonetic`, which is language independent. 9 mouth shapes A–F + G, H, X |
| ffmpeg multi-layer overlay | ✅ | Multi-layer parallax, 2.5D depth | Each layer's coordinates are expressions in `t` |
| Blender headless | ✅ | A real multiplane camera | Use Cycles or Workbench to be safe |
| Rive | ❌ | — | **No official headless render path.** Rejected |

There is no mature Python library for Spine-style 2D bones running server side —
but **none is needed**. With flat cutout art, a "joint" is just a rotation
around a pivot; nesting layers in python-lottie is enough.

**Done (2026-09-22, D-037; fps updated 2026-09-24, D-042):** neither python-lottie nor Synfig is used —
the rig is our own numpy + Pillow code (`animate/rig.py`, `motion.py`, `puppet_render.py`): one rig image per character,
keypoints from Gemini vision, Voronoi by bone, affine FK, PNG sequences at exactly `render.fps` (25 fps 1:1 — D-042,
previously 12 fps with frames held "on twos"); ffmpeg only overlays and does the camera. The "smooth is wrong" above applies to
AI interpolation; cutout motion with held poses is still true to the style — only the frame holding at an off-fps cadence is gone.

## But do not do it now

*(History — done earlier than planned because the real render showed that characters standing still are unwatchable.)*

Deterministic animation is the right upgrade, not the first build. Still images plus
Ken Burns are enough to answer the only question that matters in the first two months: **does anyone watch**.
Building a whole animation line before knowing that is optimizing in the wrong place.

Put it at week 8 onward, after the daily report has shown which videos hold viewers —
then animate exactly those scene types first.

When doing it, image cost rises moderately: only scenes with motion need layer separation, about
5 of 15 scenes, that is ~5 extra calls per tale — around **7 USD/month**. The cost of motion
is nearly zero, compared with 0.10–0.40 USD per second of AI video.

## Where AI video still deserves a place

Elements that are **not characters**, where line jitter does not show or even helps:
drifting clouds, water surfaces, fire, falling leaves, smoke. Generate them separately as elements on a green screen, key them out,
and layer them onto deterministic scenes. Clips of 2–4 seconds, cheap, and the flat-area problem does not apply to
a small moving element.

## If you want to verify for yourself

A bounded experiment of ~20 USD: feed three real frames through **Kling 3.0 Pro**
(0.112 USD/second, accepts both `start_image_url` and `end_image_url`) and **Luma Ray3.2**
(up to 16 keyframes per clip), at 3–5 seconds, **supplying both the first and last frame** so the model
only has to interpolate — the most tightly constrained mode and the best chance.

Score exactly two things: whether the ink lines jitter, and whether the spot color drifts in hue.

**Do not start with Veo** — policy will block you before you can evaluate anything.
