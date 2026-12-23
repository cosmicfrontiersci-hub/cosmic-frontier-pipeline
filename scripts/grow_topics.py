"""Keep the topic bank growing so videos never repeat: new, fact-checked topics every day (free LLM calls only, no YouTube quota).

  python3 scripts/grow_topics.py [--per-theme 4] [--min-free 40]

For every theme whose number of unused topics is below --min-free, ask the LLM for new topics (textbook-level facts), have a
DIFFERENT provider fact-check the facts, drop near-duplicates of existing topics, and append the survivors to config/topics.json.
"""
import json, os, re, sys
from datetime import datetime, timezone
from common import ROOT, EPISODES
from llm import chat_json, PROVIDERS

TOPICS = ROOT / "config" / "topics.json"
THEMES = {
    "space": "space, planets, moons, stars, black holes, telescopes (JWST, Hubble), space missions, astronomy",
    "quantum": "quantum physics, relativity, particles, cosmology, the scale and age of the universe, famous physics experiments",
    "everyday": "everyday physics, chemistry, weather, materials, food science, the human senses, technology we use daily",
}
BAN = re.compile(r"conspiracy|alien|ufo|astrolog|flat earth|politic|religio|god\b|vaccine|covid|election|war\b", re.I)


def words(x):
    return {w[:5] for w in re.findall(r"[a-z]+", x.lower()) if len(w) > 3}


def used_names():
    out = set()
    for m in EPISODES.glob("*/metadata.json"):
        try:
            out.add(json.loads(m.read_text()).get("topic"))
        except Exception:
            pass
    for f in (ROOT / "config" / "spares").glob("*.json"):
        try:
            out.add(json.loads(f.read_text()).get("topic"))
        except Exception:
            pass
    return out


def grow(per_theme=4, min_free=40):
    topics = json.loads(TOPICS.read_text())
    used = used_names()
    names = [t["topic"] for th in THEMES for t in topics[th]]
    avail = [p["name"] for p in PROVIDERS if os.environ.get(p["key"])]
    added = []
    for th, about in THEMES.items():
        free = [t for t in topics[th] if t["topic"] not in used]
        if len(free) >= min_free:
            print(f"{th}: {len(free)} unused topics, enough", flush=True)
            continue
        prompt = (f"Propose {per_theme + 2} NEW topics for 45-second science Shorts about: {about}.\n"
                  "Each must be a surprising, well-established fact or a famous real discovery that curious people search for. "
                  "facts: 3 short, precise facts (with numbers or dates where they are textbook-standard) that you are certain are true. "
                  "No speculation, rumors, conspiracies, politics or religion. The topic name is max 8 words and makes people curious.\n"
                  f"Do NOT repeat or overlap any of these existing topics: {json.dumps(names)}\n"
                  'Return {"ideas": [{"topic": "...", "facts": ["...", "...", "..."]}]}')
        try:
            data, gen = chat_json("You plan topics for a science YouTube channel. Answer with one JSON object only.", prompt, max_tokens=3000, temperature=0.8)
        except RuntimeError as e:
            print(f"{th}: LLM unavailable ({str(e)[:100]})", flush=True)
            continue
        got = 0
        for idea in data.get("ideas", []):
            name = " ".join(str(idea.get("topic", "")).split()).strip(" .")
            facts = [" ".join(str(f).split()) for f in idea.get("facts", []) if str(f).strip()][:4]
            if got >= per_theme or not name or len(facts) < 2 or BAN.search(name + " ".join(facts)):
                continue
            nw = words(name)
            if any(name.lower() == n.lower() or (nw and len(nw & words(n)) / len(nw | words(n)) >= 0.5) for n in names):
                print(f"  skipped (duplicate): {name}", flush=True)
                continue
            verdict = None
            for c in [x for x in avail if x != gen] + [x for x in avail if x == gen]:  # another provider first
                try:
                    verdict, _ = chat_json("You are a strict science fact-checker. Answer with one JSON object only.",
                                           "Are ALL of these statements accurate and well-established? "
                                           'Return {"ok": true} or {"ok": false, "issues": [...]}.\n' + "\n".join(f"- {f}" for f in facts),
                                           max_tokens=600, temperature=0.1, skip=tuple(x for x in avail if x != c))
                    break
                except RuntimeError:
                    continue
            if not verdict or verdict.get("ok") is not True:
                print(f"  rejected: {name} {verdict and verdict.get('issues')}", flush=True)
                continue
            topics[th].append({"topic": name, "facts": facts, "source": f"auto-grown {datetime.now(timezone.utc):%Y-%m-%d}, fact-checked"})
            names.append(name)
            added.append(name)
            got += 1
            print(f"  + [{th}] {name}", flush=True)
    if added:
        TOPICS.write_text(json.dumps(topics, indent=1))
    print(f"added {len(added)} topics", flush=True)
    return added


if __name__ == "__main__":
    a = sys.argv
    grow(int(a[a.index("--per-theme") + 1]) if "--per-theme" in a else 4, int(a[a.index("--min-free") + 1]) if "--min-free" in a else 40)
