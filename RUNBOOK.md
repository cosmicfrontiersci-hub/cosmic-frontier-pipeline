# Cosmic Frontier Science — daily run book

Channel: **Cosmic Frontier Science** · `UCwjvFS7uHZMnIa4AHq1B_LA` · @CosmicFrontierScience360 · Google account cosmicfrontiersci@gmail.com
Chrome for this channel: **Browser 2 (Windows)** `ca1f6053-a07b-4642-b242-a96b1a30e3af`. Never use `7b5714f3-607e-4004-bd92-979754b4a42c` (poetry channel).

## Hard rules
- Before any YouTube action, `python3 scripts/youtube.py whoami` must print `UCwjvFS7uHZMnIa4AHq1B_LA Cosmic Frontier Science`, and in Studio the URL must contain that channel ID and the account/sidebar must show "Cosmic Frontier Science". Otherwise stop and report.
- Never publish directly as Public. Shorts: **Scheduled** (fallback **Unlisted**). Long-form/compilations go through the manual upload + `apply-pending`.
- Never type passwords or approve Google sign-ins. If Chrome is signed out or unreachable, render anyway, send the files to the user, and report.
- Facts in scripts must be checked with web search the same day. No medical/financial advice, no politics, nothing region-locked.
- Commit only text recipes (script, shots, metadata, words, candidates, media, status). Never commit `secrets/`, media, audio or video.

## 0. Set up the session
```
add_repo cosmicfrontiersci-hub/cosmic-frontier-pipeline (push) → clone → cd into it
CFS_SECRETS_KEY='<from the task prompt>' bash setup.sh        # must end with the whoami line above
python3 scripts/youtube.py apply-pending                     # titles any long-form the user uploaded by hand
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

## 4. Upload
**Shorts (automatic, Chrome):**
1. `select_browser` `ca1f6053-a07b-4642-b242-a96b1a30e3af` → `tabs_context_mcp` (createIfEmpty) → open `https://studio.youtube.com/channel/UCwjvFS7uHZMnIa4AHq1B_LA/videos/upload?d=ud` → verify channel (hard rule).
2. `cp episodes/<slug>/final_720p_small.mp4 /home/claude/<slug>.mp4` (≤ 3.5 MB; Chrome upload limit 3.8 MB) → `find` the file input → `file_upload`.
3. Details: Title, Description, "Show more" → Tags, Video language **English**; Audience **No, it's not made for kids**; Related video → newest long-form (`python3 scripts/youtube.py latest --long`) if one exists.
4. Next → Next → Visibility → **Schedule** at the slot (US Eastern) → Schedule. If scheduling fails: **Unlisted** → Save.
5. `python3 scripts/youtube.py latest` to confirm; write `status.json` `{"state":"uploaded","video_id":"…"}`. If typing into Studio fails, close the dialog (draft) and run `python3 scripts/youtube.py apply <slug> <videoId>`.

**Long-form and compilation (manual until the YouTube API audit passes):**
`cp episodes/<slug>/final.mp4 /home/claude/<slug>.mp4` → SendUserFile (status proactive) with: "Drag this into YouTube Studio → Create → Upload videos on Cosmic Frontier Science, then just close the dialog. Title, description, tags and schedule are applied automatically." → write `status.json` `{"state":"pending_upload"}`. The evening check task runs `apply-pending`.

## 5. Finish
`git add episodes/*/{script.txt,shots.json,metadata.json,words.json,candidates.json,media.json,status.json}` + any code fixes → commit → push to `main`.
Send the user one short message: what was made, titles, scheduled times (Riyadh time too), files waiting for manual upload, and anything that needs attention.
