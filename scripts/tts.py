"""Voiceover with Edge-TTS (en-US-AndrewNeural) plus word timings for captions.

  python3 scripts/tts.py <episode-slug>
Reads episodes/<slug>/script.txt, writes voice.mp3 and words.json ([{text, start, end}] in seconds).
"""
import asyncio, json, sys, time
from common import CFG, episode_dir
import edge_tts


async def synth(text: str, out_mp3, out_words):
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
    out_words.write_text(json.dumps(words, indent=1))
    return words


if __name__ == "__main__":
    ep = episode_dir(sys.argv[1])
    text = (ep / "script.txt").read_text().strip()
    for attempt, wait in enumerate((5, 15, 30, 60, 90, 0)):  # the free Edge service sometimes drops a connection: retry the same voice
        try:
            words = asyncio.run(synth(text, ep / "voice.mp3", ep / "words.json"))
            break
        except Exception as e:
            print(f"Edge-TTS attempt {attempt + 1} failed: {type(e).__name__}: {str(e)[:120]}", flush=True)
            if not wait:
                raise
            time.sleep(wait)
    print(f"{len(words)} words, voice ends at {words[-1]['end']:.1f}s -> {ep / 'voice.mp3'}")
