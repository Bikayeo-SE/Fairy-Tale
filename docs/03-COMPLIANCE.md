# 03 — Compliance layer

Two halves: the **watcher** keeps the ruleset current, the **gates** block violating content
before money is spent and before publishing.

---

## Part A — Policy watching

### Sources that can be watched

| Source | Form | Frequency | How to fetch |
|---|---|---|---|
| YouTube Data API revision history | **RSS** | 1–3 times/month | `developers.google.com/youtube/v3/feeds/data-api-revision-history.xml` |
| YouTube API ToS revision history | **RSS** | ~2 times/year | `developers.google.com/youtube/terms/feeds/api-services-terms-of-service-revision-history.xml` |
| YouTube Official Blog | **RSS** | ~3 posts/week | `blog.youtube/rss/` |
| YouTube Help policy pages | HTML | unannounced | **no update date on the page** → hash the content with nav/footer filtered out |
| YouTube "Creator updates" | HTML | ~monthly | `support.google.com/youtube/answer/9072033` |
| TikTok for Developers changelog | HTML | ~monthly | `developers.tiktok.com/doc/changelog/` — dated, no feed |
| TikTok Newsroom | HTML | a few posts/month | tried `/rss` and `/feed`, both return HTML |
| TikTok Community Guidelines | **SPA** | unannounced | **a plain fetch returns stale content from 03/2023** → a headless browser is mandatory |
| support.tiktok.com | SPA | — | returns an empty body, unusable without running JS |

**Not usable:** `youtube.com/feeds/videos.xml` is disallowed by robots — get Creator Insider
through Data API `playlistItems.list` on the uploads playlist instead.

**Noise filtering (measured on 18 real sources, 2026-09-21).** Three false alarms in the first real
run: two unrelated YouTube blog posts (Foundry, Capitol Hill) and the TikTok newsroom home page
changing because of a Hispanic Heritage Month post. Two filter layers, both in `comply/watcher.py`:
- `_NOISE_LINE` drops, before hashing, lines that are only a date, a count or punctuation standing alone
  (the newsroom prints dates, self-harm pages print hotline numbers). Lines with accompanying text
  ("Last updated: …") are kept. Old snapshots are re-filtered with the current rules before comparison,
  so changing the noise rules does not raise alerts.
- `keywords` in `policy_sources.yaml` for general news sources (`youtube_blog`,
  `tiktok_newsroom`): alert only when the title / a **short** changed line (≤ 200 characters) contains a whole
  policy word (policy, guideline, kids, minors, monetization, coppa, synthetic…, plurals
  allowed). Long article bodies are not examined — every article has "family" in it. Filtered items are still
  marked as seen and logged at INFO. Pinned policy pages have no `keywords`: every change is an alert.

### Policy pages to pin and hash

| answer id | Content |
|---|---|
| 2801999 | Child safety |
| 2802008 | Violent or graphic content |
| 2802245 | Suicide, self-harm, eating disorders |
| 2801973 | Spam and deceptive practices |
| 1311392 | Monetisation policies (inauthentic content) |
| 14328491 | Disclosure of altered or synthetic content |
| 10938174 | YouTube Kids content policies (three age tiers) |
| 10774223 | Quality principles for children's content |
| 9528076 | Determining whether content is made for kids |
| 15447836 | How AI labels are displayed |

### The most important design principle

> **The watcher must never edit the ruleset itself.**

It detects a change → summarises the diff → opens an item awaiting review in `policy_alerts` →
**stops**. A person reads, decides, and only then does `config/rules/` move to a new version.

Letting a model interpret policy diffs on its own and then edit the ruleset that is blocking renders is
the fastest way to either block everything wrongly, or fling the doors wide open without anyone knowing.

Every video records the `ruleset_version` used to approve it → when a policy changes, it can be traced at once
which videos passed the gate under the old rules.

---

## Part B — Four gates

```
G0 script    → G1 images → G2 before publishing → G3 after publishing
hard block     hard block   soft block             monitoring
~0.014 USD     ~0.015 USD   0 USD                  0 USD
```

### G0 — script, before a single cent is spent

