# 08 — Getting API keys, setting up billing, filling in `.env`

Names used throughout: **project `Fairy Tale`**, **key `Fairy Tale`**. Wherever lowercase/no spaces is
mandatory (technical IDs), use `fairy-tale`.

After D-025 only **two** providers need a payment sign-up: **Google Cloud** and **OpenAI**.
Plus **Telegram** (free, receives reports) and **TikTok for Developers** (free, publishing).

G0 **fails closed**: if a provider enabled in `config/comply.yaml` is missing its key, the render is
blocked right at the config step. `--skip-gates` is only for stub renders, the output records `g0_passed: false`
and must not be published.

**Never** commit `.env` or a service account JSON file. `.gitignore` already blocks `.env`
and `secrets/`.

| `.env` variable | Source | Used for | Money |
|---|---|---|---|
| `GEMINI_API_KEY` | Google AI Studio (section 2) | voices (default, D-089) · listening back · art · rubric if `backend: gemini` | ~0.03 USD/tale for text; images are the largest item |
| `GOOGLE_APPLICATION_CREDENTIALS`, `GCP_PROJECT_ID` | GCP service account (section 3) | Chirp 3 HD (TTS) · Natural Language (en) | free within the quota of 1 million characters/month |
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN_VI/EN` | GCP OAuth (section 4) | YouTube publishing, Reporting/Analytics | free, quota 10,000 units/day |
| `OPENAI_API_KEY` | OpenAI (section 5) | Text + image moderation (G0/G1/G2) | the moderation endpoint is **free** |
| `ELEVENLABS_API_KEY` | ElevenLabs, optional (D-087) | voices of films whose sheet asks for it | the free plan is for non-commercial use only |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | BotFather (section 6) | morning report | free |
| `TIKTOK_CLIENT_KEY`, `_SECRET`, `TIKTOK_REFRESH_TOKEN_VI/EN` | TikTok for Developers (section 7) | Direct Post | free, needs an audit |
| `DATABASE_URL` | Docker (section 8) | Postgres | free |
| `AZURE_CONTENT_SAFETY_*` | *(optional, OFF by default — D-025)* | — | — |

---

## 1. Google Cloud — create the project and enable billing (do this before anything else Google)

### 1.1 Create the project
1. Go to `console.cloud.google.com` → the project picker in the title bar → **New project**.
2. *Project name*: `Fairy Tale`. Google generates a *Project ID* like `fairy-tale-123456` — **write it down**,
   that is `GCP_PROJECT_ID`. (The Project ID cannot be changed after creation; lowercase, hyphens.)
3. **Create**. Wait a few seconds, then select the new project in the project picker.

### 1.2 Set up billing
TTS, Natural Language and Gemini all require the project to have a billing account, even when staying within the
free quota.

1. Menu ☰ → **Billing** → **Link a billing account** → **Create billing account**.
2. Account name: `Fairy Tale billing`. Country: Vietnam. Account type: individual.
3. A Visa/Mastercard with international payments (domestic debit cards are not accepted). Google holds
   1 USD temporarily for verification and refunds it within a few days.
4. New accounts usually get a **Free Trial of 300 USD / 90 days** — take it. When the trial ends you must click
   **Activate full account** for the APIs to keep working; Google does not switch over by itself.
5. Go back to **Billing → My projects**: make sure the `Fairy Tale` project is linked to this account.

### 1.3 Set a budget and alerts — do it now, before there are any keys
1. **Billing → Budgets & alerts → Create budget**.
2. Name: `Fairy Tale monthly`. Scope: project `Fairy Tale`, all services.
3. Amount: **20 USD/month** for the trial phase (the full plan is ~40–56 USD/month at 90 videos).
4. Alert thresholds: 50 %, 90 %, 100 % → email to you.
5. Save. Alerts **only notify, they do not cut anything off** — for a hard stop, when the 100 % email arrives go to
   **Billing → Account management → Disable billing** for the project.

### 1.4 Enable APIs (APIs & Services → Library → Enable, one by one)
- Cloud Text-to-Speech API
- Cloud Natural Language API
- YouTube Data API v3
- YouTube Analytics API
- YouTube Reporting API
- Generative Language API (Gemini; AI Studio usually enables it when a key is created — double-check)

---

## 2. Gemini — two routes (D-029)

**2a. Vertex AI with ADC — no key needed (the default once section 3a is done).** Enable the *Vertex AI API*
(`aiplatform.googleapis.com`) in the project; fill in `GCP_PROJECT_ID`; **leave** `GEMINI_API_KEY` **empty**.
The code then uses `genai.Client(vertexai=True, location="global")` by itself. Check:
```bash
python -c "from storyforge.core import gemini;c=gemini.make_client();print(gemini.describe());print(c.models.generate_content(model='gemini-2.5-flash-lite',contents='hello').text)"
```

**2b. AI Studio API key** — if you want to separate Gemini billing from GCP or use a model only available in the Developer API:
1. `aistudio.google.com/apikey` → **Create API key**.
2. Choose **Create API key in existing project** → project `Fairy Tale` (so that Gemini spend rolls into the
   billing and budget of section 1; a key created in AI Studio's "default" project is not covered by
   the budget you just set).
3. Key name (if asked): `Fairy Tale`.
4. `.env`:
   ```
   GEMINI_API_KEY=AIza...
   ```
5. Models: `config/comply.yaml → llm.model` (`gemini-2.5-flash-lite`) and `config/images.yaml →
   models.*` (`gemini-3-pro-image`, `gemini-3.1-flash-image` — expected names per the docs). Compare
   with the model list in AI Studio; if they differ, fix the yaml. Changing the rubric model means you must
   **re-run the regression suite**.
6. Quick check:
   ```bash
   python -c "from google import genai;import os,dotenv;dotenv.load_dotenv();print(genai.Client(api_key=os.environ['GEMINI_API_KEY']).models.generate_content(model='gemini-2.5-flash-lite',contents='hello').text)"
   ```

---

## 3. Google authentication for TTS + Natural Language — two routes

Google warns when you download a service account key ("Service account keys could pose a security
risk…") — that is standard advice, not an error. The code accepts both routes:

### 3a. Dev machine — do NOT download a key (recommended)
> Note: the client libraries (TTS, Vertex) read the quota project from the ADC file by themselves; a hand-made REST
> call (Natural Language `moderateText`) must attach the `x-goog-user-project` header — the code takes it from ADC,
> otherwise from `GCP_PROJECT_ID`. Without it you get 403 "requires a quota project" (hit on 2026-09-21).

1. Install the Google Cloud SDK: `winget install Google.CloudSDK` (Windows) or follow `cloud.google.com/sdk`.
2. Log in with your Google account:
   ```bash
   gcloud auth application-default login
   gcloud config set project fairy-tale-123456
   gcloud auth application-default set-quota-project fairy-tale-123456
   ```
3. `.env`: **leave** `GOOGLE_APPLICATION_CREDENTIALS` **empty**, only fill in `GCP_PROJECT_ID`.
4. Quick check as in section 3c. The library finds Application Default Credentials by itself.

### 3b. If the Console says "Service account key creation is disabled" (`iam.disableServiceAccountKeyCreation`)
Google Cloud organisations created since 2024 have *Secure by Default* switched on — **JSON keys cannot be created**.
No need to remove it: use 3a for the dev machine. For a VPS later, pick one of three:
- **Workload Identity Federation** (Google's recommendation, no key): needs an OIDC provider —
  complicated for a single VPS.
- **Turn the constraint off** if you are the organisation administrator: IAM & Admin → **Organization Policies** →
  `iam.disableServiceAccountKeyCreation` → *Manage policy* → *Override parent's policy* → *Not enforced*
  (for the `Fairy Tale` project only), then create a key as in 3c. Requires the *Organization Policy Administrator* role.
- **Copy the user ADC to the VPS**: after `gcloud auth application-default login` on the dev machine, the file
  `%APPDATA%\gcloud\application_default_credentials.json` contains your account's refresh token — copy
  it to the VPS at `~/.config/gcloud/application_default_credentials.json`. The simplest, but that token carries
  your personal account's permissions; only use it when the VPS is yours alone.

### 3c. VPS — service account JSON file (when creating one is allowed)
On GCE/Cloud Run, attach the service account to the VM instead, no file needed.

1. Project `Fairy Tale` → **IAM & Admin → Service Accounts → Create service account**.
2. *Name*: `Fairy Tale`; *ID* becomes `fairy-tale` automatically. Description: `storyforge TTS + NL`.
3. Role: **Basic → Editor** for the dev environment (enough for TTS/NL). Narrow it after going to production.
4. Open the service account → **Keys → Add key → Create new key → JSON** → download.
5. Save it as `secrets/gcp-service-account.json`.
6. `.env`:
   ```
   GOOGLE_APPLICATION_CREDENTIALS=./secrets/gcp-service-account.json
   GCP_PROJECT_ID=fairy-tale-123456
   ```
### 3c. Quick check (both routes, costs ~15 characters of the free quota)
7. Run:
   ```bash
   python -c "from google.cloud import texttospeech as t;c=t.TextToSpeechClient();print(len(c.synthesize_speech(input=t.SynthesisInput(text='Xin chào các bé'),voice=t.VoiceSelectionParams(language_code='vi-VN',name='vi-VN-Chirp3-HD-Aoede'),audio_config=t.AudioConfig(audio_encoding=t.AudioEncoding.LINEAR16)).audio_content),'bytes')"
   ```
   "voice not found" error → look up the current Chirp 3 HD voice names and fix `config/voice.yaml`.

---

## 4. YouTube OAuth — `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN_VI/EN`

### 4.1 Consent screen
1. **APIs & Services → OAuth consent screen** (new UI: *Google Auth Platform*).
2. App name: `Fairy Tale`; support email: your email; type **External**.
3. **Scopes → Add**: `.../auth/youtube.force-ssl`, `.../auth/yt-analytics.readonly`.
4. **Test users**: add the emails that manage the vi and en channels. Note: while the app is in *Testing* status,
   refresh tokens **expire after 7 days** — click **Publish app** (switch to *In production*) before
   obtaining the token so it does not expire; with YouTube scopes Google may ask for verification later,
   but tokens already issued keep working.

### 4.2 Client
1. **Credentials → Create credentials → OAuth client ID** → type **Desktop app**, name `Fairy Tale`.
2. Copy the *Client ID* and *Client secret* into `.env`:
   ```
   YT_CLIENT_ID=...apps.googleusercontent.com
   YT_CLIENT_SECRET=GOCSPX-...
   ```

### 4.3 Refresh token per channel
When the browser opens, log in with the account that manages the corresponding channel:
```bash
python scripts/yt_auth.py --lang vi
python scripts/yt_auth.py --lang en
```
Paste the printed line (`YT_REFRESH_TOKEN_VI=...`) into `.env`. No refresh token shown → revoke
the app's access at `myaccount.google.com/permissions` and run again.

### 4.4 Two administrative tasks (week 1 of the plan)
- Create the Reporting job **as soon as you have a token**: `python -m storyforge.observe.yt_reporting create-jobs`
  (the 30-day backfill counts from creation — every day of delay is a day lost).
- Submit the **YouTube API Services – Audit and Quota Extension Form**. It raises the quota. Since
  2 November 2026 uploads from unverified projects are no longer locked Private (D-089); the flow still uploads as Private first (D-011).
- Create a playlist on each channel and fill `playlist_id` into `config/publish.yaml`.

---

## 5. OpenAI — `OPENAI_API_KEY`

1. `platform.openai.com` → sign up/log in.
2. **Settings → Billing → Add payment method**: add a card, top up **5 USD** (the minimum). The moderation
   endpoint is free, but an account without a payment method is usually limited to a
   very low rate.
3. **Settings → Limits**: *Monthly budget* = 5 USD, *Alert* at 3 USD — even if a paid endpoint is called
   by mistake it will not overrun.
4. **API keys → Create new secret key**: name `Fairy Tale`, project *Default*, permissions *All*
   (or *Restricted*: `Model capabilities → Write`).
5. `.env`:
   ```
   OPENAI_API_KEY=sk-...
   ```
6. Quick check:
   ```bash
   curl https://api.openai.com/v1/moderations -H "Authorization: Bearer $OPENAI_API_KEY" -H "Content-Type: application/json" -d "{\"model\":\"omni-moderation-latest\",\"input\":\"xin chào các bé\"}"
   ```
   It must return JSON with `"flagged": false`.

---

## 6. Telegram — `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`

1. Message `@BotFather` → `/newbot` → display name `Fairy Tale`, username for example `fairytale_report_bot`
   → copy the token.
2. Send the bot any message (a bot does not message people who have not started the chat).
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` → take `message.chat.id`.
4. `.env`:
   ```
   REPORT_CHANNEL=telegram
   TELEGRAM_BOT_TOKEN=123456:ABC...
   TELEGRAM_CHAT_ID=987654321
   ```
