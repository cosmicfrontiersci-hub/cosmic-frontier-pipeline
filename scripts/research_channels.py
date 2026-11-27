"""Benchmark research on top science channels via the YouTube Data API (read-only).

  python3 scripts/research_channels.py [@handle ...]
Writes research/benchmarks-<date>.json, research/thumbs-<date>.jpg (top thumbnails) and prints a summary.
Quota: ~100 units per search; about 1,100 units for the default five channels.
"""
import io, json, re, statistics, sys, urllib.request
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from common import ROOT
from youtube import call, iso_seconds
from PIL import Image, ImageDraw, ImageFont

DEFAULT = ["@kurzgesagt", "@veritasium", "@NileRed", "@WhatIfScienceShow", "@whatdamath"]
NOW = datetime.now(timezone.utc)


def videos(ids):
    out = []
    for i in range(0, len(ids), 50):
        r = call("GET", "videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50])})
        for v in r.get("items", []):
            s, st = v["snippet"], v.get("statistics", {})
            pub = datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
            days = max(1, (NOW - pub).days)
            views = int(st.get("viewCount", 0))
            th = s.get("thumbnails", {})
            out.append({"id": v["id"], "title": s["title"], "views": views, "likes": int(st.get("likeCount", 0)),
                        "comments": int(st.get("commentCount", 0)), "seconds": iso_seconds(v["contentDetails"]["duration"]),
                        "published": s["publishedAt"][:10], "views_per_day": round(views / days),
                        "description": s.get("description", ""), "tags": s.get("tags", []),
                        "thumb": (th.get("maxres") or th.get("high") or th.get("medium") or {}).get("url")})
    return out


def search_ids(channel_id, **extra):
    r = call("GET", "search", {"part": "id", "channelId": channel_id, "type": "video", "order": "viewCount", "maxResults": 15, **extra})
    return [i["id"]["videoId"] for i in r.get("items", [])]


def channel(handle):
    r = call("GET", "channels", {"part": "snippet,statistics,contentDetails", "forHandle": handle})
    if not r.get("items"):
        return None
    c = r["items"][0]
    st = c["statistics"]
    top = videos(search_ids(c["id"]))
    shorts = [v for v in videos(search_ids(c["id"], videoDuration="short")) if v["seconds"] <= 180]
    up = c["contentDetails"]["relatedPlaylists"]["uploads"]
    recent_ids = [i["contentDetails"]["videoId"] for i in call("GET", "playlistItems", {"part": "contentDetails", "playlistId": up, "maxResults": 15}).get("items", [])]
    recent = videos(recent_ids)
    return {"handle": handle, "id": c["id"], "title": c["snippet"]["title"], "subscribers": int(st.get("subscriberCount", 0)),
            "views": int(st.get("viewCount", 0)), "videos": int(st.get("videoCount", 0)),
            "started": c["snippet"]["publishedAt"][:10], "about": c["snippet"].get("description", "")[:400],
            "top": top, "top_shorts": shorts, "recent": recent}


def title_stats(vs):
    t = [v["title"] for v in vs]
    if not t:
        return {}
    pct = lambda f: round(100 * sum(1 for x in t if f(x)) / len(t))
    return {"avg_chars": round(statistics.mean(len(x) for x in t)), "avg_words": round(statistics.mean(len(x.split()) for x in t), 1),
            "question_%": pct(lambda x: "?" in x), "number_%": pct(lambda x: re.search(r"\d", x)),
            "what_if_%": pct(lambda x: x.lower().startswith("what if")), "why_how_%": pct(lambda x: re.match(r"(?i)(why|how)\b", x)),
            "caps_word_%": pct(lambda x: re.search(r"\b[A-Z]{3,}\b", x)), "colon_pipe_%": pct(lambda x: re.search(r"[:|\-–]", x))}


def desc_stats(vs):
    d = [v["description"] for v in vs]
    if not d:
        return {}
    pct = lambda f: round(100 * sum(1 for x in d if f(x)) / len(d))
    return {"avg_chars": round(statistics.mean(len(x) for x in d)), "chapters_%": pct(lambda x: re.search(r"(?m)^\s*0?0:00", x)),
            "hashtags_%": pct(lambda x: "#" in x), "sponsor_%": pct(lambda x: re.search(r"(?i)sponsor|thanks to|brilliant|patreon", x)),
            "sources_%": pct(lambda x: re.search(r"(?i)sources|references|bibliography", x)),
            "avg_tags": round(statistics.mean(len(v["tags"]) for v in vs), 1)}


def thumb_grid(chans, path):
    cells = [(c["title"], v) for c in chans for v in c["top"][:6] if v.get("thumb")]
    def load(cv):
        try:
            with urllib.request.urlopen(cv[1]["thumb"], timeout=30) as r:
                im = Image.open(io.BytesIO(r.read())).convert("RGB")
            im.thumbnail((400, 225))
            return im
        except Exception:
            return None
    with ThreadPoolExecutor(6) as pool:
        ims = list(pool.map(load, cells))
    W, H = 6 * 410 + 10, len(chans) * 265 + 10
    sheet = Image.new("RGB", (W, H), (10, 12, 20))
    dr = ImageDraw.Draw(sheet)
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 13)
    for k, ((name, v), im) in enumerate(zip(cells, ims)):
        row = [c["title"] for c in chans].index(name)
        col = [x for x, _ in cells[:k + 1]].count(name) - 1
        x, y = 10 + col * 410, 10 + row * 265
        if im:
            sheet.paste(im, (x, y))
        dr.text((x, y + 228), f"{v['views']/1e6:.1f}M  {v['title'][:48]}", font=f, fill=(230, 230, 230))
    sheet.save(path, quality=85)


def main(handles):
    chans = [c for c in (channel(h) for h in handles) if c]
    date = NOW.strftime("%Y-%m-%d")
    out = ROOT / "research"
    out.mkdir(exist_ok=True)
    (out / f"benchmarks-{date}.json").write_text(json.dumps(chans, indent=1))
    thumb_grid(chans, out / f"thumbs-{date}.jpg")
    for c in chans:
        print(f"\n### {c['title']} ({c['handle']}) — {c['subscribers']/1e6:.1f}M subs, {c['views']/1e9:.2f}B views, {c['videos']} videos, since {c['started']}")
        rec = c["recent"]
        if rec:
            print(f"recent 15: median {statistics.median(v['views'] for v in rec)/1e3:.0f}K views, median length {statistics.median(v['seconds'] for v in rec)/60:.1f} min, "
                  f"shorts in recent {sum(1 for v in rec if v['seconds'] <= 180)}/15")
        print("title patterns (top):", title_stats(c["top"]))
        print("description (top):", desc_stats(c["top"]))
        print("TOP:")
        for v in c["top"][:10]:
            print(f"  {v['views']/1e6:6.1f}M  {v['seconds']//60:>3}m  {v['published']}  {v['title']}")
        print("TOP SHORTS:")
        for v in c["top_shorts"][:6]:
            print(f"  {v['views']/1e6:6.1f}M  {v['seconds']:>3}s  {v['published']}  {v['title']}")
        print("RECENT:")
        for v in rec[:8]:
            print(f"  {v['views']/1e3:7.0f}K  {v['views_per_day']:>7}/day  {v['seconds']//60:>3}m{v['seconds']%60:02d}s  {v['published']}  {v['title']}")


if __name__ == "__main__":
    main(sys.argv[1:] or DEFAULT)
