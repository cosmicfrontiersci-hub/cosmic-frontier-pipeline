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


DISCOVERY_QUERIES = ["james webb discovery", "nasa breakthrough", "quantum physics discovery", "space news"]
BANNED = re.compile(r"(?i)alien|ufo|conspiracy|hiding|cover.?up|flat earth|end of the world|doomsday|prophecy|hoax")


def discover(days=14, n=5):
    """New topic ideas from what is trending right now (4 broad searches, last `days` days, by views).
    Ideas are grounded in the trending videos' own titles/descriptions plus textbook science, then checked by a
    second LLM provider before they are appended to config/topics.json. ~410 YouTube quota units."""
    from llm import chat_json, PROVIDERS
    import os
    after = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = []
    for q in DISCOVERY_QUERIES:
        ids += [i["id"]["videoId"] for i in call("GET", "search", {"part": "id", "q": q, "type": "video", "order": "viewCount",
                "publishedAfter": after, "maxResults": 15, "relevanceLanguage": "en"}).get("items", [])]
    ids = list(dict.fromkeys(ids))
    vids = []
    for k in range(0, len(ids), 50):
        vids += call("GET", "videos", {"part": "snippet,statistics", "id": ",".join(ids[k:k + 50])}).get("items", [])
    rows = sorted(({"id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                    "views": int(v["statistics"].get("viewCount", 0)), "desc": v["snippet"].get("description", "")[:400]}
                   for v in vids if not BANNED.search(v["snippet"]["title"])), key=lambda r: -r["views"])[:30]
    topics = json.loads((CFG_DIR / "topics.json").read_text())
    existing = [t["topic"] for th in ("space", "quantum", "everyday") for t in topics[th]]
    listing = "\n".join(f"[{r['id']}] {r['views']:,} views | {r['title']} | {r['desc'][:250]}" for r in rows)
    system = "You plan topics for a science YouTube channel. Answer with one JSON object only."
    prompt = (f"These are the most-viewed science videos of the last {days} days:\n{listing}\n\n"
              f"Propose {n} NEW topic ideas for 45-second science Shorts that ride these trends. Rules:\n"
              "- Each idea must be real, established science or a real, reported discovery described in the videos above.\n"
              "- facts: 2-4 short facts, each either stated in the listed titles/descriptions or long-established textbook science. "
              "No speculation, no rumors, no aliens or conspiracies, no politics.\n"
              f"- Do not repeat or closely overlap these existing topics: {json.dumps(existing)}\n"
              "- theme: space (space, black holes, JWST, NASA), quantum (quantum physics, universe scale) or everyday (everyday physics/chemistry).\n"
              'Return {"ideas": [{"theme", "topic" (max 8 words), "facts": [...], "source_ids": ["video id", ...]}]}')
    print(f"discovery: {len(rows)} trending videos; top: {rows[0]['views']:,} views - {rows[0]['title'][:70]}" if rows else "discovery: no videos", flush=True)
    data, gen = chat_json(system, prompt, max_tokens=2500, temperature=0.4)
    print(f"discovery: {len(data.get('ideas', []))} ideas from {gen}", flush=True)
    names = [p["name"] for p in PROVIDERS if os.environ.get(p["key"])]
    checker = [x for x in names if x != gen]
    by_id = {r["id"]: r for r in rows}
    added = []
    for idea in data.get("ideas", [])[:n]:
        theme, name, facts = idea.get("theme"), (idea.get("topic") or "").strip(), [f for f in idea.get("facts", []) if f][:4]
        if theme not in ("space", "quantum", "everyday") or not name or len(facts) < 2 or BANNED.search(name):
            print(f"  skipped idea (format): {idea}", flush=True)
            continue
        if any(name.lower() == e.lower() for e in existing + [a["topic"] for a in added]):
            print(f"  skipped idea (duplicate): {name}", flush=True)
            continue
        src = [by_id[i] for i in idea.get("source_ids", []) if i in by_id][:2]
        if not src or max(x["views"] for x in src) < 100_000:
            print(f"  skipped idea (no trending video over 100K views behind it): {name}", flush=True)
            continue
        v = None
        for c in checker:  # independent check: never the provider that proposed the idea
            try:
                v, _ = chat_json("You are a strict science fact-checker. Answer with one JSON object only.",
                                 "Are ALL of these statements accurate and well-established (or accurately reported)? "
                                 'Return {"ok": true} or {"ok": false, "issues": [...]}.\n' + "\n".join(f"- {f}" for f in facts),
                                 max_tokens=600, temperature=0.1, skip=tuple(x for x in names if x != c))
                break
            except RuntimeError:
                continue
        if v is None:
            print(f"  skipped idea (no checker available): {name}", flush=True)
            continue
        if v.get("ok") is not True:
            print(f"  rejected idea '{name}': {v.get('issues')}", flush=True)
            continue
        entry = {"topic": name, "facts": facts, "source": f"trend-discovery {datetime.now(timezone.utc):%Y-%m-%d}",
                 "evidence": [{"title": s["title"], "views": s["views"], "channel": s["channel"]} for s in src]}
        topics[theme].append(entry)
        added.append(entry)
        print(f"  + [{theme}] {name}  ({', '.join(f'{s['views']:,} views' for s in src)})", flush=True)
    (CFG_DIR / "topics.json").write_text(json.dumps(topics, indent=1))
    return [a["topic"] for a in added]


def main(days=30, budget=24, new_topics=()):
    """Scan topic demand within a quota budget: new topics first, then the ones scanned longest ago
    (each topic is refreshed about every two weeks; ~102 units per topic)."""
    import time
    topics = json.loads((CFG_DIR / "topics.json").read_text())
    f = CFG_DIR / "topic_demand.json"
    out = json.loads(f.read_text()) if f.exists() else {"topics": {}}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out.update(scanned=today, days=days)
    allt = [(th, t["topic"]) for th in ("space", "quantum", "everyday") for t in topics[th]]
    order = sorted(allt, key=lambda x: (x[1] not in new_topics, out["topics"].get(x[1], {}).get("scanned_on", "")))
    for theme, name in order[:budget]:
        time.sleep(2.5)
        try:
            r = scan(name, days)
        except SystemExit as e:  # quota exhausted: keep what we have
            print(f"stopping scan: {e}", flush=True)
            break
        r.update(theme=theme, scanned_on=today, rescored=today)
        out["topics"][name] = r
        f.write_text(json.dumps(out, indent=1))
        print(f"{r['score']:7.1f}  {theme:<8} {name[:44]:<44} top {r.get('top_views', 0)/1e6:5.2f}M  "
              f">1M:{r.get('over_1m', 0)}  >100K:{r.get('over_100k', 0)}", flush=True)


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
    a = sys.argv
    opt = lambda k, d: int(a[a.index(k) + 1]) if k in a else d
    if "--rescore" in a:
        rescore()
    else:
        new = []
        if "--discover" in a:
            try:
                new = discover(days=14)
            except (SystemExit, RuntimeError) as e:  # YouTube quota or all LLMs down: still run the demand scan
                print(f"discovery skipped this week: {e}", flush=True)
        if "--discover-only" not in a:
            main(opt("--days", 30), opt("--budget", 24), new)
