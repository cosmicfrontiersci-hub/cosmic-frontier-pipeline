# Cosmic Frontier Science — run book

## A. Automatic mode (GitHub Actions) — the normal way since 28 Nov 2026
`.github/workflows/auto_publish.yml` runs `scripts/run_slot.py <slot>` on GitHub's Ubuntu servers:

| Slot | Publishes (KSA) | Workflow starts (KSA) | Days |
|---|---|---|---|
| short0 — Space / Black Holes / JWST | 17:00 | 15:17 | daily |
| short1 — Quantum / Universe Scale | 22:00 | 20:17 | daily |
| short2 — Everyday Physics / Chemistry | 02:30 | 00:47 | daily |
| long — explainer 8–10 min | 18:00 | 14:07 | Mon, Wed, Fri |
| compilation — 20–25 min | 18:00 | 13:07 | Sun |
| trends — weekly trend discovery (5 new topics) + demand scan of 24 topics | — | 11:37 | Sat |

Each run: channel check → skip if the slot already has a video → script from the free LLM chain on the highest-demand unused vetted topic (`config/topics.json` ranked by `config/topic_demand.json`) → two independent fact-checks (fail = nothing uploaded) → Edge-TTS Andrew → rule-based footage (>=1080p, duration, tags) → render (Remotion for Shorts, FFmpeg for long-form) → thumbnail → upload as Scheduled + playlist + chapters → commit the recipe.
- **Weekly trends job:** `trend_scan.py --discover` runs 4 broad searches (`james webb discovery`, `nasa breakthrough`, `quantum physics discovery`, `space news`; last 14 days, by views), asks the free LLM chain for 5 new topic ideas grounded in those videos, keeps only ideas backed by a trending video over 100K views and approved by a *different* LLM provider, and appends them to `config/topics.json` (`"source": "trend-discovery <date>"`). It then rescans demand for 24 topics (new ones first, then the oldest) so the quota stays near 2,900 units on Saturdays.
- **Secrets** (repo → Settings → Secrets and variables → Actions): `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `PIXABAY_API_KEY`, `CLIENT_SECRET_JSON`, `TOKEN_COSMIC_JSON`, optional `TOKEN_SHARED_JSON` (fallback token). `GITHUB_TOKEN` is automatic (GitHub Models).
- **Run one by hand:** Actions → Auto publish → Run workflow → choose the slot (tick "dry run" to build without uploading).
- **If a run fails:** the log shows why; a failed video is kept as an artifact for 3 days. Fact-check failures intentionally skip the slot.
- **Google sign-in expires every 7 days** while the Google Cloud app is in Testing mode: redo `scripts/oauth_setup.py` and paste the new token into `TOKEN_COSMIC_JSON`, or publish the app.

## B. Manual mode (only when Manzoor asks Claude)
Rules and the master plan are in **CLAUDE.md**. Channel: Cosmic Frontier Science · `UCwjvFS7uHZMnIa4AHq1B_LA` · cosmicfrontiersci@gmail.com.
Chrome for this channel (only if ever needed): `ca1f6053-a07b-4642-b242-a96b1a30e3af`. Never use `7b5714f3-…` (poetry channel).

## Hard rules
- `python3 scripts/youtube.py whoami` must print `UCwjvFS7uHZMnIa4AHq1B_LA Cosmic Frontier Science` before anything is uploaded. Otherwise stop and report.
- Every upload is **Scheduled** (private + publishAt). Never publish directly as Public. Max **4 uploads per KSA day** (youtube.py enforces it).
- Never type passwords or approve Google sign-ins. If the token fails, keep building and report.
- Fact-check every script with web search the same day. No politics, medical/financial advice or region-locked references.
- Commit only text recipes and code. Never commit `secrets/`, media, audio or video.

## 0. Start
```
cd /home/claude/cosmic-frontier-science
python3 scripts/youtube.py whoami          # a fallback-token warning means: ask Manzoor to redo the sign-in
python3 scripts/youtube.py apply-pending   # videos Manzoor uploaded by hand
```
Retry first: any `episodes/*/status.json` with `pending_retry` (upload again), and any uploaded long-form/compilation whose notes say `thumbnail: FAILED` (`youtube.py thumb <slug> <videoId>`; stop retrying after the first refusal of the day).

## 1. Today's line-up (KSA weekday, from config.schedule)
| Day | Make | Slot (KSA) | Playlist |
|---|---|---|---|
| Every day | Short 1 — Space / Black Holes / JWST | 17:00 (`slot short 0`) | space |
| Every day | Short 2 — Quantum Physics / Universe Scale | 22:00 (`slot short 1`) | quantum |
| Every day | Short 3 — Everyday Physics / Chemistry "What If" | 02:30 that night (`slot short 2`) | everyday |
| Mon | Long-form: Space, Black Holes & Cosmology Deep Dive | 18:00 (`slot long`) | space |
| Wed | Long-form: Quantum Physics, Time & Universe Paradoxes | 18:00 | quantum |
| Fri | Long-form: Everyday Physics & Chemistry ("What Happens If") | 18:00 | everyday |
| Sun | Compilation 20–25 min (the week's 3 long-forms) | 18:00 (`slot compilation`) | docs |

Topics: `ls episodes` to avoid repeats; web-search space/science news from the last 48 h (JWST, black holes, missions, physics results). Use fresh news where it fits a slot's theme; otherwise strong evergreen hooks (Kurzgesagt scale, Veritasium paradoxes, NileRed transformations, What If time-bound hypotheticals). Build Shorts first, then the long-form or compilation.

## 2. Recipe — `episodes/YYYY-MM-DD-<slug>/`
Titles, hooks, descriptions and thumbnails follow **docs/benchmark-research.md** (pick one title formula per video; long-form descriptions end with a "Sources:" list of the fact-check links). On the first run of each month, run `python3 scripts/research_channels.py` and refresh that file.

- `script.txt` — CLAUDE.md section 3. Short: 115–130 words, shock hook in 0–5 s, last line loops into the first. Long: 1,350–1,550 words (aim ~1,400 so compilations stay near 25 min), a re-hook every ~90 s (~200 words), an everyday analogy for every hard term.
- `shots.json` — one shot per 4–6 s: `{"id", "at": "<exact first 2–4 words where the shot starts>", "desc", "queries": [["pixabay_video","…"],["nasa_image","…"]]}`.
- `metadata.json` — `format` (short|long|compilation|segment), `title` (<60 chars), `description` (2 keyword-rich paragraphs, then "Footage: NASA (public domain) and Pixabay.", then one hashtag line with `#space #science #physics #universe` + 2–3 topic tags; Shorts add `#shorts`), `tags` (15), `privacy` "private", `publishAt` (from `slot`), `playlist` (space|quantum|everyday|docs). Long-form also `"chapters": [{"at": "<first words>", "title": "…"}]` (4–6 chapters at the re-hooks, the first at the opening words) and `thumb_words` (2–4 curiosity words).

## 3. Build
```
cd scripts
python3 tts.py <slug>                        # Short must land 45–55 s, long 8–10 min — edit words, not speed
python3 fetch_media.py candidates <slug>     # Read episodes/<slug>/contact_sheet.jpg (long-form: it's big — Read it, zoom if needed)
#   set "pick" per shot (+ "fit":"contain" for a full Sun/planet on black, "motion": in|out|pan)
#   reject: visible text/logos/watermarks, blurry or low-res, off-topic, people as the subject when not needed
python3 fetch_media.py download <slug>
python3 prep.py <slug> short|long            # long also writes chapters.json + section cards
```
- **Render (Remotion, 1080p):** `cd ../remotion && npx remotion render src/index.ts Episode ../episodes/<slug>/render_video.mp4 --props=public/ep/props.json --browser-executable=/usr/bin/google-chrome --concurrency=2 --muted --codec=h264 --crf=18 --x264-preset=veryfast --log=error`
  - A Short takes ~6 min. A long-form takes ~70 min: start it with `nohup … > ../logs/<slug>.log 2>&1 &` and poll with short foreground waits; upload the Shorts meanwhile. prep.py rewrites `remotion/public/ep/`, so never prep another episode while a render is running (prep and render Shorts first, then the long-form).
  - Fallback if Remotion fails: `python3 render_fast.py <slug>` (FFmpeg, ~0.7× real time, same captions and cards).
- `python3 finalize.py <slug>` → final.mp4 (prints loudness ≈ −14 LUFS). Check 3–4 frames with ffmpeg + Read.
- Long-form/compilation thumbnail: `python3 thumbnail.py <slug> "<2-4 WORDS>" --shot N --at S` → Read thumbnail.jpg and check it.
- **Sunday compilation:** write three segment episodes with original narration — `<comp>-hook` (~40 s, ~90 words: a new hook that sets up all three stories), `<comp>-bridge1` and `<comp>-bridge2` (~15–25 s each, linking one story to the next) — each `format: "segment"`, built like a long-form (prep long → Remotion → finalize; never uploaded). Then `python3 compile_week.py <comp>` (uses the week's 3 newest long-forms, joins hook + parts + bridges, writes chapters.json). Metadata playlist `docs`; thumbnail with `--image` a clean frame or `--shot` from a segment.

## 4. Upload
For each finished video (Shorts first): set `publishAt` from `python3 scripts/youtube.py slot …`, then
`python3 scripts/youtube.py upload <slug> episodes/<slug>/final.mp4`
It checks the channel and the 4-a-day cap, uploads as Scheduled, adds chapters to the description, adds the video to its playlist, sets the thumbnail (long/compilation) and writes status.json.
- **LOCKED PRIVATE** → stop API uploads; send remaining final.mp4 files to Manzoor (SendUserFile, proactive) with "drag into Studio → Upload, then close the dialog", write `{"state":"pending_upload"}`.
- Quota/limit error → status `pending_retry`; tell Manzoor; the next run retries first.
- The API can't set a Short's "Related video"; it can be set in Studio.

## 5. Finish
Copy changes into the repo clone `/home/claude/cosmic-frontier-pipeline` (tar with excludes: node_modules, secrets, remotion/public/ep, episodes/*/media, episodes/*/audio, episodes/_*, *.mp4, *.wav, *.mp3), commit and push to `main`. Never commit secrets.
Send Manzoor one short message: each title + youtu.be link + playlist + publish time (KSA), anything pending or failed, thumbnails that failed to set.

## Comment replies
- **Comment replies (30 Nov 2026, Manzoor's request):** `.github/workflows/replies.yml` runs `scripts/reply_comments.py` 5x a day (08:43, 13:43, 19:43, 23:43, 04:43 KSA, about 2 h after each upload goes live). It reads unanswered comments, skips spam/links/abuse/emoji-only, writes short human-sounding scientific replies with the free LLM chain (`LLM_FIRST=groq-safeguard` to save the main models' token budgets), has a second provider fact-check factual answers (otherwise only non-factual replies go out), and posts at most 25 a day (50 units each) with 25-75 s gaps. History is in `config/replies_log.json`. Test without posting: workflow `replies` dispatch with dry_run=true. Tone rules and examples live in `WRITER` in the script; never reply to the same comment twice.
