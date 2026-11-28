"""Footage for an episode from Pixabay (videos) and NASA (public-domain images).

  python3 scripts/fetch_media.py candidates <slug>   -> candidates.json + contact_sheet.jpg (3 per query, labelled)
  python3 scripts/fetch_media.py download <slug>     -> downloads each shot's pick (shots.json "pick": "<cand id>", default first)
"""
import io, json, pathlib, sys, textwrap, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import EPISODES, episode_dir, pixabay_key
from PIL import Image, ImageDraw, ImageFont

UA = {"User-Agent": "CosmicFrontierScience/1.0"}
PER_QUERY = 3


def http_json(url, tries=5):
    import time, urllib.error
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and k < tries - 1:
                time.sleep(15 * (k + 1))  # Pixabay allows ~100 requests/minute
                continue
            raise


def http_bytes(url, timeout=120):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def pixabay_video(q):
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": pixabay_key(), "q": q, "per_page": 20, "safesearch": "true", "order": "popular"})
    out = []
    for h in http_json(url).get("hits", []):
        v = h["videos"]
        best = v.get("large") if v.get("large", {}).get("url") else v.get("medium")
        if not best or not best.get("url") or best.get("width", 0) < 1920:
            continue
        out.append({"src": "pixabay", "kind": "video", "id": f"px{h['id']}", "page": h["pageURL"], "url": best["url"],
                    "w": best["width"], "h": best["height"], "dur": h["duration"], "thumb": best.get("thumbnail") or v["medium"].get("thumbnail"),
                    "credit": h.get("user", "")})
        if len(out) >= PER_QUERY:
            break
    return out


def nasa_image(q):
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": q, "media_type": "image"})
    out = []
    for it in http_json(url)["collection"]["items"]:
        d = it["data"][0]
        nid = d["nasa_id"]
        try:
            assets = http_json(it["href"])
        except Exception:
            continue
        jpgs = [a for a in assets if a.lower().endswith((".jpg", ".jpeg", ".png")) and "~thumb" not in a]
        large = next((a for a in jpgs if "~large" in a), None) or next((a for a in jpgs if "~orig" in a), None) or (jpgs[0] if jpgs else None)
        thumb = next((a for a in assets if "~thumb" in a or "~small" in a), large)
        if not large:
            continue
        meta = next((a for a in assets if a.endswith("metadata.json")), None)
        try:  # skip images too small for vertical HD
            md = http_json(meta.replace("http://", "https://")) if meta else {}
            width = int(md.get("File:ImageWidth") or md.get("EXIF:ImageWidth") or 0)
            if width and width < 1200:
                continue
        except Exception:
            pass
        out.append({"src": "nasa", "kind": "image", "id": f"nasa_{nid}", "page": f"https://images.nasa.gov/details/{nid}",
                    "url": large.replace("http://", "https://"), "thumb": thumb.replace("http://", "https://"), "title": d.get("title", ""),
                    "credit": d.get("center", "NASA")})
        if len(out) >= PER_QUERY:
            break
    return out


SOURCES = {"pixabay_video": pixabay_video, "nasa_image": nasa_image}


def candidates(slug):
    ep = episode_dir(slug)
    shots = json.loads((ep / "shots.json").read_text())
    jobs = [(s["id"], src, q) for s in shots for src, q in s["queries"]]
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda j: (j, SOURCES[j[1]](j[2])), jobs))
    cands = {}
    for (sid, src, q), items in results:
        cands.setdefault(str(sid), []).extend(dict(c, query=q) for c in items)
    (ep / "candidates.json").write_text(json.dumps(cands, indent=1))
    contact_sheet(ep, shots, cands)


