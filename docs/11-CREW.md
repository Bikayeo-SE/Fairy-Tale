# The film crew

Each position is a separate person, with a personality, taste, quirks and deliverables. Profiles and order are in `config/crew.yaml`, code in `storyforge/direct/crew.py`.

## Three stages

```
STORY         screenwriter → every line heard without the script → story editor → director → a stranger retells it → compared with the plot → [G0] → PRODUCER APPROVES THE STORY CARD
PREPRODUCTION art director → character design → costume → set design → storyboard → cinematography → voice → editing → animatic with sound
              → test audience 1 retells it → compared with the plot → director's final call → whoever still owes work fixes it → PRODUCER APPROVES THE ANIMATIC
PRODUCTION    coordinator splits the work → secretary's log → look tasks (finished colour frames, voice samples) → early filter → art director checks them
              → PRODUCER APPROVES THE LOOK AND THE VOICES → every other job, each repair looked at by someone else at once
FINISHING     secretary checks → the listener hears the film → build checker and child advisor → test audience 2 retells it → compared with the plot → director's final call → [G1] → release
              → PRODUCER ALLOWS PUBLISHING
```

- Whoever comes later reads the work of those before, may agree, build on it, object, and send work back once. The test audience and the build checker must not read the crew's opinions.
- The screenwriter and director change the script with `rewrite`, only on the DRAFT. A change makes G0 expire by itself; if the shot list no longer matches, it goes back to the storyboard artist.
- The coordinator must put EVERY decision and every assigned task into a job, or record why it is dropped. The machine counts; the director's decisions cannot be dropped.
- Concerns for children (`flags`: imitation, fear, misunderstanding, wrong lesson) must be answered by the director.
- The build checker inspects each decision. If it is not met, the job must be reopened; each checker can reopen only one round, after that the producer decides.
- **The crew decides on its own up to the finished film (D-086).** It signs the steps in `self_signed` (story card, animatic, look) and records what was still weak.
  The producer watches the finished film and comments; `feedback` keeps each remark in the producer's words. Later films show it to that role, and to the build checker and the director when they judge the finished film.
- `publish` belongs to the producer. **Run `approve … publish` only when the user says so in chat**, never inferred from silence. A film in the G1 human queue also waits for a person.
- The crew does not replace screening. An approved `publish` does not mean published: upload still goes through G2 like every film.

## A story counts as clear only when a stranger can retell it (D-084)

- Every tale needs a `spine` in `config/tales/<slug>.yaml`: the plot as links of `what` and `because`. Without it the crew refuses to start. `key_terms` are words the film must say early.
- The screenwriter names a **guide** (a narrator, a character who tells the story, or a framing situation) and one **link** per scene: why the previous scene leads here, and the exact words that say so.
  The machine checks that the words are really spoken and that at least half of the links can be heard.
- The story editor checks the script against the plot, link by link, and lists every departure from the folk version with a reason.
- The **stranger** and the test audience are `blind`: they never see the script, the plot, the visual device, the ending or the shot notes. The stranger only hears the lines, as on the radio
  (a silent genre also gets the pictures described). The audience sees sheets without captions.
- `blind` roles are played by Gemini (`blind_model`): an agent started from a chat session is handed the producer's message, plot included.
  A well-known tale may still be known to the model, so a pass is weak evidence; look at what it retells that the folk version does not have.
- A separate reader compares each retelling with the plot. Every point needs a quote from the retelling as evidence. A failed story goes back to the screenwriter;
  after three failures the producer sees it anyway, with the failures listed, and must give a reason to accept it.
- What viewers could not follow gets a `.m` code. The director cannot drop it, and cannot mark the finished film ready while one remains.
- The screenwriter may add characters and add or drop scenes until the storyboard exists, not after.

## Checks that come early (D-088)

- `lines`: a blind reader gets every line alone, spelled by sound for the `accent` in `config/crew.yaml`. A word taken for its sound-alike (nghĩ/nghỉ) is a `must` and goes back to the screenwriter; a line too clipped to understand is a `should`.
- `samples`: the moderation filter scores the sample pictures. The art director must `reopen` a flagged one or say in `deliverable` why it is innocent. They judge the pictures as soon as those exist; voice samples may come later.
- `fixes`: when a reopened job is handed in, a separate person compares the picture with the one from before. The evidence must be a picture. A bad repair reopens the job at once, `max_redo` times; after that the build checker is told.
- None of these replaces G0 or G1.

