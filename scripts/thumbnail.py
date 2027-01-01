"""1280x720 thumbnail in the brand palette (deep navy / cyan / gold), rendered with headless Chrome.

  python3 scripts/thumbnail.py <slug> "WORD WORD WORD" [--shot N] [--at SECONDS] [--hl N] [--image PATH]

- 2-4 bold curiosity words; word number N (1-based, default last) is gold.
- Background: a clean frame (no captions) from shot N's source footage (default shot 1), --at seconds into it, or --image.
-> episodes/<slug>/thumbnail.jpg
"""
import base64, html, pathlib, subprocess, sys
from common import CFG, ROOT, episode_dir
from playwright.sync_api import sync_playwright

B = CFG["brand"]


def strike(im, globe):
    """The real Earth filling the lower right, with a glowing impact on its edge."""
    import math, random
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    D = 1150; g = globe.resize((D, D), Image.LANCZOS).rotate(-20, Image.BICUBIC); cx, top = 940, 300; x = cx - D // 2
    halo = Image.new("L", im.size, 0); halo.paste(g.getchannel("A"), (x, top)); im.paste((60, 130, 235), (0, 0), halo.filter(ImageFilter.GaussianBlur(40)).point(lambda v: int(v * .7)))
    im.paste(g, (x, top), g)
    def add(base, draw, blur):
        l = Image.new("RGB", im.size); draw(ImageDraw.Draw(l)); return ImageChops.screen(base, l.filter(ImageFilter.GaussianBlur(blur)))
    hx, hy, r = cx - 40, top + 14, random.Random(7)
    im = add(im, lambda d: d.ellipse((hx - 330, hy - 230, hx + 330, hy + 190), fill=(190, 60, 8)), 75)
    im = add(im, lambda d: d.ellipse((hx - 190, hy - 130, hx + 190, hy + 95), fill=(255, 130, 20)), 42)
    rays = [(r.uniform(math.pi * 1.06, math.pi * 1.94), r.uniform(150, 330), r.uniform(3, 9)) for _ in range(90)]
    def ej(d):
        for a, n, w in rays:
            c = (hx + math.cos(a) * n, hy + math.sin(a) * n * .85); b = (hx + math.cos(a) * n * .55, hy + math.sin(a) * n * .5)
            d.line((b, c), fill=(255, 150, 50), width=int(w)); d.ellipse((c[0] - w, c[1] - w, c[0] + w, c[1] + w), fill=(255, 215, 130))
    im = add(add(im, ej, 7), ej, 1.2)
    im = add(im, lambda d: d.polygon([(hx - 14, hy), (hx + 14, hy - 6), (hx + 300, 0), (hx + 215, 0)], fill=(255, 170, 80)), 9)
    return add(im, lambda d: d.ellipse((hx - 95, hy - 62, hx + 95, hy + 46), fill=(255, 250, 225)), 15)


def frame(video, at, out):
    seek = [] if video.suffix.lower() in (".jpg", ".jpeg", ".png") else ["-ss", f"{at:.2f}"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *seek, "-i", str(video), "-frames:v", "1",
                    "-vf", "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720", str(out)], check=True)


