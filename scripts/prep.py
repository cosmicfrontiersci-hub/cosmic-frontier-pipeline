"""Prepare an episode for rendering.

  python3 scripts/prep.py <slug>

- shot timings from words.json + shots.json ("at" = first words of the shot)
- every shot -> 1080x1920 (or 1920x1080) 30 fps H.264 clip, centre-cropped (cover) or letterboxed on black (contain)
- original ambient space pad generated with FFmpeg (no licensing issues)
- audio mix: voice -14 LUFS, music -24 LUFS
- remotion/public/ep/props.json for the Remotion composition
"""
import json, re, shutil, subprocess, sys
from common import CFG, ROOT, episode_dir

FPS = 30
TAIL = 0.35  # seconds after the last word (keeps the Shorts loop tight)
XFADE = 8 / FPS


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def probe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def norm(t):
    return re.sub(r"[^a-z0-9']", "", t.lower())


def split_words(words):
    """The voice engine sometimes returns two spoken words as one timing entry (for example Every place):
    split them so phrase matching works word by word."""
    out = []
    for w in words:
        parts = w["text"].split() or [w["text"]]
        for k, part in enumerate(parts):
            out.append({**w, "text": part, "start": w["start"] + (w["end"] - w["start"]) * k / len(parts)})
    return out


def shot_times(words, shots, total):
    words = split_words(words)
    toks = [norm(w["text"]) for w in words]
    starts, i = [], 0
    for s in shots:
        target = [norm(x) for x in s["at"].split()]
        for j in range(i, len(toks) - len(target) + 1):
            if toks[j:j + len(target)] == target:
                starts.append(0.0 if not starts else words[j]["start"])
                i = j + 1
                break
        else:
            raise SystemExit(f"Shot {s['id']}: could not find '{s['at']}' in the voiceover words")
    ends = starts[1:] + [total]
    return [(a, b - a) for a, b in zip(starts, ends)]


def chapter_times(ep, words):
    """metadata.json "chapters": [{"at": "<first words>", "title": "..."}] -> chapters.json (+ section cards)."""
    meta_f = ep / "metadata.json"
    meta = json.loads(meta_f.read_text()) if meta_f.exists() else {}
    chs = meta.get("chapters") or []
    if not chs:
        return [], []
    words = split_words(words)
    toks = [norm(w["text"]) for w in words]
    out, i = [], 0
    for c in chs:
        target = [norm(x) for x in c["at"].split()]
        for j in range(i, len(toks) - len(target) + 1):
            if toks[j:j + len(target)] == target:
                out.append({"start": 0.0 if j == 0 else round(words[j]["start"], 2), "title": c["title"]})
                i = j + 1
                break
        else:
            raise SystemExit(f"Chapter '{c['title']}': could not find '{c['at']}' in the voiceover words")
    if out[0]["start"] > 0:
        out.insert(0, {"start": 0.0, "title": "Intro"})
    (ep / "chapters.json").write_text(json.dumps(out, indent=1))
    cards = [{"from": c["start"], "dur": 2.8, "title": c["title"], "kicker": f"Part {n}"} for n, c in enumerate(out[1:], 2)]
    return out, ([] if meta.get("section_cards") is False else cards)


def make_clip(src, out, dur, fit, w, h):
    need = dur + XFADE + 0.3
    vf_cover = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},fps={FPS},setsar=1"
    vf_contain = f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,fps={FPS},setsar=1"
    vf = vf_contain if fit == "contain" else vf_cover
    enc = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p"]
    if src.suffix.lower() in (".jpg", ".jpeg", ".png"):
        run(["ffmpeg", "-y", "-loop", "1", "-i", str(src), "-t", f"{need:.3f}", "-vf", vf, *enc, str(out)])
    else:
        sd = probe_duration(src)
        ss = max(0.0, min(1.0, sd - need - 0.1))
        loop = ["-stream_loop", "-1"] if sd < need + ss else []
        run(["ffmpeg", "-y", *loop, "-ss", f"{ss:.2f}", "-i", str(src), "-t", f"{need:.3f}", "-vf", vf, *enc, str(out)])


