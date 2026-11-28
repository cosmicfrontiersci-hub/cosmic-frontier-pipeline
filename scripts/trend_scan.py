"""Measure real YouTube demand for every topic in config/topics.json (last 30 days).

  python3 scripts/trend_scan.py [--days 30]
For each topic: search YouTube (published in the last N days, ordered by views), then read views, likes,
comments and the channel's subscribers. Writes config/topic_demand.json, which generate_script.py uses to
rank topics. Quota: ~101 units per topic (about 4,600 for 45 topics) - run once a week.
"""
import json, re, statistics, sys
from datetime import datetime, timedelta, timezone
from common import ROOT
from youtube import call, iso_seconds

CFG_DIR = ROOT / "config"
QUERY = {  # what a viewer would actually type
    "Sunlight is 8 minutes old": "sunlight 8 minutes old", "Venus day longer than its year": "venus day longer than year",
    "Saturn would float": "saturn would float in water", "James Webb's mirror": "james webb telescope mirror",
    "Moon footprints last for ages": "moon footprints last forever", "More stars than sand": "more stars than grains of sand",
    "GPS needs relativity": "gps relativity", "Pulsars spin hundreds of times a second": "pulsar spinning",
    "The Sun is almost everything": "sun size solar system mass", "Black holes are not vacuum cleaners": "what if the sun became a black hole",
    "You never really touch anything": "you never touch anything atoms", "Entanglement can't send messages": "quantum entanglement explained",
    "The observable universe is 93 billion light-years wide": "size of the observable universe", "Looking back in time": "looking back in time light from stars",
    "Empty space isn't empty": "quantum vacuum casimir effect", "Astronauts age slower": "astronauts age slower time dilation",
    "We can't see 95 percent of the universe": "dark matter dark energy", "Gold comes from colliding stars": "where does gold come from neutron stars",
    "Electrons are clouds, not planets": "electron cloud orbitals", "Qubits and superposition": "quantum computer superposition",
    "Quantum tunneling powers the Sun": "quantum tunneling sun", "A penny dropped from a skyscraper": "penny dropped from empire state building",
    "Boiling and freezing at once": "triple point water boil and freeze", "What if you shrank to ant size": "what if you shrank to the size of an ant",
    "Folding paper in half": "fold paper 7 times", "Why you can't tickle yourself": "why can't you tickle yourself",
    "Glass is not a slow liquid": "is glass a liquid", "Lightning is hotter than the Sun's surface": "lightning hotter than the sun",
}


def relevant(topic, rows):
    """Keep only videos that are really about the science topic (drops news, ASMR, products, unrelated 'silent' etc.)."""
    if not rows:
        return rows
    try:
        from llm import chat_json
        listing = "\n".join(f"{i}. {r['title']}" for i, r in enumerate(rows))
        data, _ = chat_json("You classify YouTube titles. Answer with one JSON object only.",
                            f'Science topic: "{topic}". Which numbered titles are videos about this science topic '
                            f'(any language)? Return {{"keep": [indexes]}}.\n\n{listing}', max_tokens=300, temperature=0)
        keep = {int(i) for i in data.get("keep", []) if str(i).isdigit()}
        return [r for i, r in enumerate(rows) if i in keep]
    except Exception as e:  # no LLM available -> keyword fallback
        print(f"  (relevance check unavailable: {type(e).__name__}; using keywords)", file=sys.stderr)
        keys = {w for w in re.findall(r"[a-z]{4,}", topic.lower())} - {"would", "than", "with", "from", "that", "isn't", "almost", "really"}
        return [r for r in rows if any(k[:5] in r["title"].lower() for k in keys)]


