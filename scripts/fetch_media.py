"""Footage for an episode from Pixabay (videos) and NASA (public-domain images).

  python3 scripts/fetch_media.py candidates <slug>   -> candidates.json + contact_sheet.jpg (3 per query, labelled)
  python3 scripts/fetch_media.py download <slug>     -> downloads each shot's pick (shots.json "pick": "<cand id>", default first)
"""
import os, io, json, pathlib, re, sys, textwrap, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from common import EPISODES, episode_dir, pixabay_key
from PIL import Image, ImageDraw, ImageFont

UA = {"User-Agent": "CosmicFrontierScience/1.0"}
PER_QUERY = 3
NASA_PER = 16   # real NASA/ESA/Hubble/Webb imagery: take many per query so a long video does not repeat itself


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
    """Real NASA / Hubble / Webb / Spitzer / SDO images that match the query (public domain). Looked up in parallel."""
    url = "https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": q, "media_type": "image"})
    items = http_json(url)["collection"]["items"][:40]

    def one(it):
        d = it["data"][0]
        nid = d["nasa_id"]
        title = d.get("title", "")
        if re.match(r"(KSC|MAF|SSC|GRC|LRC|ARC|AFRC|JSC20|S\d\d-)", nid, re.I) or re.search(r"barrel|tank|rocket|booster|engine|\bsls\b|core stage|weld|assembl|manufactur|michoud|cleanroom|processing|stacking|hangar|test stand|facility|crawler|pad\b|technician|workers?", title, re.I):
            return None  # factory / launch-site / hardware photos
        if d.get("center") == "HQ" or nid.startswith("NHQ") or "_Archive_" in nid:
            return None  # headquarters event photos (people at podiums) and video stills
        if re.search(r"astronaut|cosmonaut|crew|expedition|training|commander|engineer|scientist|portrait|press|conference|ceremony|visit|team|employee|"
                     r"director|administrator|launch|award|station|\biss\b|skylab|shuttle|capsule|cargo|spacecraft|satellite|instrument|facility|building|"
                     r"observatory dome|artist|concept|illustration|animation|diagram|graphic|infographic|logo|poster|chart|graph|schematic|model of|"
                     r"mission patch|tour|exhibit|museum|hangout|anniversary|legacy|montage|spectrum|spectra|\bmap\b|annotated|labeled|\blbti?\b|forecast|first full", title, re.I):
            return None
        try:
            assets = http_json(it["href"])
        except Exception:
            return None
        jpgs = [a for a in assets if a.lower().endswith((".jpg", ".jpeg", ".png")) and "~thumb" not in a]
        large = next((a for a in jpgs if "~large" in a), None) or next((a for a in jpgs if "~orig" in a), None) or (jpgs[0] if jpgs else None)
        thumb = next((a for a in assets if "~thumb" in a or "~small" in a), large)
        if not large:
            return None
        meta = next((a for a in assets if a.endswith("metadata.json")), None)
        try:  # skip images too small for vertical HD
            md = http_json(meta.replace("http://", "https://")) if meta else {}
            width = int(md.get("File:ImageWidth") or md.get("EXIF:ImageWidth") or 0)
            if width and width < 1200:
                return None
        except Exception:
            pass
        return {"src": "nasa", "kind": "image", "id": f"nasa_{nid}", "tags": sorted(set(re.findall(r"[a-z]+", title.lower()))),
                "page": f"https://images.nasa.gov/details/{nid}", "url": large.replace("http://", "https://"),
                "thumb": thumb.replace("http://", "https://"), "title": title, "credit": d.get("center", "NASA")}

    with ThreadPoolExecutor(8) as ex:
        found = [c for c in ex.map(one, items) if c]
    return found[:NASA_PER]


PHOTO_BAD = {"ai", "generated", "midjourney", "diffusion", "illustration", "cartoon", "anime", "fantasy", "religion", "religious", "god", "portrait",
             "selfie", "face", "woman", "man", "girl", "boy", "people", "person", "model", "logo", "text", "watermark", "poster", "wallpaper", "icon",
             "cursor", "meme", "emoji", "greenscreen", "banner", "sign", "typography", "quote", "advertising", "brand", "gun", "weapon", "blood",
             "cigarette", "alcohol", "beer", "wine", "nude", "heart", "love", "christmas", "gift", "gifts", "santa", "valentine", "romantic", "wedding", "rose", "roses", "decoration", "business", "finance", "savings",
             "time management", "advent", "holiday", "new year", "easter", "still life", "candlelight", "prayer", "church", "cyberpunk", "3d", "render", "digital art", "photoshop", "montage", "composing", "surreal", "skull", "sexy", "baby", "child", "children", "kid", "kids"}