## The listener (D-085)

`ear` hears the finished sound track through Gemini (`ear_model`, about twenty short paid calls per cut) and runs again whenever a job was redone. Code: `storyforge/direct/ear.py`.

- It is told neither the words nor who the characters are. It writes down what it hears; the machine compares that with the approved lines. A line below `min_heard` is heard once more on its own before it is reported.
- It guesses sex, age and temper of each voice; the machine reports a voice whose sex or age does not fit the character.
- It lists music or effects covering speech and sounds that may startle a child. Everything becomes a note `ear.n`; the director must answer the `must` ones.
- A failed call, or less than half of the words recognised, saves nothing: the step stays open.
- It needs `ear-film.mp3` among the film material. `--reference` takes it from the assembled film, so assemble first.
- One- and two-word lines are unreliable and never more than `should`. It cannot judge whether a joke lands, and it does not replace a `human` listening task.

## Known shortcomings and what answers them

Found in "Sự tích cây nêu" (2026-12-25), the first film a person other than its makers watched to the end.

| # | Shortcoming | Remedy |
|---|---|---|
| 1 | The test audience had read the script and the shot notes, so it "understood nearly everything" | `blind` roles get only pictures and lines |
| 2 | Nobody asked viewers to tell the story back | `retell`, then `match` with quotes |
| 3 | No written plot to be faithful to | `spine`, a story editor, a list of departures |
| 4 | Scenes followed each other without anyone saying why; nine silences longer than 7 s | `guide`, `links`, measured silences shown to editor and director |
| 5 | The crew could not add a storyteller or a scene, only reword existing ones | `cast`, `op: add/drop` before the storyboard |
| 6 | The producer first judged the story on a silent sketch reel, and the look on the finished film | approval of the story card, then of the look and the voices |
| 7 | Nobody was responsible for the overall look or for clothes and props | art director, costume and prop adviser; their rules go into every brief |
| 8 | "Tested with children" and "listened to" were marked done though no person did it | `human` tasks need a name and a date, and block publishing |
| 9 | Audience confusion was a suggestion the director could set aside | `.m` codes |
| 10 | The producer's remarks lived only in chat | `feedback`, shown to that role in every later film |
| 11 | Asking for spoken reasons invites endless talk (the first trial script grew from 264 to 604 words) | `max_speech_s` caps the estimated speech |
| 12 | Nobody heard the film: the crew read tables of sounds | the listener (`ear`), see above |
| 13 | A line was clear to a transcriber and ambiguous to a person; faults in pictures and repairs surfaced after assembly | `lines`, `samples`, `fixes`, see above |

Still open: the stranger and the audience are simulations and quicker than a real child; the plot in `spine` is only as right as whoever wrote it.

## What keeps them from becoming formulaic

- Each person states at least two clearly different directions before choosing, and contributes one idea nobody asked for.
- Each turn gets a different prompt line, avoiding the lines used in the last three films. The notebook `config/crew-notebook.json` remembers lessons and tricks already used (`learn`).
- Breaking a rule of the craft is allowed if you can say why.

## Running

```bash
python -m storyforge.direct.crew run examples/<film>.json      # stops at "waiting for an answer": hand request.json to a SEPARATE agent, then run again
python -m storyforge.direct.crew status examples/<film>.json
python -m storyforge.direct.crew brief examples/<film>.json v1 # the brief for one production job, also handed to a separate agent
python scripts/phim_<film>.py --reference                          # after the film is built: collect material for the finishing stage
```

`card`, `feedback`, `approve`, `reject`, `adopt`, `done`, `reopen`, `report`, `learn`: see the top of `crew.py`.
The story card is at `out/studio/<film>/story-card.md`. The animatic is at `out/studio/<film>/draft/draft.mp4`, the log of each turn in `turns/`. Things settled in the previous round go in `input.md`.

## Limits

- The test audience is a simulation and does not replace real children.
- The crew looks at still images and number tables; it cannot see the film running. Only the listener hears audio, and it is one model's ear.
- The animatic is still drawings per shot, with no movement yet. Any line whose words changed is silent until re-recorded, because the animatic does not call paid APIs.