5. Try: `python -m storyforge.advise.report` (without `--dry-run`) — you must receive a message.

---

### 6b. Email instead of Telegram (optional)
`.env`: `REPORT_CHANNEL=email`, `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=...`,
`SMTP_PASSWORD=<app password>`, `REPORT_EMAIL_TO=...`. Gmail needs an *App password* (enable 2FA first).

## 7. TikTok — `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN_VI/EN`

1. `developers.tiktok.com` → **Manage apps → Connect an app**. App name `Fairy Tale`, description
   "publishes screened children's fairy tale videos".
2. **Add products**: *Login Kit* and *Content Posting API*. Inside Content Posting API enable
   **Direct Post**.
3. Scopes: `user.info.basic`, `video.publish`, `video.list`.
4. Redirect URI for Login Kit: `http://localhost:8765/callback` (the script in step 5 opens this port).
5. Redirect URI declared in the app: `http://localhost:8765/callback`. Then get the refresh token for each account:
   ```bash
   python scripts/tiktok_auth.py --lang vi
   python scripts/tiktok_auth.py --lang en
   ```
   The browser opens, log in with the corresponding account; paste the printed line into `.env`.
6. `.env`:
   ```
   TIKTOK_CLIENT_KEY=...
   TIKTOK_CLIENT_SECRET=...
   TIKTOK_REFRESH_TOKEN_VI=...
   TIKTOK_REFRESH_TOKEN_EN=...
   ```