def _stems(text):
    return {w[:5] for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 2 and w not in STOP}


def pixabay_photo(q):
    """Real photographs that name the thing in the query (tags must match the query words). 1280 px wide."""
    import math
    url = "https://pixabay.com/api/?" + urllib.parse.urlencode({"key": pixabay_key(), "q": q, "image_type": "photo", "per_page": 30,
                                                               "safesearch": "true", "min_width": 1280, "order": "popular"})
    out, qs = [], _stems(q)
    for h in http_json(url).get("hits", []):
        tags = {t.strip().lower() for t in h.get("tags", "").split(",")}
        tag_words = {w for t in tags for w in t.split()}
        if (tag_words | tags) & PHOTO_BAD or not (qs & _stems(" ".join(tags))):
            continue  # must literally show what the query names
        out.append({"src": "pixabay", "kind": "image", "id": f"pxi{h['id']}", "page": h["pageURL"], "url": h.get("largeImageURL") or h["webformatURL"],
                    "w": 1280, "h": 853, "thumb": h.get("webformatURL"), "credit": h.get("user", ""), "tags": sorted(tags),
                    "pop": math.log10(h.get("downloads", 0) + 1)})
    return out[:12]


SOURCES = {"pixabay_video": pixabay_video, "nasa_image": nasa_image, "pixabay_photo": pixabay_photo}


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
        if path.exists():
            return s["id"], c, path
        import time
        for wait in (8, 25, 60, 0):  # the photo site answers 429 now and then
            try:
                path.write_bytes(http_bytes(c["url"], 300))
                return s["id"], c, path
            except Exception as e:
                print(f"  (shot {s['id']}: download failed: {str(e)[:80]})", flush=True)
                time.sleep(wait)
        import scenes  # one refused photo must never stop a video: draw the science scene for this shot instead
        try:
            short = json.loads((ep / "metadata.json").read_text()).get("format") == "short"
        except Exception:
            short = True
        from prep import shot_times, probe_duration, TAIL
        t = shot_times(json.loads((ep / "words.json").read_text()), shots, probe_duration(ep / "voice.mp3") + TAIL)[[x["id"] for x in shots].index(s["id"])]
        sc = scenes.clean(s.get("scene")) or scenes.pick(s.get("text", "")) or {"type": "atom", "mode": "steady"}
        path = path.with_name(f"shot{s['id']:02d}_fallback-{sc['type']}.mp4")
        scenes.render(str(path), sc, t[1] + 1.0, *((1080, 1920) if short else (1280, 720)), s["id"] * 7)
        return s["id"], {"kind": "video", "src": "scene", "page": "generated", "credit": "Cosmic Frontier Science"}, path

    todo = [(str(p), c["scene"], c["dur"], c["w"], c["h"], c["seed"]) for _, c, p in chosen if c["src"] == "scene" and not p.exists()]
    if todo:  # draw the animated scenes (one process per CPU core)
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(os.cpu_count() or 2, mp_context=mp.get_context("spawn")) as ex:
            list(ex.map(_render_scene, todo))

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
BAD_TAGS |= {
    # AI art, fantasy, religion and myth: never in a science video
    "ai", "generated", "midjourney", "diffusion", "illustration", "illustrated", "cartoon", "anime", "fantasy", "magical", "magic", "mystical",
    "mystic", "spiritual", "spirituality", "divine", "god", "gods", "goddess", "shiva", "hindu", "hinduism", "buddha", "buddhist", "jesus", "christ",
    "allah", "islamic", "religious", "mythology", "mythological", "idol", "deity", "demon", "devil", "angel", "ritual", "prayer", "meditation", "yoga",
    "poster", "painting", "dragon", "warrior", "superhero",
    # people, animals, towns and everyday life
    "people", "person", "human", "humans", "child", "children", "kid", "kids", "family", "father", "mother", "couple", "student", "students",
    "teacher", "classroom", "school", "runner", "running", "jogging", "athlete", "fitness", "silhouette", "hand", "hands", "finger", "feet", "shoes",
    "legs", "crowd", "party", "dance", "dancing", "wedding", "love", "heart", "hearts", "valentine", "baby", "men", "women", "lady", "guy", "friends",
    "animal", "animals", "wildlife", "mammal", "bird", "birds", "parrot", "dog", "cat", "horse", "wolf", "wolves", "buffalo", "bison", "fish", "insect",
    "butterfly", "snake", "city", "cityscape", "skyline", "skyscraper", "skyscrapers", "building", "buildings", "urban", "street", "traffic", "highway",
    "car", "cars", "vehicle", "drone", "tourism", "travel", "restaurant", "house", "cabin", "home",
    # news, web and UI graphics
    "covid", "coronavirus", "virus", "pandemic", "quarantine", "mask", "hygiene", "notification", "notifications", "social", "media", "email", "chat",
    "icon", "icons", "button", "like", "thumbs", "shield", "security", "cybersecurity", "interface", "hud", "hologram", "cyber", "network", "internet",
    "digital", "technology", "business", "puzzle", "jigsaw", "partnership", "television", "tv", "retro", "candle", "candles", "romantic", "anniversary",
    "meme", "emoji", "cursor", "screen", "monitor", "search",
    # abstract loops, backgrounds and scenery: not real science imagery
    "abstract", "neon", "psychedelic", "kaleidoscope", "fractal", "bokeh", "gradient", "glitch", "watercolor", "colorful", "colourful", "multicolored",
    "colored", "wallpaper", "mysticism", "alien", "wyvern", "wyverns", "castle", "castles", "futuristic", "art", "3d", "design", "texture", "pattern",
    "ink", "tunnel", "portal", "vj", "nature", "landscape", "mountain", "mountains", "forest", "village", "rural", "hiking", "sunset", "sunrise",
    "beach", "coast", "cliff", "grain", "wheat", "field", "farm", "climate", "glacier", "iceland", "arctic", "night", "starry", "ocean", "sea",
    "waves", "river", "lake", "waterfall", "campfire", "camping", "bonfire", "fireplace", "volcano", "clouds", "cloud", "desert", "sand",
    "trees", "tree", "moss", "garden", "flower", "flowers", "grass", "rain"}
