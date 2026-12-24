# 10 · Animation genres and how to do each one

The source of truth is `config/genres.yaml`; this file explains why. Decisions: D-071 (genres), D-072 (screenwriter, director).

## Flow for making a new film

1. Declare `traits` in `config/tales/<slug>.yaml` (features of the tale, the catalog is at the top of `genres.yaml`).
2. `python -m storyforge.direct.genre choose <slug>` ranks the genres.
3. Write the draft script: `genre`, `device` (the film's own visual device), and for each scene `beat` and `show` (what the audience sees).
4. **Screenwriter** `python -m storyforge.direct.studio write <draft> <out>`: rewrites the lines to sound like Vietnamese people today. Edits only `lines`.
5. **Director** `… studio direct <script> <out> examples/storyboards/<slug>.json`: adds small business, reactions, weight,
   silences. Edits only `show`; camera angles and pacing are in the storyboard sheet.
6. `python -m storyforge.direct.genre check <script>`: correct structure, correct line length, whether it duplicates a recent film.
7. **G0 scores again from the start** — the edited version is a new script. `show` is scored along with the lines, under the label `[picture]`.
8. Build, then G1 on real frames.

## The genres

The numbers are **our own** starting points, adjusted by eye; they are not industry standards.

| Genre | Suits tales with | Narrator max | Words/line | Silent scenes | Anticipation / freeze / reaction (seconds) |
|---|---|---|---|---|---|
| **Silent comedy** `slapstick_pantomime` | a clever one tricking a greedy one with a ruse, the audience sees what a character does not, only two characters facing off, the same situation repeating, different each time | 0% | 14 | ≥ 2 | 0.28 / 0.9 / 0.45 |
| **Suspense adventure** `suspense_adventure` | travelling through many places, being chased, being stalked, magic, transformation | 35% | 18 | ≥ 1 | 0.2 / 0.5 / 0.3 |
| **Lyrical fairy tale** `lyrical_fairytale` | magic, transformation, wishing, longing | 60% | 22 | ≥ 1 | 0.4 / 1.2 / 0.8 |
| **Cumulative sing-along** `cumulative_song` | each round adds a character, the same situation repeating, different each time | 50% | 14 | ≥ 0 | 0.25 / 0.5 / 0.3 |
| **Shadow puppet legend** `shadow_legend` | deities, nature, things bigger than humans, magic, transformation | 80% | 24 | ≥ 1 | 0.35 / 0.8 / 0.5 |
| **Minimalist graphic fable** `graphic_fable` | two ways of living set side by side, only two characters facing off | 50% | 16 | ≥ 1 | 0.1 / 1.2 / 0.4 |
| **Verbal comedy** `verbal_comedy` | repartee, riddles, a clever one tricking a greedy one with a ruse, only two characters facing off | 20% | 20 | ≥ 0 | 0.15 / 0.8 / 0.6 |

### Silent comedy

The pictures tell everything. With the sound off it must still be understood and still be funny.

- Beats: hook → deal → build → payoff → reversal → build → payoff → turn → button
- Camera: Wide shots seeing whole bodies and both sides of the gag; move in close only to see reactions.
- Sound: Music follows the action; goes completely silent right before the punch.
- Do: Only one thing moving at a time; whoever is not acting stands still and watches.
- Do: The punch has four beats: setup, anticipation, it happens, freeze.
- Do: A repeated gag must reverse direction, not be copied as is.
- Don't: Dialogue that describes what the picture has already shown.
- Don't: Fighting as a source of laughs.

### Suspense adventure

The viewer knows the danger before the character does, and is always reassured after each tense beat.

- Beats: hook → setup → journey → threat → relief → threat → rescue → resolution
- Camera: Follows the character; wide when safe, narrowing as danger grows.
- Sound: A musical motif for the threat, heard before it is seen; no sudden volume jumps.
- Do: A distinctly different setting for each leg of the journey.
- Do: A threat under 30 seconds must be followed by a reassuring beat (B-4).
- Don't: Scare with images that jump out suddenly.

### Lyrical fairy tale

Emotion lives in the quiet, the light and the transformation.

- Beats: hook → wish → trial → magic → loss → reunion
- Camera: Slow drift, one direction per scene; leave space around the character.
- Sound: One theme melody returning three times, each with a different arrangement.
- Do: Color changes with mood, not with the time of day.
- Do: Magic is clean, only light and gradual transitions (B-7).
- Don't: Narration saying an emotion the face already shows.

### Cumulative sing-along

Children can guess the next line and want to say it along.

- Beats: hook → attempt → attempt → attempt → attempt → payoff → celebration
- Camera: The same framing each round, pulling back gradually to make room for the newcomer.
- Sound: The chorus keeps the same words, each round adds an instrument.
- Do: Each new character enters with a walk of their own.
- Do: The smallest one makes the result happen.
- Don't: Change the chorus words midway.

### Shadow puppet legend

Black silhouettes on a bright ground; size and outline tell of power.

- Beats: hook → omen → clash → clash → balance → legacy
- Camera: Viewed side-on like a puppet stage; background layers slide slowly by depth.
- Sound: Drums and one wind instrument; the storyteller is the main voice.
- Do: Every pose readable from the outline alone.
- Do: Each side has its own family of shapes and its own background color.
- Don't: Rely on facial expressions.

### Minimalist graphic fable

Few lines, little motion, one very clear comparison.

- Beats: hook → contrast → contrast → test → result → button
- Camera: Static frame; split screen to compare.
- Sound: Sparse, precise effects; many silences.
- Do: Standing still is an acting choice.
- Do: One shape and one color per character.
- Don't: The narrator reading out the moral at the end.

### Verbal comedy

The spoken line is the punch; the picture handles the reaction.

- Beats: hook → challenge → exchange → exchange → trap → button
- Camera: Two people in frame; cut to the LISTENER at the punch.
- Sound: Music makes way for words; one knock caps the line.
- Do: Let the listener react before the next line.
- Don't: Both people waving their arms at once.

## What has a source and what is our own convention

With a source:

- The moment before the punch is the funniest part — [Greydanus on Looney Tunes](https://decentfilms.com/articles/looneytunes).
- The eye needs about 5 frames to recognize an action — [Cartoon Brew, wild takes](https://www.cartoonbrew.com/classic/a-thrilling-tour-through-the-history-of-wild-takes-in-animation-243744.html).
- One idea, one moving thing at a time — [Staging](https://www.evl.uic.edu/ralph/508S99/staging.html).
- Limited animation stands still on purpose — [Breaking Away from Disney](https://animationobsessive.substack.com/p/breaking-away-from-disney-animation).
- Music following action — [Mickey Mousing](https://en.wikipedia.org/wiki/Mickey_Mousing). Repeating three times — [Rule of three](https://nofilmschool.com/rule-of-the-three).
- Too fast a pace has an immediate effect on 4-year-olds (the study's design is still debated) —
  [NPR, Lillard & Peterson 2011](https://www.npr.org/sections/health-shots/2011/09/12/140401099/spongebob-may-be-too-speedy-for-preschool-brains).
  That is why silent comedy here still has nearly a second of silence.

No source found: average shot length in children's films, the pacing of shadow puppet films and cumulative tales. That part is convention.
