"""Footage for an episode from Pixabay (videos) and NASA (public-domain images).

  python3 scripts/fetch_media.py candidates <slug>   -> candidates.json + contact_sheet.jpg (3 per query, labelled)
  python3 scripts/fetch_media.py download <slug>     -> downloads each shot's pick (shots.json "pick": "<cand id>", default first)
"""
import io, json, sys, textwrap, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import episode_dir, pixabay_key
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


if __name__ == "__main__":
    {"candidates": candidates, "download": download}[sys.argv[1]](sys.argv[2])