# a clip must show real space or science ...
SCI_OK = {"space", "galaxy", "galaxies", "nebula", "star", "stars", "starry", "astronomy", "astronomical", "astrophysics", "cosmos", "cosmic",
          "universe", "planet", "planets", "exoplanet", "milky", "supernova", "comet", "asteroid", "meteor", "meteorite", "orbit", "satellite",
          "telescope", "observatory", "hole", "eclipse", "cosmology", "physics", "quantum", "atom", "atoms", "atomic", "molecule", "molecules",
          "particle", "particles", "electron", "laboratory", "lab", "chemistry", "chemical", "experiment", "science", "scientific", "microscope",
          "plasma", "nasa", "mars", "jupiter", "saturn", "venus", "mercury", "neptune", "uranus", "pulsar", "quasar", "constellation", "solar"}
# ... or an everyday science object that the query itself asked for
EVERYDAY_OK = {"ice", "water", "droplet", "droplets", "drop", "flame", "frost", "steam", "bubble", "bubbles", "popcorn", "coin", "coins", "balloon",
               "prism", "rainbow", "lightning", "lava", "crystal", "crystals", "magnet", "liquid", "glass", "snow", "sun", "moon", "aurora"}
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
        qw = {w for w in q.lower().split() if w not in STOP}
        if not (tag_words & SCI_OK or qw & tag_words & (EVERYDAY_OK - {"sun", "moon", "aurora"})):
            continue  # not space or science, and not what the query asked for
        out.append({"src": "pixabay", "kind": "video", "id": f"px{h['id']}", "page": h["pageURL"], "url": best["url"],
                    "w": best["width"], "h": best["height"], "dur": h["duration"], "thumb": best.get("thumbnail"),
                    "credit": h.get("user", ""), "tags": sorted(tags), "pop": math.log10(h.get("downloads", 0) + 1)})
    return out


