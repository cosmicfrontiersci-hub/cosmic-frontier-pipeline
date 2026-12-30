"""specials/daily/N.txt (hand-written long scripts) -> config/spares/long-hand-N-*.json. These are used first by the daily long slot, one per day.
usage: bank_series.py [first [last]]   (default: every script; pass the first number that is not used yet)"""
import json, re, sys
from common import ROOT
import generate_script as g, scenes


def words(h):
    """header line  words: dinosaur=animals,hunters; mud=mud   -> photo query for these words, in this script only"""
    return [["|".join(x.strip() for x in ws.split(",")), q.strip()] for q, ws in (p.split("=") for p in h.get("words", "").split(";") if "=" in p)]


def load(i):
    h, ps, ch = {}, [], []
    for l in (ROOT / "specials" / "daily" / f"{i}.txt").read_text().splitlines():
        if l.startswith("# "):
            ch.append([l[2:], None])
        elif " | " in l:
            sc, t = l.split(" | ", 1); c = scenes.clean(sc)
            assert c and sc == f"{c['type']}:{c['mode']}", sc
            ps.append([sc, t.strip()])
            if ch[-1][1] is None:
                ch[-1][1] = " ".join(t.split()[:5])
        elif ":" in l:
            k, v = l.split(":", 1); h[k] = v.strip()
    return h, ps, ch


if __name__ == "__main__":
    N = sorted(int(p.stem) for p in (ROOT / "specials" / "daily").glob("*.txt"))
    a = int(sys.argv[1]) if len(sys.argv) > 1 else N[0]
    b = int(sys.argv[2]) if len(sys.argv) > 2 else N[-1]
    S = {i: load(i) for i in N}
    for old in (ROOT / "config" / "spares").glob("long-hand-*.json"):
        old.unlink()
    for i, (h, ps, ch) in S.items():
        if not a <= i <= b:
            continue
        d = {"title": h["title"], "script": " ".join(t for _, t in ps), "description_p1": h["p1"], "description_p2": h["p2"], "hashtags": [], "tags": [x.strip() for x in h["tags"].split(",")],
             "thumb_words": h["thumb"], "topic": h["topic"], "chapters": [{"title": a, "at": b} for a, b in ch], "_hand": True, "_thumb_scene": h["thumbscene"], "_rate": "-15%", "_kind": "long", "_playlist": h["playlist"], "_scenes": ps, "_board": i, "_words": words(h)}
        if h.get("next") and i + 1 in S:
            d["_next"] = {"topic": S[i + 1][0]["topic"], "teaser": h["next"]}
        e = g.check(json.loads(json.dumps(d)), "long"); n = len(d["script"].split())
        print(f"{i} {d['title']} | {n} words = {n / 172.5:.1f} min | {len(ch)} chapters | {e or 'ok'} | repeat: {g.repeats_earlier(d, 'long') or 'no'}")
        assert not e and n >= 2690, (i, n, e)
        (ROOT / "config" / "spares" / f"long-hand-{i:02d}-{g.slugify(d['title'])}.json").write_text(json.dumps(d, indent=1))
