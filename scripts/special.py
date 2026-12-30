"""Special hand-written long video: specials/<name>.txt (code | narration per shot) -> a full episode.

  python3 scripts/special.py <name> build [--publish-at UTC]    script, metadata, voice, pictures, render, thumbnail (no upload)
  python3 scripts/special.py <name> preview out.jpg k1 k2 ...   stills of shots, no voice needed
"""
import json, os, re, subprocess, sys
from common import EPISODES, ROOT
import skia, scenes, zoom

W, H, FPS = 1920, 1080, 30


def load(name):
    L = [l.strip() for l in (ROOT / "specials" / f"{name}.txt").read_text().splitlines() if "|" in l and not l.startswith("#")]
    shots, prev = [], 0.0
    for i, l in enumerate(L, 1):
        code, text = (x.strip() for x in l.split("|", 1)); d = {"id": i, "text": text}
        if re.fullmatch(r"z-?[\d.]+", code):
            n = float(code[1:]); d.update(a=prev, b=n, egg=n <= -14.05 and n > -15); prev = n
        else:
            assert scenes.clean(code) and code == "{type}:{mode}".format(**scenes.clean(code)), code; d["scene"] = scenes.clean(code)
        shots.append(d)
    return shots


def still(d, t, dur):
    s = skia.Surface(W, H); c = s.getCanvas(); c.clear(scenes.col(scenes.NAVY))
    if "scene" in d:
        return scenes.frame(d["scene"], t, dur, W, H, 11 + d["id"] * 7)
    gap = abs(d["b"] - d["a"]); mv = min(dur * .8, 1.6 + .30 * gap ** .75)
    n = d["a"] + (d["b"] - d["a"]) * scenes.ease(t / mv) + .10 * scenes.ease(t / dur) * (1 if d["b"] >= 0 else -1) * (gap > 0)
    v = scenes.S(c, W, H, t + d["id"] * 3.1, dur, None, 17)
    v.lineup = "all the other planets" in d["text"]
    if gap < .5 and abs(n) > .5:  # we stay at this stop: the camera moves in on the object instead of standing still
        q = scenes.ease(t / dur); q = q if d["id"] % 2 else 1 - q; k = 1.14 + .26 * q; fx, fy = W * (.40 + .10 * (d["id"] % 3) / 2), H * (.46 if d["b"] > 14 or d["b"] < 0 else .62)
        c.save(); c.translate(fx, fy); c.scale(k, k); c.translate(-fx, -fy)
        zoom.draw(v, n, hud=False, egg=d.get("egg", False)); c.restore(); zoom.draw_hud(v, n)
    else:
        zoom.draw(v, n, egg=d.get("egg", False))
    return s


def clip(args):
    d, dur, path = args
    n = round(dur * FPS)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(still(d, i / FPS, dur).makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"shot {d['id']} failed")
    return d["id"]


def build(name, publish_at, voice_only=False):
    import prep
    shots = load(name); meta = json.loads((ROOT / "specials" / f"{name}.json").read_text()); slug = meta.pop("slug"); ep = EPISODES / slug; ep.mkdir(exist_ok=True)
    (ep / "script.txt").write_text(" ".join(s["text"] for s in shots) + "\n")
    meta.update(format="long", privacy="private", publishAt=publish_at, slot="long"); (ep / "metadata.json").write_text(json.dumps(meta, indent=1))
    rows = [{"id": s["id"], "at": " ".join(s["text"].split()[:5]), "desc": s["text"][:80], "text": s["text"], "queries": [], "motion": "in", "fit": "cover"} for s in shots]
    (ep / "shots.json").write_text(json.dumps(rows, indent=1))
    py = lambda *a: subprocess.run([sys.executable, *a], cwd=ROOT / "scripts", check=True)
    if not (ep / "voice.mp3").exists():
        py("tts.py", slug)
    if voice_only:
        return
    times = prep.shot_times(json.loads((ep / "words.json").read_text()), rows, prep.probe_duration(ep / "voice.mp3") + prep.TAIL)
    print(f"voice {times[-1][0] + times[-1][1]:.0f}s, {len(shots)} shots, longest {max(t[1] for t in times):.1f}s", flush=True)
    (ep / "media").mkdir(exist_ok=True); jobs = [(s, t[1] + prep.XFADE + .35, str(ep / "media" / f"shot{s['id']:03d}.mp4")) for s, t in zip(shots, times)]
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(os.cpu_count(), mp_context=mp.get_context("spawn")) as ex:
        for k, i in enumerate(ex.map(clip, sorted(jobs, key=lambda j: -j[1])), 1):
            if k % 20 == 0:
                print(f"{k}/{len(jobs)} shots drawn", flush=True)
    (ep / "media.json").write_text(json.dumps([{"shot": s["id"], "file": f"media/shot{s['id']:03d}.mp4", "kind": "video", "source": "scene", "page": "generated", "credit": "Cosmic Frontier Science"} for s in shots], indent=1))
    py("prep.py", slug, "long"); py("render_fast.py", slug); py("finalize.py", slug)
    im = thumb_bg(ep / "thumb_bg_src.png"); py("thumbnail.py", slug, meta["thumb_words"], "--image", str(im))
    print("SPECIAL READY:", slug)


def upload(name, publish_at):
    """The reviewed build (artifact) -> YouTube, private + scheduled. Title, description and thumbnail come from the current files."""
    meta = json.loads((ROOT / "specials" / f"{name}.json").read_text()); slug = meta.pop("slug"); ep = EPISODES / slug
    meta.update(format="long", privacy="private", publishAt=publish_at, slot="long"); (ep / "metadata.json").write_text(json.dumps(meta, indent=1))
    py = lambda *a: subprocess.run([sys.executable, *a], cwd=ROOT / "scripts", check=True)
    py("thumbnail.py", slug, meta["thumb_words"], "--image", str(thumb_bg(ep / "thumb_bg_src.png")))
    py("youtube.py", "upload", slug, str(ep / "final.mp4"))


def thumb_bg(path):
    s = skia.Surface(1280, 720); zoom.draw(scenes.S(s.getCanvas(), 1280, 720, 3, 5, None, 17), 89.5, hud=False, person_x=.575, tall=.84); s.makeImageSnapshot().save(str(path), skia.kPNG); return path


if __name__ == "__main__":
    if sys.argv[2] == "voice":
        build(sys.argv[1], "", True)
    elif sys.argv[2] == "build":
        build(sys.argv[1], sys.argv[sys.argv.index("--publish-at") + 1] if "--publish-at" in sys.argv else "")
    elif sys.argv[2] == "upload":
        upload(sys.argv[1], sys.argv[sys.argv.index("--publish-at") + 1])
    else:
        from PIL import Image
        S = {s["id"]: s for s in load(sys.argv[1])}; ks = [int(k) for k in sys.argv[4:]] or [k for k, s in S.items() if "a" in s and (s["a"] != s["b"])]
        ims = []
        for k in ks:
            ims.append(Image.fromarray(still(S[k], 8, 10).makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)).convert("RGB").resize((480, 270)))
        sh = Image.new("RGB", (4 * 480, (len(ims) + 3) // 4 * 270)); [sh.paste(im, (i % 4 * 480, i // 4 * 270)) for i, im in enumerate(ims)]; sh.save(sys.argv[3], quality=86); print(ks)
