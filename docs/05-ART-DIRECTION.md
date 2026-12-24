# 05 — Art direction

**Two-color printing in the style of late-20th-century Vietnamese primary school textbooks.**
Black ink lines, a single flat color area, ivory paper background — the visual language of the
1980s–1990s, when offset printing allowed only two colors.

## Why this style

Four reasons, only one of which is aesthetic.

1. **Policy safety.** Every provider tightens sharply as realism increases, and child
   characters are where it tightens most. Flat drawing takes us as far from that zone as possible.
   On top of that: YouTube exempts clearly animated content from the synthetic content label.
2. **Characters drift far less.** Black lines + flat areas have fewer degrees of freedom than art with
   volume and lighting. Less for the model to improvise means less to drift across 15 scenes.
   This is the most expensive problem in the pipeline, and this style makes it cheaper.
3. **Adults are the ones who press the button.** Children watch, but parents aged 30–45 choose and
   share — and to them this style is evocative in a way no glossy AI render is.
4. **A deliberate art direction.** The inauthentic content policy clearly allows
   "using AI to visualize a character and a story you came up with". A
   style chosen for a reason is evidence; the default AI look is not.

## But it makes the variation requirement HARDER, not easier

The spam policy gives, verbatim, the example of "a channel using the exact same background music and AI
imagery repeated across many videos". A beautiful fixed style is still a fixed style.

**The solution is in the printing technique of that era itself: rotate the second color per tale.**
Each two-color book back then had its own spot color. A distinct color per tale is real
variation, visible at once, while still keeping one house.

Record that color in `stories.spot_color` and let the variation check rule read it
(see `docs/03-COMPLIANCE.md` and `config/style.yaml`).

## Palette

```
# paper and ink — never change
paper      #F2EAD8   warm ivory, not too yellow or it looks muddy on a phone
ink        #1A1A1A   near black, not pure black

# spot color — rotates per tale
blue          #2E5FA3
brown red     #A6462E
green         #2F6B4F
dark violet   #4A4A7A

# absolutely not
gradient · volume shading · heavy paper texture · third color · text in the picture
```

## Fixed prompt suffix for every scene

```
illustration from a late 20th century Vietnamese primary school textbook,
two-colour offset print,
even and clear black ink lines,
one single flat area of colour {spot_hex},
ivory paper background,
no gradients, no volumetric shading, no texture,
no text in the picture,
vertical composition, characters in the middle of the frame,
leave empty space above and below
```

The space above and below is left for subtitles in the 9:16 frame.

## Four MANDATORY technical adjustments

| Adjustment | Why |
|---|---|
| **Thicken lines compared with the original print** | The thin lines of the paper print **disappear on a phone screen**. The original was held 30cm from the eyes; the video is watched in a 6-inch vertical frame. Ask for thick, even lines right in the prompt, check by eye at real size |
| **Tighten the Ken Burns range to `z` 1.0→1.15** | Zooming in blurs thin lines — a weakness specific to line art compared with art with volume. Make up for it with more horizontal pan. Little motion with sharp lines still beats lots of motion with blur |
| **Consider generating at 2K** | If you still want aggressive Ken Burns: image cost rises to **34.09 USD/month** instead of 22.63. In most cases, keeping 1K and tightening zoom is the better choice |
| **Count colors, block automatically** | Models very often add volume and gradients on their own even though the prompt forbids them. Add a cheap check to G1: **quantize the image and count distinct colors**; over the threshold, render again. A rare style check that runs in a few lines of code, with no model needed |

## Copyright boundary

**A style is not protected** — imitating the visual language of a whole printing era
is entirely legal, and that is exactly what is being done.

But **the specific pictures in the books are copyrighted works** of the illustrators and
publishers. Two things to avoid:

- Do not feed photos of book pages in as reference images for the character sheet.
- Do not put illustrator names, book titles or publisher names in the prompt.

Describe the style by **technical characteristics** — two-color printing, ink lines, flat areas — not
by whose work it resembles.

## Note for step 02

**The character sheet must be drawn in exactly this style beforehand.** If the reference image
carries a different style, it will pull every scene off toward it, and it takes many render rounds
to find out why.

## Second style: `gems-cutout`

2D cutout animation: characters as flat color areas with thin dark outlines, simple round faces; gouache backgrounds with brush texture.
Each tale has a `palette_key` (6 palettes in `style.yaml styles.gems-cutout.palettes`, 5–6 earth color codes; magenta
`#FF00FF` is the key color so it is banned). Prompts describe technique only — no studio, series or director names, no
reference images from films (P-3 applies to style, not just characters). Poses face right; when placed on the right side
of the frame, both the pose and the mouth anchor are flipped horizontally. Choose the style with `style_key` in the script.
