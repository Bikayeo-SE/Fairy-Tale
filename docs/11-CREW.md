# The film crew

Each position is a separate person, with a personality, taste, quirks and deliverables. Profiles and order are in `config/crew.yaml`, code in `storyforge/direct/crew.py`.

## Three stages

```
PREPRODUCTION screenwriter → director → [G0] → character design → set design → storyboard → cinematography → voice → editing
              → animatic with sound → test audience 1 → director's final call → whoever still owes work fixes it → PRODUCER APPROVES THE ANIMATIC
PRODUCTION    coordinator splits the work → secretary's log → each job: character build, sets, animation, sound, voice, editing
FINISHING     secretary checks → build checker and child advisor → test audience 2 → director's final call → [G1] → release → PRODUCER ALLOWS PUBLISHING
```

- Whoever comes later reads the work of those before, may agree, build on it, object, and send work back once. The test audience and the build checker must not read the crew's opinions.
- The screenwriter and director change the script with `rewrite`, only on the DRAFT. A change makes G0 expire by itself; if the shot list no longer matches, it goes back to the storyboard artist.
- The coordinator must put EVERY decision and every assigned task into a job, or record why it is dropped. The machine counts; the director's decisions cannot be dropped.
- Concerns for children (`flags`: imitation, fear, misunderstanding, wrong lesson) must be answered by the director.
- The build checker inspects each decision. If it is not met, the job must be reopened; each checker can reopen only one round, after that the producer decides.
- The two approval points belong to the producer. **Run `approve` only when the user says to approve in chat**; an agent does not approve on its own, nor infer it from silence.
- The crew does not replace screening. An approved `publish` does not mean published: upload still goes through G2 like every film.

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

`approve`, `reject`, `adopt`, `done`, `reopen`, `report`, `learn`: see the top of `crew.py`.
The animatic is at `out/studio/<film>/draft/draft.mp4`, the log of each turn in `turns/`. Things settled in the previous round go in `input.md`.

## Limits

- The test audience is a simulation and does not replace real children.
- The crew looks at still images and number tables; it cannot hear audio or see the film running.
- The animatic is still drawings per shot, with no movement yet. Any line whose words changed is silent until re-recorded, because the animatic does not call paid APIs.