def main():
    args = sys.argv[1:]
    slug, words = args[0], args[1].split()
    if not 2 <= len(words) <= 4:
        raise SystemExit("Use 2-4 words.")
    opt = lambda k, d=None: args[args.index(k) + 1] if k in args else d
    hl = int(opt("--hl", len(words))) - 1
    ep = episode_dir(slug)
    bg = pathlib.Path(opt("--image")) if opt("--image") else ep / "thumb_bg.jpg"
    if not opt("--image"):
        import json, scenes
        meta = json.loads((ep / "metadata.json").read_text())
        script = (ep / "script.txt").read_text()[:900] if (ep / "script.txt").exists() else ""
        sc = scenes.clean(meta.get("thumb_scene")) or scenes.pick(meta["title"]) or scenes.pick(meta.get("topic") or "") or scenes.pick(" ".join(words)) or scenes.pick(script)
        if "--shot" in args or not sc:  # a frame of the video itself
            media = {m["shot"]: ep / m["file"] for m in json.loads((ep / "media.json").read_text())}
            frame(media[int(opt("--shot", next(iter(media))))], float(opt("--at", 1.0)), bg)
        else:  # the science itself, big and on the right; the words stay small on the left
            from PIL import Image
            import skia
            real = {"planet:earth": "earth", "planet:venus": "venus", "planet:moon": "moon", "planet:saturn": "saturn", "impact:asteroid": "earth"}.get(f"{sc['type']}:{sc['mode']}")
            if sc == {"type": "planet", "mode": "ice"} and "europa" in (str(meta.get("topic")) + script).lower():
                real = "europa"
            globe = ROOT / "branding" / "globes" / f"{real}.png"
            if real and globe.exists():  # a real NASA photo of that world instead of a drawing
                scenes.FN["sky"] = lambda k, m: scenes.backdrop(k); sc0 = sc; sc = {"type": "sky", "mode": "steady"}
            f = scenes.frame(sc, 3.1, 5.0, 1280, 720, sum(map(ord, slug)) % 90, hero=True)
            im = Image.fromarray(f.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)).convert("RGB")
            if real and globe.exists():
                from PIL import ImageFilter
                hit = sc0.get("type") == "impact"
                if hit:  # an asteroid strikes the real Earth
                    im = strike(im, Image.open(globe))
                g = Image.open(globe); g = g.resize((int(g.width * .86), int(g.height * .86)), Image.LANCZOS); x, y = (925 if real != "saturn" else 860) - g.width // 2, 360 - g.height // 2
                if not hit:
                    halo = Image.new("L", im.size, 0); halo.paste(g.getchannel("A"), (x, y)); halo = halo.filter(ImageFilter.GaussianBlur(46)).point(lambda v: int(v * .62))
                    im.paste((60, 130, 235) if real != "venus" else (240, 130, 40), (0, 0), halo); im.paste(g, (x, y), g)
            im.save(bg, quality=94)
    bg64 = base64.b64encode(bg.read_bytes()).decode()
    font = (ROOT / "remotion" / "public" / "fonts" / "Montserrat.ttf").as_uri()
    logo = base64.b64encode((ROOT / "branding" / "out" / "cfs_watermark_300.png").read_bytes()).decode()
    lines = "".join(f'<div class="w{" hl" if i == hl else ""}">{html.escape(w.upper())}</div>' for i, w in enumerate(words))
    size = min({2: 132, 3: 118, 4: 100}[len(words)], int(560 / (0.74 * max(map(len, words)))))
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:M;src:url("{font}");font-weight:100 900}}
html,body{{margin:0}}
.c{{width:1280px;height:720px;position:relative;overflow:hidden;background:{B['navy']}}}
.bgi{{position:absolute;inset:0;background:url(data:image/jpeg;base64,{bg64}) center/cover;filter:saturate(1.45) contrast(1.12) brightness(1.2)}}
.shade{{position:absolute;inset:0;background:linear-gradient(90deg,{B['navy']}99 0%,{B['navy']}55 30%,{B['navy']}00 50%,transparent 100%)}}
.vig{{position:absolute;inset:0;box-shadow:inset 0 0 120px rgba(0,0,0,.45)}}
.t{{position:absolute;left:64px;top:50%;transform:translateY(-50%);font-family:M;font-weight:900;font-size:{size}px;line-height:.98;letter-spacing:-1px}}
.w{{color:#fff;-webkit-text-stroke:14px {B['navy']};paint-order:stroke fill;text-shadow:0 10px 30px rgba(0,0,0,.7)}}
.hl{{color:{B['gold']};text-shadow:0 0 40px {B['gold']}66,0 10px 30px rgba(0,0,0,.7)}}
.bar{{position:absolute;left:64px;bottom:70px;width:220px;height:12px;background:{B['cyan']};box-shadow:0 0 30px {B['cyan']}AA}}
.edge{{position:absolute;inset:0;border:6px solid {B['cyan']}55}}
.logo{{position:absolute;right:34px;bottom:30px;width:96px;height:96px;opacity:.95}}
</style></head><body><div class="c"><div class="bgi"></div><div class="shade"></div><div class="vig"></div><div class="t">{lines}</div>
<div class="bar"></div><div class="edge"></div><img class="logo" src="data:image/png;base64,{logo}"></div></body></html>"""
    tmp = ep / "thumb.html"
    tmp.write_text(page)
    out = ep / "thumbnail.jpg"
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": 1280, "height": 720})
        pg.goto(tmp.as_uri())
        pg.wait_for_timeout(500)
        pg.screenshot(path=str(out), type="jpeg", quality=90)
        b.close()
    tmp.unlink()
    print(f"thumbnail: {out} ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
