# The 3D workshop (`storyforge/toon/workshop.py`)

Each shot is built ENTIRELY in Blender: people, props, background and camera share one space. So feet touch the real ground, arms wrap
properly around objects, and when the camera moves the background really moves. The old way (`solids3d.py`: 3D people pasted onto SVG backgrounds) is kept for films already made.

## Common conventions

- The unit is a PART: the farmer is 10 tall (without the conical hat), the ogre 15, the horn tips 18. X to the right, Y away from the camera, Z up. The ground is `z = 0`.
- `heading` (degrees): 0 faces the camera (−y), 90 faces right (+x), −90 left, 180 has its back turned. Left/right in joint names are the character's OWN.
- Code in `storyforge/toon/bl/` and `scripts/shots/` runs inside Blender: it does not import `storyforge` and does not read `config/`.
- **Every frame is a pure function of the second `t`.** No state is kept between frames: frames are rendered in parallel, out of order.
  For lag (ears, shirt hems) use `timing.lagged`; to overshoot the target use `timing.bounce`.
- Mesh names are permanent: under the same name, the vertex count and face list must not change between frames. An object not built in this frame hides itself.
- Two-tone flat color (`cel`), ink outline (`outline`). No images, no texture, no soft shading. Cast shadows are color patches on the ground (`cast_shadow`, `flat_patch`).

## Files

| File | Job |
|---|---|
| `bl/solids.py` | `cel` material, the shot's lights `set_lights(...)`, shapes `ellipsoid` `tube` `add_box` `flat_patch` `cast_shadow` `build_mesh`, two-segment elbow `elbow` |
| `bl/timing.py` | `time_marks` and its easings (`smooth`, `dash`, `bounce`, `windup`…), `smooth_step`, `lagged`, `foot_step` |
| `bl/run_shot.py` | the runner; the `ShotStage` class each shot receives: `brow` (places the camera), `sun`, `sky_color`, `mouth(shoulder, t)` (`shoulder` is the character id), `length`, `lines` |
| `bl/ogre.py`, `bl/farmer.py` | the two characters; every pose goes through one function `draw(S, **pose_args)` that returns the anchor points (world coordinates) |
| `bl/village.py` | village map, sun compass, palette, background shapes |
| `scripts/shots/<shot id>.py` | one shot: `def perform(S, t)` |
| `scripts/shots/_*.py` | parts shared by a few shots (for example the fist) |

## One shot

```python
from solids import *
from timing import time_marks
import farmer, ogre, village

def perform(S, t):
    S.camera((0, -70, 5), (0, 0, 9), 18)   # place the camera BEFORE building objects: line thickness is computed from the frame size
    ...
```

`S.lines` holds the lines spoken in the shot: `{a, b, caption, shoulder, wav, vis}` (start, end, text, character id, voice file, lip-sync shapes) counted from the start of the shot, taken from the approved storyboard. `S.length` is the number of seconds.

## Running

First record the film being built in `examples/storyboards/workshop.json` (template in `examples/README.md`). Give every film its own `dir`: shot code then lives in `scripts/shots/<dir>/` and output in `out/workshop/<dir>/`, so two films can both have a `c1`. `examples/` and `scripts/shots/` exist only locally, not in git (D-081).

`python -m storyforge.toon.workshop c15 --inspect 9` produces a contact sheet at `out/workshop/c15/inspect.png`; `--at 0.4,0.9` for exact seconds; `--clip` produces
an mp4 with sound; `--clip --full` is 1920×1080; `--file x.py` to try a sample. Frames the GPU shades wrong are detected with a small comparison copy and rendered again.
Blender sometimes hangs completely on the GPU: 30 seconds without a new frame and it is killed and rebuilt. One Blender runs at a time (D-088): more is faster
(measured: 1, 2, 3, 4 processes give 59, 91, 108, 68 frames/minute) but long queues at two reset the GPU. A GPU reset during a render stops it at once; do not retry, report it. While rendering do not edit shared files in `bl/` or `scripts/shots/_*.py`: old frames expire and the running job breaks.
`--film` assembles the whole film: it refuses if any shot is missing frames or has frames older than the code.
Changing code makes old frames expire. Runs started side by side wait for each other in one queue.
`--clip` works only once the crew has signed the look; before that use `--at` or `--inspect`. `--clip --full` first sends four preview frames through the moderation filter and stops if one is flagged:
redraw the pose, or go on with `--despite "<why it is innocent>"`. The answer is kept in `early-check.json` until the shot's code changes. This is not G1.

## Playback pacing

`examples/storyboards/<film>-timing.json`: `{"": 1.15, "c61": 1.08}` is the speed-up factor for the whole film and per shot (D-079). Code in `scripts/shots/`, the `-marks.json` files
and every table in `scripts/tieng_<film>.py` are written in **acting-time seconds**; `shot_table()`, `--at`, subtitles and output files count in **on-screen seconds**. Changing a factor expires the frames.

## Transitions

`dissolves` in `examples/storyboards/workshop.json` lists `[previous, next, frames, kind]`; joins that are not listed are hard cuts. None of them changes the length of the film.
Kinds: `head` (the next shot fades in over the frozen last frame), `tail` (the previous shot fades into the next shot's first frame), `wipe` (soft wipe, left to right),
`iris` (iris closing one shot and opening the next; `""` instead of a shot id means the start or the end of the film; an optional fifth item `[x, y]` moves the centre, `[0.5, 0.5]` is the middle). The covered frames still play: keep them clear of important action.

## Pitfalls when assembling the whole film

- A dissolve frame must keep the same color type (RGBA) as a rendered frame: if the type changes mid-sequence, ffmpeg resets the filters and the film is cut short without reporting an error. `assemble_film` counts frames and reports at once if any are missing.
- Inspecting a sparse grid does not show one-frame glitches. Scan the whole sequence: open any frame that differs sharply from both neighbors while the two neighbors are alike (intentional shaking such as c10, c23 also shows up).
- `time_marks(…, "bounce")` over a span under 0.3 seconds can overshoot the target in exactly one frame.
- A water drop next to a fang reads as drool; seen head-on, do not let the drop fall across the belly.
