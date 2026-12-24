# 06 — Copyright

> This is not legal advice. A lawyer should review it before the channel goes commercial.

## Root principle

The original tales are in the public domain, but **modern translations, character names coined by
film studios and specific character designs are not**. Copyright in a derivative work covers only
the newly added parts, not the public domain underneath.

Grimm died 1859/1863, Perrault 1703, Andersen 1875 — long past life + 70 years.
**The original-language originals are public domain worldwide.**

But: **a modern translation is a separate copyrighted work.** The German text of 1812 is
free; an English translation from 1987 is not.

**Only take from translations made before 1930, or translate from the original yourself, or rewrite from the plot.**

## Free / protected table

| Element | Status | Notes |
|---|---|---|
| Plot, setting, moral | ✅ free | ideas are not protected |
| Generic character roles: mermaid, prince, sea witch, dwarfs | ✅ free | stock characters |
| Traditional names: Cinderella, Snow White, Rapunzel | ✅ free | present in the originals |
| **Glass slipper, pumpkin coach** | ✅ free | **Perrault's, not Disney's** |
| The name "Ariel" for the mermaid | ⚠️ avoid | Andersen gave no name; Ariel belongs to the 1989 film |
| **The seven dwarf names: Doc, Grumpy, Happy, Sleepy, Bashful, Sneezy, Dopey** | ❌ hard block | **Grimm left the seven dwarfs UNNAMED**; these seven names were born in the 1937 film |
| Sebastian, Flounder, Scuttle, Triton, Ursula | ❌ hard block | characters added by the studio in 1989 |
| Red hair + green tail + purple seashell top, *appearing together* | ❌ block | protected design combination; a mermaid with just a green tail is fine |
| Pale blue ball gown in the 1950 Cinderella style, the mice Jaq and Gus | ❌ block | 1950 film |
| Elsa, Anna, Moana, Merida, the Tangled version of Rapunzel | ❌ hard block | original modern characters |

## Six prompt-writing rules

| ID | Rule |
|---|---|
| P-1 | Never mention a film studio name or a studio's character name in a prompt |
| P-2 | Do not write "in the style of [studio]". Use neutral technical descriptions |
| P-3 | Describe characters **by features, not by resemblance to anyone** — "a mermaid with silver-blue hair and a turquoise tail" rather than "red hair, green tail, seashell top" |
| P-4 | Give the seven dwarfs names of your own, or leave them unnamed |
| P-5 | Avoid the color + costume combinations in the table above, even without naming the character |
| P-6 | Titles and thumbnails must not imply sponsorship by a film studio |

**The test for infringement is what the final picture looks like, not the label written in the prompt.**

The machine-readable deny list is in `config/rules/ruleset-v1.yaml`, key `ip_denylist`.

## Vietnamese folk tales — Vietnamese law adds two obligations

Tấm Cám, Sọ Dừa, Thạch Sanh belong to no one and need no permission. But **Article 23 of the
Intellectual Property Law** imposes two obligations that US and European law do not:

1. **Attribute the source**
2. **Preserve the authentic value** of the work

**How to handle it:** every Vietnamese folk tale script must carry a credit line
on screen *and* in the narration:

> "Phỏng theo truyện cổ tích Việt Nam, kể lại cho thiếu nhi"
> (Adapted from a Vietnamese fairy tale, retold for children)

That line both satisfies the attribution obligation and states clearly that this is an adjusted retelling — which also
resolves the tension with the tier B rewrite rules.

Enforced by `ruleset.required_attribution` when `tale.origin == "vn_folklore"`.

## The real trap: modern retellings

*Kho tàng truyện cổ tích Việt Nam* (The treasury of Vietnamese fairy tales) by **Nguyễn Đổng Chi** is still under protection
until around **2034** (the author died 1984, life + 50 years). The editions of the publishers NXB Kim Đồng and NXB Trẻ
are likewise.

**Do not copy wording from any printed edition — rewrite from the plot.**

## Translation is not a way to launder copyright

Translating a modern English retelling into Vietnamese is a **derivative work**, that is, it
infringes the author's translation right. Machine translation does not change that.

Three safe routes: (a) translate from a public domain original, (b) rewrite from the plot — plot
is not protected, (c) buy the rights.

## Background music

There is no public API to check against YouTube Content ID in advance — the Content ID API is only
for partners. **The official, free substitute: the "Checks" step in YouTube's upload
flow**, run before publishing on a video that is still Private.

Process: upload Private → wait for Checks → publish if clean. The result is not a final
verdict but it is the strongest signal available.

The root fix: use the YouTube Audio Library (free, safe with Content ID) or a
library with channel whitelisting.

## Rhubarb Lip Sync

**Rhubarb Lip Sync** — MIT (Daniel Wolf). The binary is called via `subprocess`, not distributed with the repo;
credit it when packaging.

## 3D character meshes (the `--stage3d` path)

`child_girl.glb` is **Kenney "Mini Characters"**, file `character-female-a.glb`, license **CC0 1.0**
(http://creativecommons.org/publicdomain/zero/1.0/), downloaded directly from https://kenney.nl/assets/mini-characters
on 2026-09-28. Attribution is not required; Kenney says plainly "this is not a requirement". Source, sha256 and
the accompanying texture are fully recorded in `assets/cast/base/LICENSES.md`.

The asset itself **does not go into git** (`.gitignore` blocks `assets/cast/base/*.glb` and `*.png`) — the repo keeps only
the record for re-downloading and does not distribute the asset.

**Quaternius was rejected even though project documents once proposed it.** Since 28/08/2026 their site-wide license is
"QAL v1.0", no longer CC0: they keep the intellectual property rights and forbid redistributing assets even when modified, while
individual pack pages still say CC0 — two conflicting statements. Full reasons in `assets/cast/base/LICENSES.md`.
