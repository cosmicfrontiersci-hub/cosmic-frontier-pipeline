# MASTER AUTONOMOUS PRODUCTION SYSTEM — COSMIC FRONTIER SCIENCE
Channel Name: Cosmic Frontier Science
Handle: @CosmicFrontierScience360
Channel ID: UCwjvFS7uHZMnIa4AHq1B_LA
Repository: cosmicfrontiersci-hub/cosmic-frontier-pipeline
Google Cloud Project: Frontier Science API (Dedicated 10,000 units/day quota)

## 1. CORE MISSION & COMPETITIVE BENCHMARKS
Produce high-retention, monetizable science and space videos modeled on the highest-performing formats in the niche (Kurzgesagt cosmic scale, Veritasium paradoxes, NileRed transformations, What If hypotheticals, and Anton Petrov JWST/space discoveries):
- **Language:** Natural, conversational American English (short, punchy sentences with standard punctuation so Edge-TTS `en-US-AndrewNeural` sounds completely human with zero pronunciation fixes).
- **Audience:** Global English-speaking viewers (US, UK, Canada, Europe, global STEM enthusiasts). Zero region-locked references.

## 2. EXACT UPLOAD LIMITS & WEEKLY SCHEDULE (ALL TIMES IN KSA / GMT+3)
Never exceed 4 uploads per day so API usage stays safely under our 10,000-unit daily quota:
- **DAILY SHORTS (3 per day, every day | 45–55 seconds | 115–130 words | 1080x1920):**
  1. Short #1 (Space / Black Holes / JWST): Scheduled for **17:00 KSA**
  2. Short #2 (Quantum Physics / Universe Scale): Scheduled for **22:00 KSA**
  3. Short #3 (Everyday Physics / Chemistry "What If"): Scheduled for **02:30 KSA**
- **WEEKLY LONG-FORM EXPLAINERS (3 per week | 8–10 minutes | 1,350–1,550 words | 1920x1080):**
  1. **Monday 18:00 KSA:** Space, Black Holes & Cosmology Deep Dive
  2. **Wednesday 18:00 KSA:** Quantum Physics, Time & Universe Paradoxes
  3. **Friday 18:00 KSA:** Everyday Physics & Chemistry Breakdowns ("What Happens If")
- **WEEKLY COMPILATION (1 per week | 20–25 minutes | 1920x1080):**
  1. **Sunday 18:00 KSA:** Thematic 20+ minute anthology combining 3 complementary explainers with a **newly written 40-second opening hook**, **fresh transition bridges** between segments, and **YouTube timestamp chapters (`00:00`, `07:30`, `15:10`)** to ensure 100% compliance with YouTube's Original Content policies.

## 3. SCRIPTWRITING & RETENTION ARCHITECTURE
- **0:00–0:05 Shock Hook:** Open immediately with a counter-intuitive paradox, scale shock, or urgent "What If" question. Never say "Welcome back," "Hello guys," or "In this video."
- **90-Second Re-Hooks (Long-Form):** Every 90 seconds, introduce a new twist, unanswered question, or visual scale comparison to hold average view duration above 55%.
- **Seamless Loop (Shorts):** Write the final sentence of every Short so it grammatically flows straight back into the opening line.
- **Clarity Rule:** Explain every complex equation or astrophysics term using a vivid everyday object analogy.

## 4. CLOUD WORKSPACE PRODUCTION PIPELINE
For every video in a scheduled or manual run:
1. **Voiceover:** Render clean English narration via Edge-TTS (`en-US-AndrewNeural`), normalize loudness via FFmpeg (`-14 LUFS`), and mix subtle ambient space/synth music at `-24 dB`.
2. **Visuals & Contact Sheet Check:** Pull high-resolution clips/images from Pixabay API and NASA public-domain media matching every 4–6 seconds of narration. Inspect on a contact sheet to reject blurry, watermarked, or off-topic frames.
3. **Remotion Assembly (1080p):** Render at crisp 1080p (30fps) with smooth Ken Burns zoom/pan motion, bold cyan/gold/white kinetic captions matching our brand palette (`#0B132B` deep navy, `#00E5FF` cyan, `#FF9E00` gold), and clean section cards.
4. **Thumbnail Generation (Long-Form & Compilations):** Render a 1280x720 high-CTR thumbnail via headless Chrome matching our deep-navy/cyan/gold brand identity with 2–4 bold curiosity words max and a focal cosmic/physics visual.
5. **YouTube Data API Upload & Playlist Routing:**
   - Upload to `UCwjvFS7uHZMnIa4AHq1B_LA` using our dedicated `Frontier Science API` OAuth token.
   - Auto-populate curiosity-gap Title (<60 chars), 2-paragraph keyword-rich Description, 15 SEO tags, `defaultLanguage: "en"`, `madeForKids: false`.
   - Assign automatically to the matching playlist: *Space & Black Holes*, *Quantum Physics & The Universe*, *Everyday Science Experiments*, or *20+ Min Science Documentaries*.
   - Respect current API audit status (set `privacyStatus: "private"` with scheduled publish metadata until Google approves our public upload audit).