def score(c, query, need):
    qw = {w for w in query.lower().split() if w not in STOP}
    tw = {w for t in c.get("tags", []) for w in t.split()}
    s = 10 * len(qw & tw) + c.get("pop", 0) + (3 if c.get("w", 0) >= 3840 else 0)
    if c.get("src") == "nasa":
        s += 20  # real, public-domain, accurately described: preferred over stock footage
    elif not qw & tw:
        s -= 6   # does not match this narration: only an acceptable generic backdrop
    if c["kind"] == "video":
        s += 2 if c["dur"] >= need + 1 else (-4 if c["dur"] < need else 0)
    return s


_sane = {}


def sane(c):
    """Reject frames that are nearly black, flat colour, washed out or mostly chroma-key green (checked on the clip's preview image)."""
    u = c.get("thumb")
    if not u:
        return False
    if u not in _sane:
        try:
            from PIL import ImageStat
            im = Image.open(io.BytesIO(http_bytes(u, 30))).convert("RGB").resize((160, 90))
            g = im.convert("L")
            st = ImageStat.Stat(g)
            px = list(im.getdata())
            green = sum(1 for r, gg, b in px if gg > 140 and r < 90 and b < 90) / len(px)
            lo, sd = (6, 9) if c.get("src") == "nasa" else (22, 14)  # deep-field astronomy is legitimately dark
            _sane[u] = lo <= st.mean[0] <= 205 and st.stddev[0] >= sd and green < 0.2
        except Exception:
            _sane[u] = True
    return _sane[u]


def vision_pick(pool, shot, title):
    """Picture editor. Returns the accepted candidate, False if the editor rejected every candidate, None if no vision model is available."""
    try:
        import vision
    except Exception:
        return None
    tried = 0
    while tried < 12 and tried < len(pool):
        group = [c for _, c in pool[tried:tried + 4]]
        ok = vision.review(shot.get("text") or shot.get("desc", ""), title, [c.get("thumb") for c in group])
        if ok is None:
            return None  # no vision model right now: rely on the rule-based filters
        if ok:
            return group[ok[0] - 1]
        tried += 4
    return False


def vision_ready():
    try:
        import vision
        return vision._client() is not None
    except Exception:
        return False


ASTRO = re.compile(r"galax|nebula|black hole|\bsun\b|solar|\bmoon\b|lunar|\bmars\b|jupiter|saturn|venus|mercury|neptune|uranus|pluto|planet|supernova|comet|"
                   r"asteroid|milky way|aurora|hubble|webb|telescope|\bspace\b|cosmic|cosmos|universe|\bstars?\b|stellar|orbit|light-year|light year|pulsar|"
                   r"quasar|eclipse|big bang|voyager|nasa|astronaut|exoplanet|neutron star|white dwarf|red giant|betelgeuse|andromeda|event horizon", re.I)
CTA = re.compile(r"subscribe|tap the bell|the bell\b|in the comments|link in the description|full video", re.I)
ASTRO_TAGS = SCI_OK - {"physics", "quantum", "atom", "atoms", "atomic", "molecule", "molecules", "particle", "particles", "electron", "laboratory", "lab",
                       "chemistry", "chemical", "experiment", "science", "scientific", "microscope", "plasma"}


THEME_SCENES = {"space": ["galaxy:spiral", "star:burn", "expansion:stretch", "spacetime:steady", "planet:earth"],
                "quantum": ["atom:steady", "wave:light", "vacuum:steady", "doubleslit:steady", "stream:through"],
                "everyday": ["atom:steady", "gas:hot", "crystal:steady", "touch:repel", "bond:join"]}


