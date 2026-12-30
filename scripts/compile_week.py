"""Sunday compilation (20-25 min): new opening hook + 3 explainers joined by freshly written, voiced bridges,
with YouTube chapters. Original framing material keeps the compilation within YouTube's reused-content rules.

Before running, build three helper segments as normal 16:9 episodes (format "segment", never uploaded):
  episodes/<comp>-hook     ~40 s new opening hook (about 90 words)
  episodes/<comp>-bridge1  ~15-25 s transition from part 1 into part 2
  episodes/<comp>-bridge2  ~15-25 s transition from part 2 into part 3
each with script.txt, shots.json, metadata.json {"format": "segment"}, built with tts -> fetch_media -> prep long -> render -> finalize.

  python3 scripts/compile_week.py <comp-slug> [part1 part2 part3]
Parts default to the three newest long-form episodes (oldest first). Writes episodes/<comp>/final.mp4,
chapters.json (picked up by youtube.py for the description) and parts.json.
"""
import json, subprocess, sys
from common import EPISODES, ROOT, episode_dir

HERE = ROOT / "scripts"


def probe(p):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                   "format=duration:stream=codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels",
                                   "-of", "json", str(p)], capture_output=True, text=True).stdout)
    sig = tuple(sorted((s.get("codec_name"), s.get("width"), s.get("height"), s.get("r_frame_rate"), s.get("pix_fmt"),
                        s.get("sample_rate"), s.get("channels")) for s in j["streams"]))
    return float(j["format"]["duration"]), sig


def rebuild(slug):
    """Use the episode's final.mp4; rebuild it from its recipe only if it is missing."""
    ep = EPISODES / slug
    if (ep / "final.mp4").exists():
        return ep / "final.mp4"
    run = lambda *a: subprocess.run([sys.executable, *a], check=True, cwd=HERE)
    if not (ep / "voice.mp3").exists():
        run("tts.py", slug)
    run("fetch_media.py", "download", slug)
    run("prep.py", slug, "long")
    run("render_fast.py", slug)
    run("finalize.py", slug)
    return ep / "final.mp4"


def newest_longs(n=3):
    longs = sorted(d.name for d in EPISODES.iterdir() if (d / "metadata.json").exists()
                   and json.loads((d / "metadata.json").read_text()).get("format") == "long"
                   and json.loads((d / "metadata.json").read_text()).get("generated_by") == "llm-chain")  # not the 15-28 minute hand-written ones
    if len(longs) < n:
        raise SystemExit(f"Need {n} long-form episodes, found {len(longs)} - skip this week's compilation.")
    return longs[-n:]


def main(comp, parts=None):
    parts = parts or newest_longs()
    out = episode_dir(comp)
    seg = {k: EPISODES / f"{comp}-{k}" / "final.mp4" for k in ("hook", "bridge1", "bridge2")}
    missing = [k for k, p in seg.items() if not p.exists()]
    if missing:
        raise SystemExit(f"Build these segments first: {', '.join(f'{comp}-{k}' for k in missing)}")
    part_files = [rebuild(s) for s in parts]
    titles = [json.loads((EPISODES / s / "metadata.json").read_text())["title"] for s in parts]
    order = [("hook", seg["hook"], None), ("part", part_files[0], 0), ("bridge", seg["bridge1"], 1),
             ("part", part_files[1], 1), ("bridge", seg["bridge2"], 2), ("part", part_files[2], 2)]

    chapters, t, sigs = [{"start": 0.0, "title": "Intro"}], 0.0, set()
    for kind, f, idx in order:
        dur, sig = probe(f)
        sigs.add(sig)
        if kind == "part" and idx == 0:
            chapters.append({"start": round(t, 2), "title": titles[0]})
        if kind == "bridge":  # the bridge introduces the next part, so that chapter starts here
            chapters.append({"start": round(t, 2), "title": titles[idx]})
        t += dur

    lst = out / "parts.txt"
    lst.write_text("".join(f"file '{f}'\n" for _, f, _ in order))
    final = out / "final.mp4"
    if len(sigs) == 1:  # identical encodes (same pipeline) -> lossless, fast join
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(final)]
    else:
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-vf", "fps=30,format=yuv420p",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
               "-movflags", "+faststart", str(final)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    (out / "chapters.json").write_text(json.dumps(chapters, indent=1))
    (out / "parts.json").write_text(json.dumps({"parts": parts, "segments": [f"{comp}-{k}" for k in seg]}, indent=1))
    total, _ = probe(final)
    flag = "" if 20 * 60 <= total <= 25 * 60 else "  (outside the 20-25 min target)"
    print(f"compilation {total / 60:.1f} min{flag}; chapters: " + ", ".join(f"{int(c['start'])//60:02d}:{int(c['start'])%60:02d} {c['title']}" for c in chapters))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:5] or None)