def ambient_pad(out, seconds):
    """Slow, evolving A-minor(add9) synth pad with soft filtered 'space wind'. Original, royalty-free."""
    def voice(f, rate, phase, amp):
        return f"{amp}*sin(2*PI*{f}*t+{phase})*(0.55+0.45*sin(2*PI*{rate}*t+{phase}))"
    left = "+".join([voice(55, 0.031, 0, 0.20), voice(110.3, 0.05, 0.4, 0.16), voice(164.6, 0.07, 1.1, 0.12), voice(220.8, 0.043, 2.0, 0.09), voice(246.5, 0.061, 2.7, 0.06), voice(329.2, 0.037, 0.9, 0.05)])
    right = "+".join([voice(55.1, 0.029, 0.3, 0.20), voice(109.7, 0.053, 1.0, 0.16), voice(165.0, 0.066, 0.2, 0.12), voice(219.6, 0.047, 1.5, 0.09), voice(247.2, 0.058, 0.6, 0.06), voice(330.1, 0.041, 2.2, 0.05)])
    pad = f"aevalsrc='{left}|{right}':s=48000:d={seconds:.2f}"
    wind = f"anoisesrc=color=pink:amplitude=0.06:d={seconds:.2f}:r=48000"
    fc = ("[0:a]lowpass=f=1400,aecho=0.8:0.6:180|360|720:0.35|0.25|0.15[p];"
          "[1:a]bandpass=f=500:width_type=q:w=0.6,volume='0.5+0.5*sin(2*PI*0.04*t)':eval=frame,pan=stereo|c0=c0|c1=c0[n];"
          f"[p][n]amix=inputs=2:weights='1 0.6':normalize=0,afade=t=in:d=1.5,afade=t=out:st={max(0, seconds - 1.2):.2f}:d=1.2[m]")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", pad, "-f", "lavfi", "-i", wind, "-filter_complex", fc, "-map", "[m]", "-c:a", "pcm_s16le", str(out)])


def loudnorm(src, out, target, tp=-1.5):
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", f"loudnorm=I={target}:TP={tp}:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    af = (f"loudnorm=I={target}:TP={tp}:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample=48000")
    run(["ffmpeg", "-y", "-i", str(src), "-af", af, "-ac", "2", "-c:a", "pcm_s16le", str(out)])


def main(slug, fmt="short"):
    ep = episode_dir(slug)
    f = CFG["formats"][fmt]
    W, H = f["width"], f["height"]
    words = json.loads((ep / "words.json").read_text())
    shots = json.loads((ep / "shots.json").read_text())
    media = {m["shot"]: ep / m["file"] for m in json.loads((ep / "media.json").read_text())}
    voice_len = probe_duration(ep / "voice.mp3")
    if voice_len < words[-1]["end"] - 1.0:
        raise SystemExit(f"voice.mp3 is {voice_len:.1f}s but the words run to {words[-1]['end']:.1f}s: the voice is cut off, not building")
    total = round(voice_len + TAIL, 2)
    times = shot_times(words, shots, total)

    pub = ROOT / "remotion" / "public" / "ep"
    if pub.exists():
        shutil.rmtree(pub)
    (pub / "clips").mkdir(parents=True)
    props_shots = []
    for s, (start, dur) in zip(shots, times):
        out = pub / "clips" / f"shot{s['id']:02d}.mp4"
        make_clip(media[s["id"]], out, dur, s.get("fit", "cover"), W, H)
        props_shots.append({"src": f"ep/clips/{out.name}", "from": round(start, 3), "dur": round(dur, 3), "motion": s.get("motion", "in")})
        print(f"shot {s['id']:>2}: {start:6.2f}s  +{dur:5.2f}s  {s['desc']}")

    work = ep / "audio"
    work.mkdir(exist_ok=True)
    ambient_pad(work / "music_raw.wav", total)
    loudnorm(ep / "voice.mp3", work / "voice_norm.wav", -14)
    loudnorm(work / "music_raw.wav", work / "music_norm.wav", CFG["audio"]["music_db"], tp=-6)
    run(["ffmpeg", "-y", "-i", str(work / "voice_norm.wav"), "-i", str(work / "music_norm.wav"), "-filter_complex",
         f"[0:a]apad[v];[v][1:a]amix=inputs=2:normalize=0:duration=longest,atrim=0:{total},alimiter=limit=0.9[a]", "-map", "[a]", "-c:a", "pcm_s16le", str(ep / "mix.wav")])

    chapters, cards = chapter_times(ep, words)
    props = {"width": W, "height": H, "fps": FPS, "durationInFrames": round(total * FPS), "shots": props_shots, "words": words,
             "captions": True, "cards": cards if fmt != "short" else []}
    (pub / "props.json").write_text(json.dumps(props))
    print(f"total {total}s = {props['durationInFrames']} frames; props -> {pub / 'props.json'}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "short")
