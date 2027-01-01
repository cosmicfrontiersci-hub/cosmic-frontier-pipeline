"""Voiceover with Edge-TTS (en-US-AndrewNeural) plus word timings for captions.

  python3 scripts/tts.py <episode-slug>
Reads episodes/<slug>/script.txt, writes voice.mp3 and words.json ([{text, start, end}] in seconds).

The script is voiced in chunks of a few sentences (about 600 characters). Every chunk's audio length is checked against its
word timings and retried when the free service returned a cut-off stream; the chunks are then joined with measured offsets.
"""
import hashlib, shutil
import asyncio, json, re, subprocess, sys, time
from common import ROOT, CFG, episode_dir
import edge_tts

CHUNK_CHARS = 600


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def chunks(text, limit=CHUNK_CHARS):
    sents = re.split(r"(?<=[.!?])\s+", text.strip())
    out, cur = [], ""
    for s in sents:
        if cur and len(cur) + len(s) + 1 > limit:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


async def synth(text: str, out_mp3):
    v = CFG["voice"]
    comm = edge_tts.Communicate(text, v["voice"], rate=v["rate"], pitch=v["pitch"], boundary="WordBoundary")
    words = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"text": chunk["text"], "start": round(start, 3), "end": round(start + chunk["duration"] / 1e7, 3)})
    return words


def synth_checked(text, out_mp3, waits=(3, 10, 30, 60, 90, 150, 240, 300, 300, 0)):
    """One chunk, retried until the audio is as long as its word timings say (a cut-off stream is shorter)."""
    last = None
    for attempt, wait in enumerate(waits):
        try:
            words = asyncio.run(asyncio.wait_for(synth(text, out_mp3), 120))  # a dead connection must not hang the build
            if not words:
                raise RuntimeError("no word timings")
            dur, expect = probe(out_mp3), words[-1]["end"]
            if dur < expect - 0.6:
                raise RuntimeError(f"audio {dur:.1f}s is shorter than its timings {expect:.1f}s")
            return words, dur
        except Exception as e:
            last = e
            print(f"Edge-TTS chunk attempt {attempt + 1} failed: {type(e).__name__}: {str(e)[:140]}", flush=True)
            if not wait:
                raise
            time.sleep(wait)
    raise last


def main(slug):
    ep = episode_dir(slug)
    text = (ep / "script.txt").read_text().strip()
    try:  # one video may be read a little slower or faster than the channel default
        rate = json.loads((ep / "metadata.json").read_text()).get("voice_rate")
        if rate:
            CFG["voice"] = dict(CFG["voice"], rate=rate)
    except FileNotFoundError:
        pass
    parts = chunks(text)
    work = ep / "tts_parts"
    work.mkdir(exist_ok=True)
    words, offset, files = [], 0.0, []
    for i, part in enumerate(parts):
        mp3 = work / f"p{i:03d}.mp3"
        # Very long scripts (specials): one request about every 45 s, because the free service stops answering after a burst of ~16,
        # and every finished chunk is kept in tts_cache/ so a later run continues instead of starting again.
        special = len(parts) > 14
        keep = ROOT / "tts_cache" / hashlib.sha256((json.dumps(CFG["voice"], sort_keys=True) + part).encode()).hexdigest()[:20]
        if special and keep.with_suffix(".json").exists():
            shutil.copy(keep.with_suffix(".mp3"), mp3)
            w, dur = json.loads(keep.with_suffix(".json").read_text())
            print(f"voice {i + 1}/{len(parts)} (kept)", flush=True)
        else:
            w, dur = synth_checked(part, mp3, (15, 20, 30, 45, 60, 90, 120, 180, 300, 300, 600, 0)) if special else synth_checked(part, mp3)
            if special:
                keep.parent.mkdir(exist_ok=True)
                shutil.copy(mp3, keep.with_suffix(".mp3"))
                keep.with_suffix(".json").write_text(json.dumps([w, dur]))
            if len(parts) > 6:
                print(f"voice {i + 1}/{len(parts)}", flush=True)
                time.sleep((45 if len(parts) > 32 else 30) if special else 4)
        for x in w:
            words.append({"text": x["text"], "start": round(x["start"] + offset, 3), "end": round(x["end"] + offset, 3)})
        wav = mp3.with_suffix(".wav")  # exact length, so timings never drift over many chunks (MP3 joins lose a few ms each)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-af", "apad", "-t", f"{dur:.6f}", "-ar", "48000", "-ac", "1", str(wav)], check=True)
        mp3.unlink()
        offset += dur
        files.append(wav)
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in files))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "libmp3lame", "-b:a", "128k", str(ep / "voice.mp3")], check=True)
    total = probe(ep / "voice.mp3")
    if total < words[-1]["end"] - 1.0:
        raise SystemExit(f"voice.mp3 is {total:.1f}s but the words run to {words[-1]['end']:.1f}s: refusing to continue")
    (ep / "words.json").write_text(json.dumps(words, indent=1))
    for p in files + [lst]:
        p.unlink()
    work.rmdir()
    print(f"{len(words)} words in {len(parts)} chunks, voice ends at {words[-1]['end']:.1f}s (file {total:.1f}s) -> {ep / 'voice.mp3'}")


if __name__ == "__main__":
    main(sys.argv[1])
