# Cosmic Frontier Science — daily run book

Channel: **Cosmic Frontier Science** · `UCwjvFS7uHZMnIa4AHq1B_LA` · @CosmicFrontierScience360 · Google account cosmicfrontiersci@gmail.com
Chrome for this channel: **Browser 2 (Windows)** `ca1f6053-a07b-4642-b242-a96b1a30e3af`. Never use `7b5714f3-607e-4004-bd92-979754b4a42c` (poetry channel).

## Hard rules
- Before any YouTube action, `python3 scripts/youtube.py whoami` must print `UCwjvFS7uHZMnIa4AHq1B_LA Cosmic Frontier Science`, and in Studio the URL must contain that channel ID and the account/sidebar must show "Cosmic Frontier Science". Otherwise stop and report.
- Never publish directly as Public: every upload is **Scheduled** (private + publishAt) or **Unlisted**.
- Never type passwords or approve Google sign-ins. If the token stops working (invalid_grant), render anyway, send the files to the user, and ask them to redo the sign-in (`scripts/oauth_setup.py`).
- Facts in scripts must be checked with web search the same day. No medical/financial advice, no politics, nothing region-locked.
- Commit only text recipes (script, shots, metadata, words, candidates, media, status). Never commit `secrets/`, media, audio or video.

## 0. Set up the session
```
add_repo cosmicfrontiersci-hub/cosmic-frontier-pipeline (push) → clone → cd into it
CFS_SECRETS_KEY='<from the task prompt>' bash setup.sh        # must end with the whoami line above
python3 scripts/youtube.py apply-pending                     # titles any video the user uploaded by hand
# retry any episode whose status.json says pending_retry before making new ones
```

## 1. Today's line-up (dates in Asia/Riyadh; publish slots in config.schedule, US Eastern)
| Day | Make |
|---|---|
| Every day | 3 Shorts (45–55 s) |
| Sat, Mon, Thu | + 1 long-form (8–10 min, 16:9) |
| Fri | + 1 compilation, 20+ min (`compile_week.py`) |

Topics: `ls episodes` to avoid repeats. Web-search space/science news from the last 48 h (JWST, black holes, missions, physics results). Mix: 1 Short on fresh news, 2 evergreen curiosity hooks (black holes, quantum paradoxes, everyday physics/chemistry). Long-form = a deeper topic, ideally one a recent Short teased.

## 2. Write the recipe — `episodes/YYYY-MM-DD-<slug>/`
- `script.txt` — natural American English, short sentences, plain punctuation, no stage directions.
  - Short: 115–130 words; a shocking fact or visual question in the first 3 s (never "Welcome back"/"In this video"); the last line flows straight back into the first.
  - Long: 1,350–1,550 words; a curiosity re-hook about every 90 s (~200 words); strong open, clear payoff, subscribe line near the end.
- `shots.json` — one shot per 4–6 s of narration: `{"id", "at": "<exact first 2–4 words where the shot starts, verbatim from script>", "desc", "queries": [["pixabay_video","..."],["nasa_image","..."]]}`. Long-form: one query per shot is enough.
- `metadata.json` — `format` (short|long|compilation), `title` (<60 chars, curiosity gap), `description` (2 keyword-rich paragraphs + "Footage: NASA (public domain) and Pixabay." + `#space #science #physics #universe` + 2–3 topic tags; Shorts add `#shorts`), `tags` (15), `privacy`, and `publishAt` (ISO UTC from the schedule slot).

## 3. Build
```
cd scripts
python3 tts.py <slug>                         # Andrew voice + word timings; Short must land 45–55 s (edit words, not speed)
python3 fetch_media.py candidates <slug>      # then Read episodes/<slug>/contact_sheet.jpg
#   set "pick" per shot in shots.json (+ "fit":"contain" for full Sun/planet on black; "motion": in|out|pan)
#   reject: visible text/logos/watermarks, off-topic, low resolution, people as the subject when not needed
python3 fetch_media.py download <slug>
```
- **Short:** `python3 prep.py <slug> short` → `cd ../remotion && npx remotion render src/index.ts Episode ../episodes/<slug>/render_video.mp4 --props=public/ep/props.json --browser-executable=/usr/bin/google-chrome --concurrency=2 --muted --codec=h264 --crf=18 --x264-preset=veryfast --log=error` → `cd ../scripts && python3 finalize.py <slug> --small`
- **Long-form:** `python3 prep.py <slug> long` → `python3 render_fast.py <slug>` → `python3 finalize.py <slug>`
- **Compilation (Fri):** `python3 compile_week.py <date>-weekly-best-of` (rebuilds the week's long-forms from their recipes)
- Check every output: extract 3–4 frames with ffmpeg and look at them; duration in range; finalize prints loudness ≈ −14 LUFS.

## 4. Upload (YouTube Data API — verified working 27 Nov 2026)
For each finished episode, in this order (Shorts first):
1. Set `publishAt` in metadata.json from the schedule: `python3 scripts/youtube.py slot short 0|1|2`, `slot long`, `slot compilation` (US Eastern slots; prints UTC). Leave `privacy` as "private" — publishAt makes it a **Scheduled** video.
2. Upload: `python3 scripts/youtube.py upload <slug> episodes/<slug>/final.mp4` (1080p master; Shorts are detected automatically from the 9:16 shape and <60 s length). It runs the channel guard first and writes status.json.
3. If it prints **LOCKED PRIVATE**, stop all API uploads: send the remaining final.mp4 files to the user (SendUserFile, status proactive) to upload in Studio, write `{"state":"pending_upload"}`, and say why. `apply-pending` will title them once they appear.
4. If YouTube refuses with a quota/limit error, keep the files, write `{"state":"pending_retry"}` and tell the user; the next run retries them first.
5. Optional (only when the Cosmic Frontier Chrome, `ca1f6053-a07b-4642-b242-a96b1a30e3af`, is connected): in Studio set each Short's **Related video** to the newest long-form (`python3 scripts/youtube.py latest --long`). The API cannot set this field.

## 5. Finish
`git add episodes/*/{script.txt,shots.json,metadata.json,words.json,candidates.json,media.json,status.json}` + any code fixes → commit → push to `main`.
Send the user one short message: what was made, titles, scheduled times (Riyadh time too), files waiting for manual upload, and anything that needs attention.