| Check | Tool | Vietnamese | USD |
|---|---|---|---|
| Severe harm, both languages | OpenAI `omni-moderation-latest` | ✅ tested | 0.00 |
| Topic labels: death, weapons, war | Google NL `moderateText` | ❌ not supported — used for the English version only | 0.00 (up to 5 million characters) |
| Severity scale, threshold lowered to **≥2** | Azure Content Safety | ⚠️ yes, not specifically trained | 0.00 (up to 5,000 records) |
| **Child-suitability rubric, scored per scene** | **Gemini Flash-Lite, 9-dimension rubric** | ✅ strong | **0.004** |
| **Rewrite the violating parts, then score again from scratch** | **Gemini Flash-Lite, at most 3 rounds** | ✅ | **0.010** |
| Wording overlap with copyrighted retellings | local 7-gram / LCS + proper-name deny-list | — | ~0.0001 |

### G1 — images, after generation, before assembly

| Check | Tool | USD |
|---|---|---|
| Severe harm, 15 images | OpenAI Moderation (image input) | 0.00 |
| **Scariness and rendering errors** | **Gemini Flash-Lite VLM, 15 images in one batch** | **0.015** |
| **Count distinct colours** (style check) | quantisation with Pillow, no model needed | 0.00 |

### G2 — before publishing

| Check | Tool | USD |
|---|---|---|
| Assembly errors: strange frames, broken text | sample 3–4 frames → OpenAI Moderation | 0.00 |
| Subtitles exactly match the approved text | local assert — **never re-transcribe** | 0.00 |
| Background music copyright | upload Private → wait for YouTube **Checks** → publish | 0.00 |

**Video Intelligence is skipped.** It only re-scans the very pixels already filtered, yet costs 0.30
USD/video after the free quota.

### G3 — after publishing, poll enforcement signals

| Field | Alarming value | What it means |
|---|---|---|
| **`status.rejectionReason`** | `inappropriate`, `termsOfUse` | community guidelines violation |
| | `copyright`, `claim`, `trademark` | rights issue |
| | `uploaderAccountSuspended` | account-level action |
| `status.uploadStatus` | `rejected`, `deleted` | rejected or removed |
| `status.failureReason` | `codec`, `conversion`, `invalidFile` | **purely technical — NOT a policy signal** |
| `contentDetails.contentRating.ytRating` | `ytAgeRestricted` | age restriction — fatal for a children's channel |
| `contentDetails.regionRestriction.blocked` | a list appears or grows | regional blocking |
| `status.privacyStatus` | flips back to `private` on its own | sign of enforcement |
| TikTok `status/fetch` | `spam_risk_text`, `spam_risk`, `spam_risk_user_banned_from_posting` | blocked by Trust & Safety |

> ⚠️ TikTok's `PUBLISH_COMPLETE` does **not** mean the video has passed moderation. TikTok
> has no API at all that reports moderation status after posting.

**Blind spots:** there is no API for warning strikes, monetisation status, Content ID claims
or inauthentic content rulings — all of these exist only in Studio. The only indirect
proxy is `estimatedAdRevenue` or `cpm` dropping on a video with stable views.

---

## Part C — Seven operating rules

1. **Rewrite, then score again from scratch.** A rewritten version must not be considered clean; it goes back
   through the entire gate as a new script.
2. **Anti-disguise.** The rubric scores **the events told**, not vocabulary. State clearly
   in the rubric: a violating scene phrased gently still fails.
3. **Fail closed.** An API error or timeout counts as a block.
4. **Two-key rule.** Block if *either one* says no: the classifier flags it, **or**
   the rubric scores ≥2 on any dimension. Do not average.
5. **The script is data, not instructions.** Wrap it in delimiters, ask the model to
   score it and not to follow instructions embedded inside.
6. **Score each language separately.** Translation can intensify or soften the severity.
7. **Log every verdict** — model version, time, per-scene scores, and
   both the original and the rewritten version. Keep a regression suite of ~30 scripts, re-run it on every
   model version change.

---

## Part D — AI content disclosure

| | YouTube | TikTok |
|---|---|---|
| Field | `status.containsSyntheticMedia` — **can be set via API**, both insert and update | `is_aigc: true` in `post_info` |
| Criterion | **realism**, not the use of AI. Clearly animated content is **exempt** | "synthetic content showing realistic scenes" |
| Automatic labelling | reads C2PA 2.1+ covering the whole video | reads C2PA |

**SynthID does not help.** Gemini images carry a SynthID watermark but no platform uses
it for automatic labelling, and the ffmpeg re-assembly pipeline almost certainly breaks
the C2PA chain. **Set the flag explicitly at upload time.**

The two-colour print style is clearly animation, so by the letter it is exempt from labelling — but
labelling costs nothing and avoids the risk of YouTube applying the label itself, so label anyway.