def score_rows(rows):
    views = sorted((r["views"] for r in rows), reverse=True)
    if not views:
        return {"score": 0, "top_views": 0, "median_views": 0, "over_100k": 0, "over_1m": 0, "small_channel_hits": 0}
    small = sum(1 for r in rows if r["views"] >= 500_000 and r["subs"] < 100_000)  # proof that a small channel can win
    return {"score": round(sum(views[:5]) / 1e5 + 5 * sum(1 for x in views if x >= 100_000) + 10 * small
                           + sum(r["likes"] + 3 * r["comments"] for r in rows[:5]) / 1e4, 1),
            "top_views": views[0], "median_views": int(statistics.median(views)),
            "over_100k": sum(1 for x in views if x >= 100_000), "over_1m": sum(1 for x in views if x >= 1_000_000),
            "small_channel_hits": small}


def scan(topic, days):
    q = QUERY.get(topic, topic)
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = [i["id"]["videoId"] for i in call("GET", "search", {"part": "id", "q": q, "type": "video", "order": "viewCount",
           "publishedAfter": after, "maxResults": 10, "relevanceLanguage": "en"}).get("items", [])]
    if not ids:
        return {"query": q, "score": 0, "videos": []}
    vids = call("GET", "videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(ids)}).get("items", [])
    chans = {c["id"]: int(c["statistics"].get("subscriberCount", 0)) for c in call("GET", "channels", {
        "part": "statistics", "id": ",".join({v["snippet"]["channelId"] for v in vids})}).get("items", [])}
    rows = []
    for v in vids:
        st = v["statistics"]
        rows.append({"title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                     "subs": chans.get(v["snippet"]["channelId"], 0), "views": int(st.get("viewCount", 0)),
                     "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0)),
                     "seconds": iso_seconds(v["contentDetails"]["duration"]), "published": v["snippet"]["publishedAt"][:10],
                     "id": v["id"]})
    rows.sort(key=lambda r: -r["views"])
    rel = relevant(topic, rows)
    # Demand = views of genuinely on-topic videos, how many broke 100K, small channels that won, engagement.
    return {"query": q, **score_rows(rel), "relevant": len(rel), "shorts_in_top": sum(1 for r in rel if r["seconds"] <= 180),
            "videos": rel[:5], "all_videos": rows}


def main(days=30):
    topics = json.loads((CFG_DIR / "topics.json").read_text())
    out = {"scanned": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "days": days, "topics": {}}
    for theme in ("space", "quantum", "everyday"):
        for t in topics[theme]:
            import time; time.sleep(2.5)
            r = scan(t["topic"], days)
            r["theme"] = theme
            out["topics"][t["topic"]] = r
            print(f"{r['score']:7.1f}  {theme:<8} {t['topic'][:44]:<44} top {r.get('top_views', 0)/1e6:5.2f}M  "
                  f">1M:{r.get('over_1m', 0)}  >100K:{r.get('over_100k', 0)}", flush=True)
    (CFG_DIR / "topic_demand.json").write_text(json.dumps(out, indent=1))


def rescore():
    """Re-apply the relevance filter and scoring to the saved scan (no YouTube quota)."""
    f = CFG_DIR / "topic_demand.json"
    d = json.loads(f.read_text())
    import time
    for name, r in d["topics"].items():
        if r.get("rescored") == d.get("scanned"):
            continue  # already done (resumable)
        rows = r.get("all_videos") or r.get("videos", [])
        time.sleep(2.5)  # stay under Groq's free per-minute limit
        rel = relevant(name, rows)
        r.update(score_rows(rel), relevant=len(rel), videos=rel[:5], rescored=d.get("scanned"))
        f.write_text(json.dumps(d, indent=1))  # save after every topic
        print(f"{r['score']:7.1f}  {r['theme']:<8} {name[:44]:<44} top {r['top_views']/1e6:5.2f}M  >1M:{r['over_1m']}  small-channel hits:{r['small_channel_hits']}", flush=True)
    f.write_text(json.dumps(d, indent=1))


if __name__ == "__main__":
    if "--rescore" in sys.argv:
        rescore()
    else:
        main(int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 30)
