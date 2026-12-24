# 3D character mesh licences

This directory does NOT go into git (`.gitignore:30` blocks `assets/cast/base/*.glb`, line 16 blocks `*.png`).
Only this file is committed — it is the record so that the next person can re-download the right assets, not a distribution.

## child_girl.glb

- **Source:** https://kenney.nl/assets/mini-characters — the "Download" button → "Continue without donating"
  downloads `kenney_mini-characters.zip` directly from kenney.nl (not through itch.io).
- **File extracted:** `Models/GLB format/character-female-a.glb` from the zip, renamed to `child_girl.glb`.
- **Author / publisher:** Kenney (www.kenney.nl) — the "Mini Characters" pack (1.0),
  creation date recorded in the pack's `License.txt`: 17-07-2024.
- **Licence:** **CC0 1.0** (Creative Commons Zero) — http://creativecommons.org/publicdomain/zero/1.0/
  The pack's `License.txt` says verbatim: "You can use this content for personal, educational, and
  commercial purposes" and "Support by crediting 'Kenney' or 'www.kenney.nl' (this is not a requirement)".
- **Download date:** 2026-09-28
- **zip sha256:** `9e1d48e6d7b8479ebbe84df71eb5bd8e1b3f0da546dea641890dccc8a02d0999`
- **child_girl.glb sha256:** `8cfcff43460da8b421f2a7fdfb43ec177321cad2746db9497cbf128d5806e2a8`

### Accompanying texture — REQUIRED

This GLB **does not embed its texture**: it references `Textures/colormap.png` by relative path.
Without that file Blender still finishes the import but prints `ERROR: Missing image file`. You must copy
`Models/GLB format/Textures/colormap.png` from the same zip to `assets/cast/base/Textures/colormap.png`.

## kenney_female_b.glb and kenney_female_c.glb

- **Source:** the SAME zip `kenney_mini-characters.zip` as `child_girl.glb` above — not re-downloaded. The zip
  sha256 was re-checked on 2026-09-28 and matches `9e1d48e6…0999`.
- **Files extracted:** `Models/GLB format/character-female-b.glb` → `kenney_female_b.glb` (archetype
  `child_girl`, replaces female-a since D-052) and `character-female-c.glb` → `kenney_female_c.glb` (archetype
  `elder_woman`). Named after the SOURCE, `child_girl.glb` is not overwritten.
- **Licence:** CC0 1.0, as above (the pack's `License.txt`).
- **kenney_female_b.glb sha256:** `2288438e7baf9acc91a870c82dc00d66710bb486592cfc3474ef8ed93a03863a`
- **kenney_female_c.glb sha256:** `3cd9e1b5d6409fce0ba1af617d9e008c3069493185a4c100f49fb99a2626a055`
- They share `Textures/colormap.png` with `child_girl.glb` — compared byte by byte, identical.

**Why female-a is no longer used for the little girl:** Kenney designed `character-female-a` HOLDING CRUTCHES
(the pack's `Previews/character-female-a.png` image). The two bars at the ends of the hands are not packaging
junk but a deliberate assistive device; the pack's `walk` clip swings them like swinging arms, and the story
describes the girl as "red scarf, coarse cloth dress, rattan basket".

## mini_v2/character-male-b.glb (archetype `adult_man`)

- **Source:** https://kenney.nl/assets/mini-characters, version **2.0** (`License.txt` says 07-11-2026); the
  user approved the download and saved it themselves on 2026-12-22. **Licence:** CC0 1.0 (`License.txt` and the pack page).
- **zip sha256:** `add348e98ab9e23d9973c4740ef2c5cceb229c742106aca2d56b30a8f1241bb7`
- **character-male-b.glb sha256:** `81464391ab3291bc78d23c33d5a5313cfab43469285a8e1f02b974aecbd4f943`
- **A SEPARATE DIRECTORY is mandatory:** the `Textures/colormap.png` of version 2.0 differs from version 1.0
  (sha256 `3aba07b3…2f95`); overwriting it would give the little girl and the grandmother wrong colours.

## cube_pets/animal-fox.glb (archetype `wolf`)

- **Source:** https://kenney.nl/assets/cube-pets — downloaded directly from
  `https://kenney.nl/media/pages/assets/cube-pets/44e58e945f-1774520254/kenney_cube-pets_1.0.zip`
  (2,812,444 bytes) on 2026-09-29, the user approved the download beforehand.
- **Author / publisher:** Kenney (www.kenney.nl) — the "Cube Pets" pack (2.0), `License.txt` records the creation
  date 26-03-2026.
- **Licence:** **CC0 1.0**. Checked in TWO places (the Quaternius lesson below): the pack page says "Creative Commons
  CC0", and the site-wide support page (https://kenney.nl/support) says every asset on the asset pages is public
  domain (CC0), with no exceptions stated. `License.txt` in the zip says CC0.
- **zip sha256:** `b3bdc99a2ec92c687b875718c5d01e9231d2711ed0e2845f295b474bb42a1283`
- **Files extracted:** `Models/GLB format/animal-fox.glb` → `cube_pets/animal-fox.glb`, and
  `Models/GLB format/Textures/colormap.png` → `cube_pets/Textures/colormap.png`.
- **A SEPARATE DIRECTORY is mandatory:** the `colormap.png` atlas of Cube Pets is a DIFFERENT file from the Mini
  Characters atlas despite the same name, and both .glb files reference `Textures/colormap.png` by relative path —
  put them in one directory and one of the two gets wrong colours without any error showing.
- **Why a fox and not a dog:** the pack has no wolf; the fox has pointed ears and a bushy tail — the closest to a
  wolf shape. The fur colour is changed to grey via `atlas_cells` (config/cast/wolf.yaml).

## Why Quaternius is NOT used, even though the project docs proposed it

Step 0 of `docs/superpowers/plans/2026-09-24-stage3d-gpu-checklist.md` and the risk table of
`2026-09-24-stage3d-design.md` both say "prefer true CC0 (e.g. Quaternius)". Re-checked on 2026-09-28:

- Quaternius's site-wide licence page (https://quaternius.com/license.html, updated 28/08/2026)
  **is no longer CC0**. It is the "Quaternius Asset License (QAL) v1.0": commercial use allowed and no
  attribution required, **but** Quaternius keeps all intellectual property rights (section 4) and **forbids
  redistributing the assets themselves**, even modified (section 3a).
- The individual pack pages still say `License: CC0`. These two statements conflict and it is unclear which governs.
- In addition, all Quaternius download paths go through itch.io, which currently has a Cloudflare bot
  verification wall.

Kenney is unambiguously CC0, has a canonical URL in the `License.txt` of the pack itself, and downloads directly —
so Kenney was chosen. If Quaternius is ever reconsidered, the licence conflict above must be recorded here.