7. **Submit for review** (audit). Before the audit, Direct Post videos are only visible to the account itself.

---

## 8. Postgres (dev)

```bash
docker compose up -d db
python -m storyforge.core.db migrate
```
`.env`: `DATABASE_URL=postgresql://storyforge:changeme@localhost:5432/storyforge`.
On the VPS install a real Postgres and change the password.

---

## 9. Overall check after filling everything in

```bash
python -c "import os,dotenv;dotenv.load_dotenv();print('MISSING:',[k for k in ['GEMINI_API_KEY','OPENAI_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','GCP_PROJECT_ID','YT_CLIENT_ID','YT_CLIENT_SECRET','YT_REFRESH_TOKEN_VI','YT_REFRESH_TOKEN_EN','TELEGRAM_BOT_TOKEN','TELEGRAM_CHAT_ID','DATABASE_URL'] if not os.environ.get(k)])"
python -m storyforge.core.db check
python -m storyforge.comply.regression --cases co-be-quang-khan-do-clean,tam-cam-euphemism
```
The first case must be `pass`, the second must be `blocked` in the very first round. A euphemism case passing means the rubric is
scoring vocabulary rather than events — see `docs/04-CONTENT-RULES.md`, fix the prompt, do not loosen thresholds.

## 10. Expected cost while experimenting (for setting the budget)

