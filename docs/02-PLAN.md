# 02 — Implementation plan

Ordered by critical path, not by how fun it is. The two tasks that wait on outside approval are put in week 1
because they do not depend on code, and code does not wait for them.

---

## Week 1 — Unblock and set the data traps

> Write no pipeline code at all in this phase.

- [ ] Create a Google Cloud project
- [ ] Enable YouTube Data API v3, YouTube Analytics API, YouTube Reporting API
- [ ] **`jobs.create()` for the 4 report types — DO IT NOW, DO NOT POSTPONE**
  - [ ] `channel_basic_a3`
  - [ ] `channel_reach_basic_a1`   ← the ONLY place with impressions and CTR
  - [ ] `channel_traffic_source_a3`
  - [ ] `channel_demographics_a1`
- [ ] Submit the "YouTube API Services – Audit and Quota Extension Form"
- [ ] Register a TikTok for Developers app, add the Content Posting API product
- [ ] Request scopes: `video.publish` (or `video.upload`), `video.list`, `user.info.stats`
- [ ] Enable Direct Post configuration in app settings (a separate toggle)
- [ ] Create a YouTube channel and a TikTok account for both languages
- [ ] Rent a VPS, install Python 3.12, ffmpeg, Postgres

**Why create the Reporting job right away:** the API only backfills **30 days counting from when the job is created**,
not from when you call to fetch data. Every day of delay is a day of daily history lost
forever, with no way to get it back.

**Exit condition:** applications submitted, Reporting job running and accumulating.

---

## Weeks 2–3 — Render pipeline, running end to end

- [x] Postgres schema and queue layer (`core/db.py`, `core/queue.py`)
- [x] Settle the palette, prompt suffix, and the set of spot colors rotating per tale → `config/style.yaml`
- [x] `produce/chars.py` — character sheet, cached per tale *(not yet run for real)*
- [x] `produce/images.py` — image generation + escalation ladder when content is blocked *(not yet run for real)*
- [x] `produce/voice.py` — TTS **sentence by sentence**, joined using `ffprobe` *(written, not yet run for real)*
- [x] `produce/align.py` — WhisperX → `.ass`, Be Vietnam Pro font *(stub path has run)*
- [x] `produce/assemble.py` — Ken Burns, xfade, subtitles, ducking, loudnorm
- [ ] Render **one** complete tale in both languages
- [ ] Watch it with your own eyes at real size on a phone

**Exit condition:** you watch the whole video without anything bothering you. If something does, fix it
here — do not replicate one bug 90 times.

---

## Weeks 3–4 — Compliance layer (do BEFORE rendering in bulk)

- [ ] Encode the tier A/B/C ruleset → `config/rules/ruleset-v1.yaml`
- [ ] Rule packs for the tales planned first → `config/tales/*.yaml`
  - [x] Tấm Cám (the hardest case, done first)
  - [x] Little Red Riding Hood
  - [x] The Little Mermaid
  - [x] Hansel and Gretel
- [x] `comply/rewriter.py` — R1 word replacement, R2 scene replacement, at most 3 rounds
- [x] `comply/gate_script.py` (G0) — fail closed, two-key, each language scored separately *(not yet run with real keys)*
- [x] `comply/gate_image.py` (G1) — free moderation + VLM rubric + color count *(not yet run for real)*
- [x] `comply/ip_check.py` — banned proper-name list
- [x] Regression suite of 30 scripts with known right/wrong outcomes → `tests/regression/` *(30/30 cases, not yet run for real)*
- [x] `comply/watcher.py` — 3 RSS feeds + 4 HTML diffs + 2 headless diffs *(run for real, baseline of 18 sources)*

**Exit condition:** the regression suite runs clean, and when an original Tấm Cám script is pushed
into the pipeline it must be **rewritten**, the rewrite must pass the gate, and the fermented-paste ending
must **disappear**, not merely be euphemized.

---

## Week 5 — Distribution

- [x] `publish/youtube.py` — OAuth, upload, thumbnail, playlist, multilingual titles *(not yet run for real)*
- [x] `status.selfDeclaredMadeForKids` and `status.containsSyntheticMedia` flags
- [x] **Private → wait for Checks → publish** process *(D-021: wait = processing done + a 2 h window)*
- [x] `publish/tiktok.py` — confirmation queue, one screen one button, `is_aigc` flag *(not yet run for real)*
- [x] 429 handling (stop the upload queue for the day, no continuous retry)
- [ ] Publishing schedule by audience time zone

**Exit condition:** the video is on the channel. It may still be private if the audit is not finished, that is fine.

---

## Weeks 6–7 — Observation and advice

- [x] `observe/yt_reporting.py` — nightly CSV load, including the backfill accumulated since week 1 *(not yet run for real)*
- [x] `observe/yt_analytics.py` — retention curve per video *(not yet run for real)*
- [x] `observe/tiktok_poll.py` — poll and compute differences *(not yet run for real)*
- [x] `observe/enforcement.py` (G3) — poll new videos in their first 7 days
- [x] `advise/rules.py` — diagnostic ruleset → `findings` table
- [x] `advise/report.py` — morning report via Telegram *(email: not yet)*

**Exit condition:** every morning you receive a report that, once read, tells you what to do.

---

## Week 8+ — Trends and feedback loop

- [x] Scan `videos.list?chart=mostPopular` across regions, build up our own data store *(not yet run for real)*
- [x] Mine YouTube autocomplete for niche phrases
- [x] Trend scoring formula, with a channel-fit component *(D-026)*
- [ ] Review TikTok Creative Center 20 minutes each week (manual, no API)
- [x] Rule that blocks the queue by itself when the last 7 videos use the same spot color *(finding spot_color_streak → worker stops, D-024)*
- [ ] *If the numbers are clear enough:* upgrade to deterministic animation for the scene type with the best retention

**Exit condition:** next week's topics are proposed by the data, and you find the proposal reasonable.

---

## Not in this phase

- **Deterministic animation.** Technically right but wrong in timing. Still images plus
  Ken Burns are enough to answer the only question that matters in the first two months:
  does anyone watch. See `docs/07-MOTION.md`.
- **AI image-to-video.** See `docs/07-MOTION.md` — there is a hard policy block, not
  just a quality problem.
- **Self-hosted GPU.** 7–75 times more expensive than the API at this output volume.
- **Web dashboard.** Reports pushed via Telegram are enough. Do not make yourself open a page
  just to read the numbers.
