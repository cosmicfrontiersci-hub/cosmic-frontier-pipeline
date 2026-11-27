"""Friday compilation (20+ minutes) from recent long-form episodes, rebuilt from their recipes in the repo.

  python3 scripts/compile_week.py <compilation-slug> [--min-minutes 20]

Takes long-form episodes (metadata.json "format": "long") newest first until the total passes the minimum,
rebuilds any that lack final.mp4 (voice, footage picks, prep, fast render, mux), then joins them oldest-first
with a 1.5 s branded bumper between parts.
"""
import json, subprocess, sys
from common import EPISODES, ROOT, episode_dir

HERE = ROOT / "scripts"


def sh(*args):
    subprocess.run([sys.executable, *args], check=True, cwd=HERE)


def duration(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout
    return float(out.strip() or 0)


def rebuild(slug):
    ep = EPISODES / slug
    if (ep / "final.mp4").exists():
        return ep / "final.mp4"
    if not (ep / "voice.mp3").exists():
        sh("tts.py", slug)
    sh("fetch_media.py", "download", slug)
    sh("prep.py", slug, "long")
    sh("render_fast.py", slug)
    sh("finalize.py", slug)
    return ep / "final.mp4"


def main(out_slug, min_minutes=20.0):
    longs = sorted([d.name for d in EPISODES.iterdir() if (d / "metadata.json").exists()
                    and json.loads((d / "metadata.json").read_text()).get("format") == "long"], reverse=True)
    picked, total = [], 0.0
    for slug in longs:
        f = rebuild(slug)
        picked.append(f)
        total += duration(f)
        if total >= min_minutes * 60:
            break
    if total < min_minutes * 60:
        raise SystemExit(f"Only {total/60:.1f} min of long-form available; need {min_minutes}.")
    picked.reverse()
    out = episode_dir(out_slug)
    bumper = out / "bumper.mp4"
    logo = ROOT / "branding" / "out" / "cfs_logo_800.png"
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", str(logo), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1.5",
                    "-vf", "scale=560:560,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x050816,fps=30,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-shortest", str(bumper)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    parts = []
    for i, f in enumerate(picked):
        if i:
            parts.append(bumper)
        parts.append(f)
    lst = out / "parts.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    # Re-encode while joining so differing parts never break the stream.
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-vf", "fps=30,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-movflags", "+faststart", str(out / "final.mp4")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    (out / "parts.json").write_text(json.dumps([p.parent.name for p in picked], indent=1))
    print(f"compilation: {duration(out / 'final.mp4')/60:.1f} min from {[p.parent.name for p in picked]}")


if __name__ == "__main__":
    mm = float(sys.argv[sys.argv.index("--min-minutes") + 1]) if "--min-minutes" in sys.argv else 20.0
    main(sys.argv[1], mm)