def scene_for(s, title, theme, dur, fmt, seen):
    """An animated science scene for this shot: the LLM's choice, then keywords in the sentence, then the video's topic. Never the same one twice in a row."""
    import scenes
    text = s.get("text") or s.get("desc", "")
    cta = bool(CTA.search(text))
    para = scenes.clean(s.get("para"))  # hand-written scripts: the scene chosen for this paragraph leads
    said = scenes.pick(text)
    if cta:
        opts = [para]
    elif para:  # other scenes only if they show the paragraph's subject or something the sentence itself names
        near = {para["type"]} | {o["type"] for o in scenes.related(para)}
        ai = scenes.clean(s.get("scene"))
        opts = [said if said and said["type"] not in ("scale", "spin", "vacuum") else None, para, ai if ai and ai["type"] in near else None]
    else:
        opts = [scenes.clean(s.get("scene")), said, scenes.pick((s.get("label") or "") + " " + " ".join(q for _, q in s["queries"]))]
    main = None if para else scenes.pick(title)  # the video's own subject
    opts = [o for o in opts if o] + ([main] if main else [])
    for o in [para] if para else list(opts[:1]) + [main]:
        opts += scenes.related(o)
    if not opts:
        key = next((k for k in THEME_SCENES if k in (theme or "").lower()), "everyday")
        opts = [scenes.clean(x) for x in THEME_SCENES[key]]
    opts = [o for i, o in enumerate(opts) if o and o not in opts[:i]]
    gap = 2 if fmt == "short" else 3 if para else 5
    names = [o["type"] + ":" + o["mode"] for o in opts]
    types = [x.split(":")[0] for x in seen[-gap:]]
    i = next((i for i, n in enumerate(names) if n.split(":")[0] not in types), None)
    if i is None:  # every option was used recently: take the one shown longest ago
        i = min(range(len(names)), key=lambda k: max([j for j, x in enumerate(seen) if x == names[k]], default=-1))
    seen.append(names[i])
    w, h = (1080, 1920) if fmt == "short" else (1280, 720)
    return {"src": "scene", "kind": "video", "id": f"scene{s['id']}-{opts[i]['type']}-{opts[i]['mode'].replace('_', '')}", "page": "generated", "url": "", "thumb": "", "w": w, "h": h,
            "scene": opts[i], "dur": round(dur + 1.0, 2), "seed": sum(map(ord, title)) % 90 + s["id"] * 7, "credit": "Cosmic Frontier Science", "tags": [], "pop": 0}


def _render_scene(args):
    import scenes
    path, sc, dur, w, h, seed = args
    scenes.render(path, sc, dur, w, h, seed)
    return path


def relevant(c, s):
    """The candidate's own words (tags / title) share a word with what this shot is about."""
    want = _stems(" ".join(q for _, q in s["queries"]) + " " + (s.get("label") or ""))
    have = _stems(" ".join(c.get("tags", [])) + " " + c.get("title", ""))
    return bool(want & have)


# ---------- hand-reviewed NASA pictures (config/nasa_library.json), chosen by what the sentence names ----------
LIB_WORDS = [  # (group, pattern): first match wins, specific before general
    ("titan", r"\btitan\b|kraken|methane (sea|lake|rain)|huygens"), ("europa", r"\beuropa\b"), ("enceladus", r"enceladus"), ("saturn", r"\bsaturn"), ("jupiter", r"\bjupiter|great red spot"),
    ("venus", r"\bvenus\b"), ("mars", r"\bmars\b|martian"), ("comet", r"\bcomet"), ("crater", r"\bcrater"), ("volcano", r"\bvolcano|\blava\b|eruption"), ("aurora", r"\baurora|northern lights"),
    ("ice", r"antarctic|glacier|ice sheet|himalaya|north pole|south pole"), ("hurricane", r"hurricane|\bclouds\b|\bocean currents"), ("blackhole", r"giant black hole|supermassive|heart of (the|our|a) galaxy"),
    ("remnant", r"supernova|exploding star|stars? (that )?(had |have |has )?explode|crab nebula|dead star|death of a star"), ("redgiant", r"red giant|dying star|stars? (die|dies)\b|white dwarf"),
    ("nebula", r"nebula|orion|cloud of (gas|dust)|clouds? collapsed|new (stars|suns)|stars? (is|are|was|were) born"), ("collide", r"andromeda.*(milky|collid|crash|merge)|galaxies.*(collid|crash|merge)"),
    ("milkyway", r"milky way|our galaxy|the galaxy\b"), ("deepfield", r"billions? of galaxies|distant galax|clusters? of galaxies|dark matter|visible universe|whole universe|entire universe|early universe"),
    ("spiral", r"galax|andromeda"), ("cluster", r"\bstars\b"), ("moon", r"\bmoon\b|lunar"), ("sun", r"\bsun\b|solar|sunlight"), ("earthnight", r"cities|night side|horizon|sunrise|sunset|atmosphere"),
    ("earth", r"\bearth\b|our planet|the planet\b")]