---

## Operational notes (kept current by Claude — facts as of 27 Nov 2026)
- **Automation moved to GitHub Actions (28 Nov 2026, Manzoor's decision):** `.github/workflows/auto_publish.yml` builds and uploads every slot on GitHub's servers. There is NO Claude scheduled task any more — Claude only works when Manzoor asks. Scripts come from the free LLM chain (`scripts/llm.py`: Groq `openai/gpt-oss-120b` → OpenRouter `openrouter/free` → GitHub Models `openai/gpt-4o-mini`) built on vetted facts in `config/topics.json` (GitHub Models currently answers every request with a bare "OK" for this repo, so in practice the chain is Groq → OpenRouter; OpenRouter's free cap is 50 requests/day; test providers with workflow kind `llmtest`), and must pass two independent fact-checks or the slot is skipped (nothing uploaded). Footage is picked by rules (>=1080p, duration, tags; `fetch_media.py auto`) instead of contact-sheet review. Long-form renders with the FFmpeg fast renderer by default (`LONG_RENDERER`) to stay inside GitHub's free minutes.
- **Topic choice is demand-driven (28 Nov 2026):** `scripts/trend_scan.py` searches YouTube for every vetted topic (last 30 days, by views), drops off-topic videos with the LLM, and scores real demand (views, videos over 100K/1M, small-channel wins, engagement) into `config/topic_demand.json`. It runs weekly on Saturday 11:37 KSA in GitHub Actions, first discovering 5 new trending topics (`--discover`: 4 broad searches over the last 14 days → LLM ideas → 100K-view evidence + independent fact-check → appended to `config/topics.json`), then rescanning 24 topics (new first, then oldest; ~28 YouTube searches — the project also has a separate daily cap on search requests); `generate_script.py` offers the highest-demand unused topics first and shows the model the best-performing recent video's title as the angle to learn from (never copy).
- **Calls to action + long-form first (29 Nov 2026, Manzoor's request):** every video asks viewers to like, subscribe and tap the bell (Shorts once about two thirds in, long-form after the first re-hook and again at the end; `check()` rejects scripts without it). Long-form (Mon/Wed/Fri) now takes the highest-demand topic across ALL themes and routes to the playlist of that topic's theme; Shorts keep one theme per slot.
- **Shorts lead to long videos (29 Nov 2026):** each Short's description starts with "Watch the full video:" + the newest uploaded long-form on the same theme (until one exists, that theme's playlist), and the spoken line points viewers to the description link. YouTube's "Related video" field cannot be set by API; set it in Studio if wanted.
- **Never-skip safety net (30 Nov 2026):** (1) script generation retries 3x; (2) LLM chain adds a second Groq model (`groq-20b`); (3) `config/spares/` holds fact-checked spare scripts (2 per Short slot, 1 long-form), topped up daily 06:07 KSA by workflow kind `spares` and used automatically if live generation fails; (4) each slot has a rescue cron (16:12, 21:12, 01:42, Mon/Wed/Fri 15:37, Sun 14:37 KSA) that builds only if no video is scheduled for that publish time on YouTube (`run_slot.taken_on_youtube`).
- **Long-form hardening (30 Nov 2026):** long scripts are written in 6 sections of ~240 words (small requests; each Groq model has a 200K tokens/day budget that refills gradually, so spare jobs use `LLM_FIRST=groq-20b`); keyword footage queries replace the LLM if every provider is down; a banked long spare (`config/spares/long-*.json`, written by Claude when the free LLMs are exhausted) is used up only after its episode is built; voice timings split merged words ("Every place") so shots/chapters always match. Full long-form dry run on GitHub passed (33 min).
- **Comment replies (30 Nov 2026, Manzoor's request):** `.github/workflows/replies.yml` runs `scripts/reply_comments.py` 5x a day (08:43, 13:43, 19:43, 23:43, 04:43 KSA, about 2 h after each upload goes live). It reads unanswered comments, skips spam/links/abuse/emoji-only, writes short human-sounding scientific replies with the free LLM chain (`LLM_FIRST=groq-safeguard` to save the main models' token budgets), has a second provider fact-check factual answers (otherwise only non-factual replies go out), and posts at most 25 a day (50 units each) with 25-75 s gaps. History is in `config/replies_log.json`. Test without posting: workflow `replies` dispatch with dry_run=true. Tone rules and examples live in `WRITER` in the script; never reply to the same comment twice.
- **Series-style endings (30 Nov 2026, Manzoor's request):** every video announces the NEXT topic and the promise is kept. `config/next_up.json` holds one planned topic + teaser per slot (short0/1/2/long); `generate_script.add_next_teaser()` picks the highest-demand unused topic, writes a curiosity-gap teaser, appends "And next time: ..." as the last spoken sentence of long-form scripts and "Coming next: ..." to every description (Shorts keep their seamless loop, so no extra spoken line), and the following run of that slot is forced to deliver exactly that topic (`planned_option`); other slots never take a planned topic. No episode numbers. The subscribe line now gives a reason ("never miss the next mystery / chapter of the story"). `tts.py` retries Edge-TTS connection drops (6 tries).
- **Next sign-in (planned):** make Google sign-in permanent by moving the OAuth app from Testing to In production (needs a public home page + privacy policy URL; do it signed in as cosmicfrontiersci@gmail.com) and add the `yt-analytics.readonly` scope in the same `oauth_setup.py` run.
- **Benchmark style guide:** `docs/benchmark-research.md` (Kurzgesagt, Veritasium, NileRed, What If, Anton Petrov — real API data). Follow its title formulas, hook patterns, description and thumbnail rules for every video; refresh it monthly with `scripts/research_channels.py`.
- **How to run a day:** follow `RUNBOOK.md`. Schedule, themes, playlist IDs and palette live in `config/channel.json`; `scripts/youtube.py slot …` turns the KSA slots into publishAt times.
- **Hard rules:** `python3 scripts/youtube.py whoami` must print this channel before any upload; never publish directly as Public; never use Chrome "Browser 1" (poetry channel); never commit `secrets/`.
- **Google sign-in:** the Frontier Science API app is in Testing mode (cosmicfrontiersci@gmail.com is the test user), so its sign-in lasts 7 days. If it lapses, `youtube.py` falls back to the shared poetry-channel project and warns — ask Manzoor to redo `scripts/oauth_setup.py`. Publishing the app needs a public home page + privacy policy.
- **API uploads** were verified on 27 Nov 2026 to stay Unlisted/Scheduled (not locked). Uploads still go out as private + publishAt, per section 5.
- **Channel phone-verified on 28 Nov 2026:** custom thumbnails and videos longer than 15 minutes (Sunday compilations) are enabled. If a thumbnail ever fails, `status.json` notes "thumbnail: FAILED" and a later run retries with `youtube.py thumb`.
- **Playlists** (created 27 Nov 2026): Space & Black Holes, Quantum Physics & The Universe, Everyday Science Experiments, 20+ Min Science Documentaries.
- **Published channel art** (logo, banner, watermark from 27 Nov) uses an earlier, close palette (#050816 / #5CD6FF / #FFC266); video captions, cards and thumbnails use the palette above.
- **Long-form render:** Remotion takes ~70 min for 9 minutes of 1080p on this 2-core workspace — run it in the background and poll; `render_fast.py` (FFmpeg) is the fallback if it fails.
- **Long-form fix + questions ending (3 Dec 2026, Manzoor's report):** Wed 2 Dec long-form never published: Groq daily/per-minute token limits and empty OpenRouter replies killed live generation, and the banked long spare was refused because a *Short* had already used its topic. Now `used_topics(fmt)` only counts topics published in the SAME format (a Short never blocks a long-form deep dive), `make_spares.have()` counts only still-usable spares, the long spare target is 2, and script generation retries 4x (90/240/600 s). Every Short and long-form script gets a spoken invitation to ask questions in the comments (`ensure_question_invite`, added in code so it never depends on the LLM: Shorts as the second-to-last sentence so the loop still works, long-form before the 'And next time' teaser) plus a line in the description. Replies to those comments are handled by `replies.yml`.
- **Footage library (unfinished):** `config/approved_media.json` (98 hand-reviewed Pixabay clips) and `scripts/build_library.py` exist, but the picker does not use the allowlist yet.