| Task | Estimate |
|---|---|
| 30-case regression (rubric + rewrite, Flash-Lite) | < 0.5 USD |
| One tale: 4 characters × 3 angles (2K) + 8 artworks (1K) + G1 regenerations | ~1–1.5 USD |
| TTS in two languages | 0 (within the quota) |
| Moderation, Telegram, YouTube API | 0 |
| **Total for the first video** | **~2 USD** |

The 20 USD/month budget of section 1.3 is enough for the trial phase; raise it to 60 USD when running 45 tales/month.

## Temporarily disabling a provider

Set `enabled: false` in `config/comply.yaml`. That is a human decision, reflected by
the provider not appearing in `screenings.model_version`. Do not disable `openai_moderation`
and `llm` — lose one key and the two-key rule is no longer two-key (D-025).

## 11. Rhubarb Lip Sync (gems-cutout lip-sync) — free, MIT

**READ BEFORE GOING TO THE TROUBLE OF INSTALLING: installing Rhubarb alone does NOT stop lip-sync from being a stub.**
`animate/lipsync.mouth_cues()` does
`bin_path = None if stub else find_rhubarb(...)` — the `--stub-voice` flag means Rhubarb is **never
called**, installed or not. For real cues you must drop `--stub-voice`, which means **Chirp 3 TTS must
work**: `GOOGLE_APPLICATION_CREDENTIALS` + `GCP_PROJECT_ID` (section 3). Without credentials,
`--check` in step 5 is still green but every rendered `mouth_cues.json` is still `"stub": true`. The correct order:
**section 3 first, section 11 after.**

