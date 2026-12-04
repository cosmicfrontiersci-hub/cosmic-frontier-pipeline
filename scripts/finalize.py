"""Mux the Remotion render with the audio mix and check the result.

  python3 scripts/finalize.py <slug> [--small]
-> episodes/<slug>/final.mp4 (1080p, upload this)
   --small also writes final_720p_small.mp4 (<= 3.5 MB, for automatic browser upload of Shorts)
"""
import json, re, subprocess, sys
from common import episode_dir


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def loudness(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    j = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
    return float(j["input_i"]), float(j["input_tp"])


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def main(slug, small=False):
    ep = episode_dir(slug)
    final = ep / "final.mp4"
    run(["ffmpeg", "-y", "-i", str(ep / "render_video.mp4"), "-i", str(ep / "mix.wav"), "-map", "0:v", "-map", "1:a",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(final)])
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=width,height,codec_name",
                                      "-of", "json", str(final)], capture_output=True, text=True).stdout)
    want = min(probe_dur(ep / "render_video.mp4"), probe_dur(ep / "mix.wav"))
    got = float(info["format"]["duration"])
    if got < want - 1.5 or probe_dur(ep / "mix.wav") < probe_dur(ep / "render_video.mp4") - 1.5:
        raise SystemExit(f"final.mp4 is {got:.1f}s but video is {probe_dur(ep / 'render_video.mp4'):.1f}s and audio {probe_dur(ep / 'mix.wav'):.1f}s: refusing to upload a cut video")
    i, tp = loudness(final)
    v = next(s for s in info["streams"] if s.get("width"))
    print(f"final.mp4: {v['width']}x{v['height']}, {float(info['format']['duration']):.2f}s, "
          f"{int(info['format']['size'])/1e6:.1f} MB, loudness {i:.1f} LUFS, true peak {tp:.1f} dBTP")
    if small:
        dur = float(info["format"]["duration"])
        kbps = int((3.4e6 * 8 / dur - 96e3) / 1000)
        out = ep / "final_720p_small.mp4"
        common = ["-vf", "scale=720:1280:flags=lanczos", "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k"]
        run(["ffmpeg", "-y", "-i", str(final), *common, "-pass", "1", "-passlogfile", "/tmp/cfs2pass", "-an", "-f", "mp4", "/dev/null"])
        run(["ffmpeg", "-y", "-i", str(final), *common, "-pass", "2", "-passlogfile", "/tmp/cfs2pass", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out)])
        print(f"{out.name}: {out.stat().st_size/1e6:.2f} MB at {kbps} kbps video")


if __name__ == "__main__":
    main(sys.argv[1], "--small" in sys.argv)
