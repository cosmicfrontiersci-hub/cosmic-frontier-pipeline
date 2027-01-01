"""Storyboards for the hand-written long scripts: every shot's picture on one sheet, BEFORE the video is built.

  python3 scripts/storyboard.py 2 3 4        -> boards/N-1.jpg ... + boards/N.json (sentence -> picture). Needs no voice, no AI, no upload.
Review the sheets, then: python3 scripts/storyboard.py approve boards/N.json [shot numbers to replace by an animated scene]
"""
import io, json, shutil, subprocess, sys, time
from common import EPISODES, ROOT
import bank_series, fetch_media as fm, generate_script as g, scenes, skia
from PIL import Image, ImageDraw, ImageFont

OUT = ROOT / "boards"


def board(i):
    h, ps, ch = bank_series.load(i)
    slug = f"0000-board-{i}"; ep = EPISODES / slug
    ep.mkdir(exist_ok=True)
    text = " ".join(t for _, t in ps)
    g.write_episode(slug, "long", {"title": h["title"], "script": text, "_scenes": ps, "_hand": True, "_board": i, "_thumb_scene": h["thumbscene"], "_words": bank_series.words(h), "tags": []}, "2030-01-01T00:00:00Z", h["playlist"], "long")
    t, words = 0.0, []
    for w in text.split():
        words.append({"text": w.strip(".,?!"), "start": round(t, 3), "end": round(t + .3, 3)}); t += .335
    (ep / "words.json").write_text(json.dumps(words))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(t), "-b:a", "32k", str(ep / "voice.mp3")], check=True)
    fm.auto(slug, "long")
    shots = json.loads((ep / "shots.json").read_text()); cands = json.loads((ep / "candidates.json").read_text())
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11); cols, W, H = 10, 224, 126
    keep, pics = {}, []
    for s in shots:
        c = cands[str(s["id"])][0]
        if c["src"] == "scene":
            im = Image.fromarray(scenes.frame(c["scene"], 2.2, 5, 448, 252, c["seed"]).makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)).convert("RGB"); keep[s["text"]] = None
        else:
            keep[s["text"]] = {k: c[k] for k in ("src", "kind", "id", "url", "thumb", "page", "credit", "tags") if k in c}
            im = None
            for wait in (4, 15, 40, 60, 0):  # the photo site limits how fast previews may be fetched
                try:
                    im = Image.open(io.BytesIO(fm.http_bytes(c["thumb"], 30))).convert("RGB"); break
                except Exception:
                    time.sleep(wait)
            im = im or Image.new("RGB", (448, 252), (90, 0, 0))
            time.sleep(0.8 if c["src"] == "pixabay" else 0)
            r = max(W / im.width, H / im.height); im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1)); x, y = (im.width - W) // 2, (im.height - H) // 2; im = im.crop((x, y, x + W, y + H))
        pics.append((s, c, im.resize((W, H))))
    OUT.mkdir(exist_ok=True)
    (OUT / f"{i}.json").write_text(json.dumps(keep, indent=1))
    for p in range(0, len(pics), 120):
        part = pics[p:p + 120]; sh = Image.new("RGB", (cols * (W + 4), -(-len(part) // cols) * (H + 32)), (10, 12, 22)); d = ImageDraw.Draw(sh)
        for k, (s, c, im) in enumerate(part):
            x, y = k % cols * (W + 4), k // cols * (H + 32); sh.paste(im, (x, y)); tx = f"{s['id']} {s['text']}"
            d.text((x + 2, y + H + 1), tx[:38], font=f, fill=(255, 215, 120)); d.text((x + 2, y + H + 14), tx[38:76], font=f, fill=(200, 210, 235))
        sh.save(OUT / f"{i}-{p // 120 + 1}.jpg", quality=80)
    shutil.rmtree(ep)
    print(f"board {i}: {len(pics)} shots, {sum(1 for v in keep.values() if v)} real pictures", flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "approve":
        d = json.loads(open(a[1]).read()); ks = list(d)
        for n in a[2:]:
            d[ks[int(n) - 1]] = None
        o = ROOT / "config" / "storyboards"; o.mkdir(exist_ok=True)
        (o / a[1].split("/")[-1]).write_text(json.dumps(d, indent=1))
        print("approved", a[1], sum(1 for v in d.values() if v), "pictures")
    else:
        for i in a:
            board(int(i))