And do not count on G2 to block it for you: `gate_upload.run` currently does **not** read `lipsync_stub` — it only checks
`g0_passed`/`g1_passed`, subtitles matching the approved text, and frame samples. The `lipsync_stub` flag is written to
`gate_status.json` but nothing reads it to refuse yet (D-035, section *Reconsider if*; to be tightened in Phase 4). Meaning
that stub lip-sync CAN CURRENTLY still be published if publish is enabled — the responsibility for not releasing a fake
version rests with people, not with the gate.

1. Download a release from the official releases page of the Rhubarb Lip Sync project (Daniel Wolf) on GitHub,
   choosing the right platform — `…-Windows.zip` or `…-macOS.zip`. Verify the checksum listed on the release page.
2. Unzip into `tools/rhubarb/` in the repo (`/tools/` is gitignored) → there is an executable (`rhubarb.exe`
   on Windows, `rhubarb` on macOS) **and a `res/` directory next to it** (it must go along, it contains the
   recognition model — without it the run fails).
3. **macOS, two steps only Macs need:**
   - Remove the quarantine flag, otherwise Gatekeeper blocks it: `xattr -dr com.apple.quarantine tools/rhubarb`
   - Confirm the architecture matches the machine: `file tools/rhubarb/rhubarb`. The project's dev machine is **Intel macOS
     (x86_64)** — see the environment section at the end of
     `docs/superpowers/plans/2026-09-24-stage3d-gpu-checklist.md`; an `arm64`-only build will not run there.
4. `.env`, ABSOLUTE path:
   - Windows: `RHUBARB_BIN=D:\projects\Mine\FairyTale\tools\rhubarb\rhubarb.exe`
   - macOS: `RHUBARB_BIN=/Users/<user>/Documents/projects/Fairy-Tale/tools/rhubarb/rhubarb`
5. Check: `python -m storyforge.animate.lipsync --check` → prints the path and version.
   Exit code: **0** present · **1** absent (will stub) · **2** `RHUBARB_BIN`/`animate.yaml rhubarb_bin` points
   to a file that does not exist. Note that code 2 is DELIBERATE: once a path has been declared, a wrong path must blow up, it must not
   silently fall back to the stub.
   No Rhubarb → the pipeline still runs but lip-sync is the A/B/C stub and `gate_status.lipsync_stub = true`
   (D-035).

Claude does not download or run binaries from external sources; the steps above are done by a person.