LIB_SCENE = {"planet:venus": "venus", "planet:mars": "mars", "planet:jupiter": "jupiter", "planet:saturn": "saturn", "planet:moon": "moon", "planet:earth": "earthnight", "star:burn": "sun", "star:explode": "remnant",
             "galaxy:spiral": "spiral", "galaxy:collide": "collide", "expansion:stretch": "deepfield", "comet:steady": "comet", "blackhole:still": "blackhole", "scatter:blue": "earthnight"}
_lib = None


def lib_pick(text, scene, title, here, count, shot_no, past):
    """A real NASA picture for this sentence: by the words in it, else by the subject of its paragraph."""
    global _lib
    if _lib is None:
        try:
            _lib = json.loads((EPISODES.parent / "config" / "nasa_library.json").read_text())
        except Exception:
            _lib = {}
    g = next((g for g, rx in LIB_WORDS if re.search(rx, text, re.I)), None) or LIB_SCENE.get(f"{(scene or {}).get('type')}:{(scene or {}).get('mode')}")
    for name in [g, {"earth": "earthnight", "blackhole": "spiral", "enceladus": "saturn", "aurora": "earthnight"}.get(g)]:
        pool = [c for c in _lib.get(name, []) if shot_no - here.get(c["id"], -99) > 60 and count.get(c["id"], 0) < 2]
        if pool:
            c = min(pool, key=lambda c: (count.get(c["id"], 0), past.get(c["id"], 0), sum(map(ord, c["id"] + title)) % 97))
            return dict(c, src="nasa", kind="image", tags=[], pop=0)
    return None


def refresh(c):
    """Pixabay picture links expire after a day: look the reviewed picture up again by its id."""
    if c.get("src") != "pixabay":
        return c
    try:
        h = http_json("https://pixabay.com/api/?" + urllib.parse.urlencode({"key": pixabay_key(), "id": c["id"][3:]}))["hits"][0]
        return dict(c, url=h.get("largeImageURL") or h["webformatURL"], thumb=h.get("webformatURL"))
    except Exception as e:
        print(f"  (reviewed picture {c['id']} is gone: {str(e)[:60]})", flush=True)
        return None


