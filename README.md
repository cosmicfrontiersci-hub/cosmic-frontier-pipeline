# Cosmic Frontier Science — production workspace

Separate from the poetry channel. Channel: Cosmic Frontier Science (`UCwjvFS7uHZMnIa4AHq1B_LA`, @CosmicFrontierScience360).

```
config/      channel.json — channel IDs, voice, formats, audio levels, upload rules
scripts/     pipeline steps (tts, fetch media, contact sheet, render, metadata)
remotion/    Remotion compositions for Shorts (9:16) and long-form (16:9)
branding/    src/brand.html (logo, banner, watermark in code) -> out/*.png|jpg
assets/      music/ (ambient beds, -24 dB under voice), fonts/
episodes/    one folder per video: YYYY-MM-DD-slug/{script.txt, voice.mp3, media/, contact_sheet.jpg, render.mp4, metadata.json}
secrets/     client_secret.json + token_cosmic_frontier.json (never shared or committed)
logs/        run logs
```

Pipeline: script (Claude) -> Edge-TTS en-US-AndrewNeural -> Pixabay + NASA media -> contact sheet check -> Remotion/FFmpeg render (zoom/pan, captions, music at -24 dB) -> upload via YouTube Studio -> metadata/thumbnail/playlist via YouTube Data API.

Network notes: Edge-TTS needs Python to trust the proxy CA (/root/.ccr/ca-bundle.crt).

## Running it
- Fresh session: `CFS_SECRETS_KEY=<key> bash setup.sh` (installs packages, decrypts `secrets.enc`, checks the channel).
- Daily steps, upload rules and the weekly cadence: see **RUNBOOK.md**.
- Cadence: 3 Shorts every day · long-form Sat/Mon/Thu · 20+ min compilation Fri.
- Re-do Google sign-in: `python3 scripts/oauth_setup.py url`, then `exchange "<redirect URL>"`; re-encrypt secrets into `secrets.enc`.

## GitHub Actions
Everything runs automatically from `.github/workflows/auto_publish.yml` (see RUNBOOK.md, section A). Required secrets: GROQ_API_KEY, OPENROUTER_API_KEY, PIXABAY_API_KEY, CLIENT_SECRET_JSON, TOKEN_COSMIC_JSON (optional TOKEN_SHARED_JSON).