def contact_sheet(ep, shots, cands):
    tw, th, pad, label_w = 320, 180, 10, 260
    cols = max(len(v) for v in cands.values())
    W = label_w + cols * (tw + pad) + pad
    H = len(shots) * (th + 34) + pad
    sheet = Image.new("RGB", (W, H), (12, 14, 24))
    dr = ImageDraw.Draw(sheet)
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 14) if True else None
    bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)

    def load(c):
        try:
            im = Image.open(io.BytesIO(http_bytes(c["thumb"], 30))).convert("RGB")
            im.thumbnail((tw, th))
            return im
        except Exception:
            return None

    thumbs = {}
    flat = [c for v in cands.values() for c in v]
    with ThreadPoolExecutor(6) as pool:
        for c, im in zip(flat, pool.map(load, flat)):
            thumbs[c["id"]] = im
    for row, s in enumerate(shots):
        y = pad + row * (th + 34)
        dr.text((pad, y), f"SHOT {s['id']}", font=bold, fill=(255, 194, 102))
        dr.multiline_text((pad, y + 24), textwrap.fill(s["desc"], 28), font=font, fill=(200, 210, 255))
        for col, c in enumerate(cands.get(str(s["id"]), [])):
            x = label_w + col * (tw + pad)
            im = thumbs.get(c["id"])
            if im:
                sheet.paste(im, (x + (tw - im.width) // 2, y + (th - im.height) // 2))
            meta = f"{c['id']}  " + (f"{c['w']}x{c['h']} {c['dur']}s" if c["kind"] == "video" else "image")
            dr.text((x, y + th + 4), meta, font=font, fill=(235, 235, 235))
    sheet.save(ep / "contact_sheet.jpg", quality=85)
    print("contact sheet:", ep / "contact_sheet.jpg", f"({len(flat)} candidates)")


def download(slug):
    ep = episode_dir(slug)
    shots = json.loads((ep / "shots.json").read_text())
    cands = json.loads((ep / "candidates.json").read_text())
    media = ep / "media"
    media.mkdir(exist_ok=True)
    chosen = []
    for s in shots:
        key = str(s.get("pool", s["id"]))
        pool = {c["id"]: c for c in cands[key]}
        c = pool[s["pick"]] if s.get("pick") else cands[key][0]
        ext = ".mp4" if c["kind"] == "video" else ".jpg"
        chosen.append((s, c, media / f"shot{s['id']:02d}_{c['id']}{ext}"))

    def fetch(item):
        s, c, path = item
        if not path.exists():
            path.write_bytes(http_bytes(c["url"], 300))
        return s["id"], c, path

    with ThreadPoolExecutor(3) as pool:
        done = list(pool.map(fetch, chosen))
    manifest = [{"shot": sid, "file": str(p.relative_to(ep)), "kind": c["kind"], "source": c["src"], "page": c["page"], "credit": c.get("credit", "")} for sid, c, p in done]
    (ep / "media.json").write_text(json.dumps(manifest, indent=1))
    for m in manifest:
        print(m["shot"], m["file"], m["source"])


# ---------- rule-based picking (no visual review) ----------
BAD_PHRASES = {"green screen", "chroma key", "lower third", "end screen"}
BAD_TAGS = {"greenscreen", "chromakey", "text", "logo", "words", "word", "letters", "letter", "typography", "sign", "signage", "banner", "watermark",
            "brand", "advertising", "advertisement", "font", "quote", "title", "intro", "subscribe", "youtube", "christmas",
            "portrait", "selfie", "face", "model", "woman", "man", "girl", "boy", "beer", "wine", "alcohol", "whiskey",
            "cocktail", "cigarette", "smoking", "gun", "weapon", "blood", "religion", "church", "temple", "flag"}
STOP = {"the", "a", "of", "in", "and", "on", "with", "to", "from", "for"}


def pixabay_search(q):
    import math
    url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": pixabay_key(), "q": q, "per_page": 30, "safesearch": "true"})
    out = []
    for h in http_json(url).get("hits", []):
        v = h["videos"]
        best = v.get("large") if v.get("large", {}).get("url") else v.get("medium")
        if not best or not best.get("url") or best.get("width", 0) < 1920 or best.get("height", 0) < 1080:
            continue  # >= 1080p only
        tags = {t.strip().lower() for t in h.get("tags", "").split(",")}
        tag_words = {w for t in tags for w in t.split()}
        if tag_words & BAD_TAGS or tags & BAD_PHRASES:
            continue
        out.append({"src": "pixabay", "kind": "video", "id": f"px{h['id']}", "page": h["pageURL"], "url": best["url"],
                    "w": best["width"], "h": best["height"], "dur": h["duration"], "thumb": best.get("thumbnail"),
                    "credit": h.get("user", ""), "tags": sorted(tags), "pop": math.log10(h.get("downloads", 0) + 1)})
    return out


def score(c, query, need):
    qw = {w for w in query.lower().split() if w not in STOP}
    tw = {w for t in c.get("tags", []) for w in t.split()}
    s = 10 * len(qw & tw) + c.get("pop", 0) + (3 if c.get("w", 0) >= 3840 else 0)
    if c["kind"] == "video":
        s += 2 if c["dur"] >= need + 1 else (-4 if c["dur"] < need else 0)
    return s


def auto(slug, fmt="short"):
    """Pick footage for every shot by resolution, duration and tag match. Needs words.json (run tts.py first)."""
    import random
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from prep import shot_times, probe_duration, TAIL
    ep = episode_dir(slug)
    shots = json.loads((ep / "shots.json").read_text())
    words = json.loads((ep / "words.json").read_text())
    total = round(probe_duration(ep / "voice.mp3") + TAIL, 2)
    times = shot_times(words, shots, total)
    used = set()
    for mj in sorted(EPISODES.glob("*/media.json"), reverse=True)[:40]:  # don't reuse recent clips
        try:
            used |= {m["file"].split("_", 1)[1].rsplit(".", 1)[0] for m in json.loads(mj.read_text())}
        except Exception:
            pass
    cache, cands_out, motions = {}, {}, ["in", "out", "in", "pan"]
    for s, (start, dur) in zip(shots, times):
        pool = []
        for src, q in s["queries"]:
            if q not in cache:
                cache[q] = pixabay_search(q) if src == "pixabay_video" else nasa_image(q)
            pool += [(score(c, q, dur), c) for c in cache[q]]
        pool = [(sc, c) for sc, c in pool if c["id"] not in used]
        if not pool:  # fall back to safe generic footage
            for q in ("space stars", "galaxy", "nebula"):
                cache.setdefault(q, pixabay_search(q))
                pool += [(score(c, q, dur), c) for c in cache[q] if c["id"] not in used]
        pool.sort(key=lambda x: -x[0])
        if not pool:
            raise SystemExit(f"No usable footage for shot {s['id']} ({s['queries']})")
        best = pool[0][1]
        used.add(best["id"])
        cands_out[str(s["id"])] = [c for _, c in pool[:5]]
        s.update(pick=best["id"], fit="cover", motion=motions[(s["id"] - 1) % 4], pool=s["id"])
        print(f"shot {s['id']:>3} {dur:4.1f}s  {best['id']:<14} {best.get('w')}x{best.get('h')}  {s['queries'][0][1]}")
    (ep / "candidates.json").write_text(json.dumps(cands_out, indent=1))
    (ep / "shots.json").write_text(json.dumps(shots, indent=1))


if __name__ == "__main__":
    {"candidates": candidates, "download": download, "auto": auto}[sys.argv[1]](sys.argv[2])