def auto(slug, fmt="short"):
    """Pick footage for every shot. A picture is used only when it clearly matches the sentence (relevant words + the vision editor);
    otherwise the shot becomes an animated science scene (scenes.py), never a text card. Space footage is used only for sentences about space. Needs words.json (run tts.py first)."""
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    from prep import shot_times, probe_duration, TAIL
    ep = episode_dir(slug)
    shots = json.loads((ep / "shots.json").read_text())
    try:
        meta = json.loads((ep / "metadata.json").read_text())
    except Exception:
        meta = {}
    title, theme = meta.get("title", slug), meta.get("playlist", "")
    words = json.loads((ep / "words.json").read_text())
    total = round(probe_duration(ep / "voice.mp3") + TAIL, 2)
    times = shot_times(words, shots, total)
    used, past = set(), {}
    for mj in sorted(EPISODES.glob("*/media.json"), reverse=True)[:6]:  # don't reuse the last few videos' clips
        try:
            ids = {m["file"].split("_", 1)[1].rsplit(".", 1)[0] for m in json.loads(mj.read_text())}
            used |= ids
            past.update({i: past.get(i, 0) + 1 for i in ids})
        except Exception:
            pass
    hand = bool(meta.get("board"))
    board = {}
    bf = EPISODES.parent / "config" / "storyboards" / f"{meta.get('board')}.json"
    if hand and bf.exists():
        board = json.loads(bf.read_text())  # sentence -> reviewed picture (null = animated scene)
    cache, cands_out, motions, here, count, nscenes, seen = {}, {}, ["in", "out", "in", "pan"], {}, {}, 0, []

    def search(src, q):
        if (src, q) not in cache:  # NASA and Pixabay results for the same words must not share a cache entry
            res = []
            ws = q.split()
            for qq in dict.fromkeys([q, " ".join(ws[:2]), ws[0]] if len(ws) > 1 else [q]):  # drop trailing words until something is found
                try:
                    res = SOURCES[src](qq) if src != "pixabay_video" else pixabay_search(qq)
                except Exception as e:
                    print(f"  ({src} search for {qq!r} failed: {str(e)[:80]})", flush=True)
                    res = []
                if len(res) >= 3:
                    break
            cache[(src, q)] = res
        return cache[(src, q)]

    for shot_no, (s, (start, dur)) in enumerate(zip(shots, times)):
        text = s.get("text") or s.get("desc", "")
        spacey = bool(ASTRO.search(text + " " + " ".join(q for _, q in s["queries"])))
        best, pool = None, []
        if shot_no and not CTA.search(text) and seen[-2:] != ["footage", "footage"]:  # real pictures and animated scenes take turns
            best = lib_pick(text, s.get("para") or s.get("scene"), title, here, count, shot_no, past)
        if text in board and shot_no:
            best = board[text] and refresh(board[text])
        elif best is None and not (hand and seen[-2:] == ["footage", "footage"]) and not CTA.search(text) and s.get("use", "footage") == "footage" and s["queries"]:
            def free(c):
                return c["id"] not in used and shot_no - here.get(c["id"], -99) > 40 and count.get(c["id"], 0) < (1 if hand else 2)
            for src, q in s["queries"]:
                if hand and src != "pixabay_photo":
                    continue
                pool += [(score(c, q, dur), c) for c in search(src, q)]
            pool = [(sc, c) for sc, c in pool if free(c)]
            if not spacey:  # no space pictures for a sentence that is not about space
                pool = [(sc, c) for sc, c in pool if c["src"] != "nasa" and not ({w for t in c.get("tags", []) for w in t.split()} & ASTRO_TAGS)]
            if hand:
                pool = [(sc, c) for sc, c in pool if c["src"] == "pixabay" and c["kind"] == "image"]
            pool = [(sc, c) for sc, c in pool if relevant(c, s)]  # the picture must literally name what the sentence is about
            if pool:  # even with the picture editor: a stock photo must carry ALL words of one of this shot's queries in its tags
                def covers(c):
                    have = _stems(" ".join(c.get("tags", [])))
                    return any(_stems(q) and _stems(q) <= have for _, q in s["queries"])
                pool = [(sc, c) for sc, c in pool if c["src"] != "pixabay" or covers(c)]
            if spacey and any(c["src"] == "nasa" for _, c in pool):
                pool = [(sc, c) for sc, c in pool if c["src"] == "nasa"]  # real NASA / Hubble / Webb imagery whenever it exists
            pool.sort(key=lambda x: -x[0])
            good = []
            for sc, c in pool:  # best-scoring candidates whose preview image passes the sanity check
                if c["kind"] == "image" and c["src"] == "pixabay" or sane(c):
                    good.append((sc, c))
                if len(good) >= 5:
                    break
            pool = good
            if pool:
                vp = None if hand else vision_pick(pool, s, title)
                best = pool[0][1] if vp is None else (vp or None)
                if vp is False:
                    print(f"  (picture editor rejected all candidates for shot {s['id']}: animated scene)", flush=True)
        if shot_no == 0 and best and best["kind"] == "image":
            best = None  # the first second decides whether people stay: open on something that moves
        if best is None:
            import scenes
            o = s
            if shot_no == 0 and hand and scenes.clean(meta.get("thumb_scene")):  # the video opens with the subject the viewer just clicked on
                o = dict(s, para=scenes.clean(meta["thumb_scene"]), scene=None, text="", desc="")
            best = scene_for(o, title, theme, dur, fmt, seen)
            nscenes += 1
        else:
            seen.append("footage")
        here[best["id"]] = shot_no  # a clip may come back only after 40 other shots, and at most twice
        count[best["id"]] = count.get(best["id"], 0) + 1
        cands_out[str(s["id"])] = [best] + [c for _, c in pool[:4] if c["id"] != best["id"]]
        s.update(pick=best["id"], fit="cover", motion=motions[(s["id"] - 1) % 4], pool=s["id"])
        print(f"shot {s['id']:>3} {dur:4.1f}s  {best['id']:<14} {best.get('src'):<7} {s.get('label') or (s['queries'][0][1] if s['queries'] else '')}")
    print(f"{nscenes} of {len(shots)} shots are animated science scenes", flush=True)
    (ep / "candidates.json").write_text(json.dumps(cands_out, indent=1))
    (ep / "shots.json").write_text(json.dumps(shots, indent=1))


if __name__ == "__main__":
    {"candidates": candidates, "download": download, "auto": auto}[sys.argv[1]](*sys.argv[2:4])
