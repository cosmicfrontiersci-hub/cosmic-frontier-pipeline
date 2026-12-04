"""Fast FFmpeg renderer for long-form (16:9) and compilations — Remotion is too slow on 2 CPU cores for 8-30 min videos.

  python3 scripts/render_fast.py <slug>
Uses the clips and props.json that prep.py wrote (prep.py <slug> long), joins them with short crossfades,
burns word-highlight captions (ASS) and writes episodes/<slug>/render_video.mp4 (no audio; finalize.py adds it).
"""
import json, subprocess, sys
from common import ROOT, episode_dir

GOLD = "&H00009EFF&"   # #FF9E00 (ASS colours are &HAABBGGRR)
WHITE = "&H00FFFFFF&"
OUTLINE = "&H002B130B&"  # #0B132B
CYAN = "&H00FFE500&"     # #00E5FF


def ts(t):
    h, rem = divmod(max(0.0, t), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def captions_ass(words, W, H, path, cards=()):
    groups, cur = [], []
    for i, w in enumerate(words):
        prev = words[i - 1] if i else None
        chars = sum(len(x["text"]) + 1 for x in cur) + len(w["text"])
        if cur and (len(cur) >= 4 or chars > 26 or (prev and w["start"] - prev["end"] > 0.25)):
            groups.append(cur); cur = []
        cur.append(w)
    if cur:
        groups.append(cur)
    size = 64 if W > H else 78
    margin_v = int(H * 0.10) if W > H else int(H * 0.36)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,Montserrat ExtraBold,{size},{WHITE},{WHITE},{OUTLINE},&H80000000&,-1,0,0,0,100,100,1,0,1,6,3,2,60,60,{margin_v},1",
        f"Style: Card,Montserrat ExtraBold,{62 if W > H else 64},{WHITE},{WHITE},&H402B130B&,&H402B130B&,-1,0,0,0,100,100,1,0,3,28,0,5,80,80,0,1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for c in cards:
        kicker = "{\\fs30\\c" + CYAN + "}" + c.get("kicker", "").upper() + "\\N{\\fs" + str(62 if W > H else 64) + "\\c" + WHITE + "}"
        lines.append(f"Dialogue: 1,{ts(c['from'])},{ts(c['from'] + c['dur'])},Card,,0,0,0,,{{\\fad(350,350)}}{kicker}{c['title']}")
    for gi, g in enumerate(groups):
        g_end = min(groups[gi + 1][0]["start"], g[-1]["end"] + 0.6) if gi + 1 < len(groups) else g[-1]["end"] + 0.4
        for wi, w in enumerate(g):
            a = w["start"]
            b = g[wi + 1]["start"] if wi + 1 < len(g) else g_end
            text = " ".join((("{\\c" + GOLD + "}" + x["text"].upper() + "{\\c" + WHITE + "}") if k == wi else x["text"].upper()) for k, x in enumerate(g))
            if wi == 0 and a > g[0]["start"]:
                a = g[0]["start"]
            lines.append(f"Dialogue: 0,{ts(a)},{ts(b)},Cap,,0,0,0,,{text}")
    path.write_text("\n".join(lines))


def probe_dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def sh(cmd, what):
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode:
        raise SystemExit(f"{what} failed:\n{r.stderr[-1500:]}")
    return r.stderr


def main(slug):
    ep = episode_dir(slug)
    props = json.loads((ROOT / "remotion" / "public" / "ep" / "props.json").read_text())
    W, H, fps = props["width"], props["height"], props["fps"]
    pub = ROOT / "remotion" / "public"
    shots = props["shots"]
    total_frames = props["durationInFrames"]
    total = total_frames / fps
    # 1) Normalise every shot to EXACTLY the frames it needs (hold the last frame if a clip is short), so the join below can never
    #    stop early or drift from the audio, whatever the source clips look like.
    starts = [round(s["from"] * fps) for s in shots] + [total_frames]
    norm = ep / "norm"
    norm.mkdir(exist_ok=True)
    listing = ["ffconcat version 1.0"]
    for i, s in enumerate(shots):
        frames = starts[i + 1] - starts[i]
        src = pub / s["src"]
        out = norm / f"n{i:03d}.mp4"
        have = probe_dur(src)
        if have < frames / fps - 0.05:
            print(f"shot {i}: clip is {have:.2f}s but {frames / fps:.2f}s is needed -> holding the last frame", flush=True)
        sh(["ffmpeg", "-y", "-i", str(src), "-vf", f"fps={fps},tpad=stop_mode=clone:stop_duration=30,setsar=1,format=yuv420p",
            "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-g", str(fps), str(out)], f"normalising shot {i}")
        got = probe_dur(out)
        if got < frames / fps - 0.1:
            raise SystemExit(f"shot {i} came out {got:.2f}s, needed {frames / fps:.2f}s")
        listing.append(f"file '{out}'")
    concat = ep / "concat.txt"
    concat.write_text("\n".join(listing) + "\n")
    base = ep / "base.mp4"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(base)], "joining the shots")
    got = probe_dur(base)
    if abs(got - total) > 1.0:
        raise SystemExit(f"joined video is {got:.1f}s but {total:.1f}s is needed: refusing to continue")
    # 2) burn the captions
    ass = ep / "captions.ass"
    captions_ass(props["words"], W, H, ass, props.get("cards", []))
    fonts = ROOT / "remotion" / "public" / "fonts"
    sh(["ffmpeg", "-y", "-i", str(base), "-vf", f"ass={ass}:fontsdir={fonts}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(ep / "render_video.mp4")], "burning captions")
    got = probe_dur(ep / "render_video.mp4")
    if abs(got - total) > 1.0:
        raise SystemExit(f"render_video.mp4 is {got:.1f}s but {total:.1f}s is needed: refusing to continue")
    for f in list(norm.glob("*.mp4")) + [base]:
        f.unlink()
    norm.rmdir()
    print("render_video.mp4 written", f"({got:.1f}s, {len(shots)} shots)")


if __name__ == "__main__":
    main(sys.argv[1])
