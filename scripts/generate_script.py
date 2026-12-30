"""Write an episode recipe with the free LLM chain (no Claude needed).

  python3 scripts/generate_script.py short0|short1|short2|long --publish-at <UTC ISO> [--date YYYY-MM-DD]
  python3 scripts/generate_script.py compilation --publish-at <UTC ISO> [--date ...]

Writes episodes/<date>-<slug>/{script.txt, shots.json (with search queries), metadata.json} and prints the slug.
Compilation: writes <comp>, <comp>-hook, <comp>-bridge1, <comp>-bridge2 and prints the compilation slug.
Rules come from CLAUDE.md and docs/benchmark-research.md; every script gets an automatic fact-check pass.
"""
import os, json, pathlib, re, sys, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo
from common import CFG, EPISODES, ROOT, episode_dir
CFG_DIR = ROOT / "config"
from llm import chat_json

KSA = ZoneInfo("Asia/Riyadh")
STYLE = """You write narration for the YouTube channel "Cosmic Frontier Science" (space, black holes, quantum physics, everyday physics and chemistry), modeled on Kurzgesagt, Veritasium, NileRed, What If and Anton Petrov.
VOICE: natural, conversational American English read by a text-to-speech narrator. Short punchy sentences, active verbs, plain punctuation (periods, commas, question marks only). No emojis, no stage directions, no headings, no lists, no parentheses, no quotation marks, no abbreviations. Write numbers the way they are spoken ("fifteen million degrees", "four degrees Celsius").
RULES:
- Sentence one is a shock hook: a counter-intuitive fact, a scale shock, or an urgent "What if" question. Never say "Welcome back", "Hello guys" or "In this video".
- Lead with a concrete object (a coin, an ice cube, a sandwich), then the science. Explain every hard term with a vivid everyday analogy.
- Only state well-established, verifiable science. Use ONLY facts and numbers listed for the chosen topic: no other distances, sizes, masses, dates or statistics. When in doubt, leave it out. Never invent studies, quotes, names or dates.
- No politics, no medical or financial advice, no region-locked references, nothing graphic.
TITLE (35-55 characters, no hashtags, at most one ALL-CAPS word), pick one formula: everyday object x cosmic extreme ("The Deadly Power of a Coin-Sized Black Hole"); "What If" + one concrete change that is NOT true today ("What If Ice Sank Instead of Floating?"), never "What If" in front of something that already happens; impossible/shouldn't exist ("Why the Sun Shouldn't Be Shining at All"); exact big number + why; short object + feeling ("This Star Is Too Big to Exist"); fresh discovery reveal. Make a plain, concrete claim or question a stranger understands in one second: name the real thing and what is strange about it. No vague poetry ("Hidden Secret", "Works Like Magic").
Answer with one JSON object only."""

ANGLES = [
    "SCALE SHOCK: compare two sizes, ages or speeds from the verified facts (or plain words like tiny and huge) and end on the biggest comparison. Never add a new number.",
    "WHAT IF: one concrete change to a familiar thing, then follow the real physics step by step to a surprising ending.",
    "MYTH BUSTER: open with a belief most people hold, say plainly that it is wrong, then show what is really true.",
    "UNSOLVED MYSTERY: show what science knows for certain, then the one question nobody can answer yet, and why it matters.",
    "TRY IT YOURSELF: start from something a student can do or notice today at home or at school, then explain the science behind it.",
    "YOU VS THE UNIVERSE: put the viewer's own body, hand or eye inside the story so the science feels personal.",
    "HOW DO WE KNOW: explain the clever experiment or measurement that proved this, so viewers learn how scientists think.",
    "TWO MINDS: give one simple everyday picture a child can understand, then one deeper line that a physics teacher or professor would nod at.",
]
AUDIENCE = ("AUDIENCE: curious people of every age, including school children, students, teachers and professors. Keep the language simple enough for a "
            "twelve-year-old but never talk down and never say anything a professor would call wrong. Make people stuck: plant an open question in the "
            "first ten seconds and pay it off only at the very end. Make it worth sharing: include one line a viewer would repeat to a friend or a classmate. "
            "HARD RULE: every number, size, count, date or percentage in the script must appear in the verified facts of the chosen topic. Analogies use plain words only (a grain of sand, a stadium) and never carry a new figure like 'a hundred million fit across a hair'. A fact-checker rejects any invented figure. "
            "SHOW IT: every sentence describes something that can be seen happening (a thing moving, growing, colliding, glowing), because each one is illustrated with a moving science scene.")



def title_worn(title, n=10):
    """Titles must not look mass-produced: 'What If' and coin/penny titles at most 2 in any 10 videos."""
    last = [t.lower() for t in recent_titles(n)]
    if re.match(r"what if", title, re.I) and sum(t.startswith("what if") for t in last) >= 2:
        return "too many recent titles start with What If: write this title as a direct claim or a Why / How question"
    if re.search(r"coin|penny", title, re.I) and sum(bool(re.search(r"coin|penny", t)) for t in last) >= 2:
        return "too many recent titles use a coin or a penny: use a different object"
    return ""


FORBIDDEN = ("welcome back", "hello guys", "in this video", "smash that")


def _words(x):
    return {w[:5] for w in re.findall(r"[a-z]+", (x or "").lower()) if len(w) > 3}


def repeats_earlier(data, fmt, n=200):
    """True when this script's topic or title duplicates a video already made (any slot, last n episodes)."""
    topic = (data.get("topic") or "").strip().lower()
    tw = _words(data.get("title"))
    for m in sorted(EPISODES.glob("*/metadata.json"), reverse=True)[:n]:
        try:
            d = json.loads(m.read_text())
        except Exception:
            continue
        if topic and not topic.startswith("news:") and topic == (d.get("topic") or "").strip().lower() and d.get("format") == fmt:
            return f"topic '{data.get('topic')}' was already published as '{d.get('title')}'"
        ow = _words(d.get("title"))
        if tw and ow and len(tw & ow) / len(tw | ow) >= 0.6:
            return f"title is almost the same as the earlier video '{d.get('title')}'"
    return ""


def recent_titles(n=60):
    out = []
    for m in sorted(EPISODES.glob("*/metadata.json"), reverse=True)[:n]:
        try:
            out.append(json.loads(m.read_text())["title"])
        except Exception:
            pass
    return out


def headlines(limit=12):
    feeds = ["https://www.sciencedaily.com/rss/space_time.xml", "https://www.sciencedaily.com/rss/matter_energy.xml",
             "https://www.nasa.gov/feed/"]
    items = []
    for f in feeds:
        try:
            with urllib.request.urlopen(urllib.request.Request(f, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                root = ET.fromstring(r.read())
            items += [i.findtext("title", "").strip() for i in root.iter("item")][:6]
        except Exception:
            pass
    return [t for t in items if t][:limit]


def viewer_questions(n=6):
    f = CFG_DIR / "viewer_requests.json"
    try:
        return [r["q"] for r in json.loads(f.read_text())[-n:]]
    except Exception:
        return []


HOOKY = re.compile(r"\b(size|scale|wide|older|age|billion|million|coin|never|touch|weigh|float|fast|tiny|empty|silent|if|shrank|sugar|stardust|moving)\b", re.I)


def topic_options(playlist, k=8, kind=None):
    import random
    allt = json.loads((CFG_DIR / "topics.json").read_text())
    pool = ([dict(t, theme=th) for th in ("space", "quantum", "everyday") for t in allt.get(th, [])]
            if playlist == "*" else [dict(t, theme=playlist) for t in allt.get(playlist, [])])
    used = set()
    for m in EPISODES.glob("*/metadata.json"):
        try:
            used.add(json.loads(m.read_text()).get("topic"))
        except Exception:
            pass
    used |= spare_topics()
    used |= {v["topic"] for kk, v in load_plans().items() if kk != kind}  # announced to viewers for another slot
    free = [t for t in pool if t["topic"] not in used]
    if not free:  # pool used up: never random repeats; the topic published longest ago comes back first
        last = {}
        for m in sorted(EPISODES.glob("*/metadata.json")):
            try:
                last[json.loads(m.read_text()).get("topic")] = m.parent.name
            except Exception:
                pass
        free = sorted(pool, key=lambda t: last.get(t["topic"], ""))[:max(k, 8)]
        print("WARNING: every vetted topic has been used; reusing the oldest ones (grow_topics.py should have refilled the bank)", flush=True)
    random.shuffle(free)
    dem_f = CFG_DIR / "topic_demand.json"
    if dem_f.exists():  # proven demand first (weekly YouTube scan of the last 30 days)
        dem = json.loads(dem_f.read_text()).get("topics", {})
        free.sort(key=lambda t: -(dem.get(t["topic"], {}).get("score", 0) + (15 if HOOKY.search(t["topic"]) else 0)))  # scale / what-if / paradox hooks won on this channel
        out = []
        for t in free[:k]:
            d = dem.get(t["topic"], {})
            best = (d.get("videos") or [{}])[0]
            t = dict(t, demand_last_30_days=f"top video {d.get('top_views', 0):,} views; {d.get('over_100k', 0)} videos over 100K",
                     winning_title=best.get("title", ""))
            out.append(t)
        return out
    return free[:k]


SPARES = CFG_DIR / "spares"


def spare_topics():
    return {json.loads(f.read_text()).get("topic") for f in SPARES.glob("*.json")} if SPARES.exists() else set()


def used_topics(fmt):
    """Topics already published in this format. A Short on a topic does not block a long-form deep dive on it (and vice versa)."""
    used = set()
    for m in EPISODES.glob("*/metadata.json"):
        try:
            d = json.loads(m.read_text())
            if d.get("format") == fmt:
                used.add(d.get("topic"))
        except Exception:
            pass
    return used


def take_spare(fmt, playlist, hand=False):
    """Emergency: a script generated and fact-checked earlier, for the same format (and theme for Shorts)."""
    if not SPARES.exists():
        return None
    used = used_topics(fmt)
    for f in sorted(SPARES.glob(f"{fmt}-*.json")):
        d = json.loads(f.read_text())
        if hand and not d.get("_hand"):
            continue
        if d.get("topic") in used or (fmt == "short" and d.get("_playlist") != playlist) or repeats_earlier(d, fmt):
            continue
        d["_file"] = str(f)
        return d
    return None


PLANS = CFG_DIR / "next_up.json"


def load_plans():
    return json.loads(PLANS.read_text()) if PLANS.exists() else {}


def planned_option(kind):
    """The topic announced at the end of the previous video of this slot: it must be delivered next."""
    pl = load_plans().get(kind)
    if not pl:
        return None
    done = set()
    for m in EPISODES.glob("*/metadata.json"):
        try:
            done.add(json.loads(m.read_text()).get("topic"))
        except Exception:
            pass
    if pl["topic"] in done:
        return None
    allt = json.loads((CFG_DIR / "topics.json").read_text())
    for th in ("space", "quantum", "everyday"):
        for t in allt.get(th, []):
            if t["topic"] == pl["topic"]:
                return dict(t, theme=th)
    return None


TEASER_SYS = ("You write one-sentence teasers for the end of a science YouTube video, announcing the NEXT video. "
              'Return JSON {"teaser": "<text>"}: 12 to 22 words, spoken English, a curiosity-gap question or promise, '
              "no numbers or facts beyond those in the topic name, no quotation marks, no parentheses, no episode numbers.")


def make_teaser(topic):
    try:
        out, _ = chat_json(TEASER_SYS, f"Next video topic: {topic}", max_tokens=300, temperature=0.7)
        t = " ".join(str(out.get("teaser", "")).split()).strip().strip('"')
        if 8 <= len(t.split()) <= 30 and not re.search(r"[()\[\]*#\"]", t):
            return t if t[-1] in ".?!" else t + "."
    except Exception as e:
        print(f"teaser LLM failed ({str(e)[:120]}); using a template", flush=True)
    return f"The surprising science behind one idea: {topic.rstrip('.').lower()}."


def add_next_teaser(data, kind, playlist, fmt, pool_playlist):
    """Story-style ending: tell viewers what the next video is about, and keep that promise (next_up.json)."""
    plans = load_plans()
    cur = plans.get(kind)
    if data.get("_hand"):  # hand-written series: each script already knows what comes next
        plans.pop(kind, None)
        nxt = data.get("_next")
        if nxt:
            plans[kind] = nxt
        PLANS.write_text(json.dumps(plans, indent=1))
        if nxt:
            data["script"] = data["script"].rstrip() + " And next time: " + nxt["teaser"][0].lower() + nxt["teaser"][1:]
            data["description_p2"] = (data.get("description_p2", "").rstrip() + " Coming next: " + nxt["teaser"]).strip()
        return
    if cur and cur["topic"] != data.get("topic") and cur["topic"] not in used_topics(fmt):  # a spare or a different topic was used: the promise still stands
        nxt = cur
    else:
        opts = [o for o in topic_options(pool_playlist, 10, kind) if o["topic"] != data.get("topic")]
        if not opts:
            return
        nxt = {"topic": opts[0]["topic"], "teaser": make_teaser(opts[0]["topic"])}
        plans[kind] = nxt
        PLANS.write_text(json.dumps(plans, indent=1))
    if fmt == "long":  # the final sentence of the video
        data["script"] = data["script"].rstrip() + " And next time: " + nxt["teaser"][0].lower() + nxt["teaser"][1:]
    data["description_p2"] = (data.get("description_p2", "").rstrip() + " Coming next: " + nxt["teaser"]).strip()


ASK_SHORT = ["Ask your science question in the comments.", "Tell us in the comments what to explain next.", "Ask us anything in the comments."]
ASK_LONG = ["Do you have a question about any of this? Ask it in the comments, and tell us what you want explained next. We read every comment.",
            "Is there something here you still want explained? Ask your question in the comments, and share this video with a student or a teacher who would enjoy it.",
            "What would you like to understand next? Tell us your interest in the comments, whether it is planets, atoms or everyday science, and we will build a video for it."]


def has_question_invite(script):
    t = script.lower()
    return "comment" in t and ("question" in t or " ask " in t or "ask us" in t or "tell us" in t)


def ensure_question_invite(data, fmt):
    """Every video invites viewers to ask questions in the comments (we answer them). Added in code so it never depends on the LLM.
    Shorts: second-to-last sentence (the last one must still loop into the opening). Long-form: right at the end, before the next-video teaser."""
    sc = data["script"].rstrip()
    if not has_question_invite(sc):
        k = sum(map(ord, data.get("title", "x"))) % 3
        if fmt == "short":
            sents = re.split(r"(?<=[.?!])\s+", sc)
            sents.insert(max(len(sents) - 1, 1), ASK_SHORT[k])
            sc = " ".join(sents)
        else:
            sc = sc + " " + ASK_LONG[k]
        data["script"] = sc
    d2 = data.get("description_p2", "").rstrip()
    if "comments" not in d2.lower():
        data["description_p2"] = (d2 + " Have a science question or a topic you want next? Tell us in the comments and we will answer it. Share this with a student, a teacher or a curious kid.").strip()


def slugify(t):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", t.lower())).strip("-")[:60]


def words(s):
    return len(s.split())


def chunk_script(script, target):
    """Split narration into shots of ~target words (≈4-6 s each), preferring sentence and comma boundaries."""
    sentences = re.split(r"(?<=[.?!])\s+", script.strip())
    pieces = []
    for s in sentences:
        w = s.split()
        if len(w) <= target + 6:
            pieces.append(w)
        else:  # long sentence: cut at commas, then evenly
            parts, cur = [], []
            for tok in w:
                cur.append(tok)
                if tok.endswith(",") and len(cur) >= target * 0.6:
                    parts.append(cur); cur = []
            if cur:
                parts.append(cur)
            for p in parts:
                for i in range(0, len(p), target + 4):
                    pieces.append(p[i:i + target + 4])
    shots, cur = [], []
    for p in pieces:
        if cur and len(cur) + len(p) > target + 4:
            shots.append(cur); cur = []
        cur = cur + p
        if len(cur) >= target:
            shots.append(cur); cur = []
    if cur:
        if shots and len(cur) < target / 2:
            shots[-1] += cur
        else:
            shots.append(cur)
    return [" ".join(s) for s in shots]


def check(data, kind):
    errs = []
    sc = re.sub(r"[()\[\]*#\"]", "", data.get("script", ""))
    sc = re.sub(r"  +", " ", sc)
    data["script"] = sc  # stray quotes/brackets/asterisks are harmless for the voice: strip them instead of rejecting the script
    lo, hi = (115, 130) if kind.startswith("short") else ((2600, 3300) if data.get("_hand") else (1300, 1850))
    n = words(sc)
    if not lo <= n <= hi:
        errs.append(f"script has {n} words; it must have {lo}-{hi}")
    t = data.get("title", "")
    if not 20 <= len(t) <= 58 or "#" in t:
        errs.append(f"title must be 20-58 characters with no hashtags (got {len(t)})")
    stop = {"the", "a", "an", "of", "in", "and", "on", "with", "to", "why", "what", "how", "if", "is", "are", "it", "at", "all", "your", "you", "this", "that", "be", "for", "from", "really", "actually"}
    tw = {w for w in re.findall(r"[a-z]+", t.lower()) if w not in stop and len(w) > 2}
    if tw and not any(w[:5] in sc.lower() for w in tw):
        errs.append("the title must describe exactly what the script is about (share its key words)")
    if title_worn(t):
        errs.append(title_worn(t))
    if len(data.get("tags", [])) < 12:
        errs.append("give 15 tags")
    if any(f in sc.lower() for f in FORBIDDEN):
        errs.append("remove banned phrases like 'welcome back' or 'in this video'")
    tail = sc.lower()
    if not ("subscribe" in tail and "bell" in tail and "like" in tail):
        errs.append("ask viewers to like, subscribe and tap the bell icon")
    if re.search(r"[()\[\]*#\"]", sc):
        errs.append("no brackets, asterisks, hashtags or quotation marks in the script")
    if kind == "long":
        norm = lambda s: re.sub(r"[^a-z0-9' ]", "", s.lower())
        body = " ".join(norm(sc).split())
        chs = data.get("chapters", [])
        if not 4 <= len(chs) <= (18 if data.get("_hand") else 7):
            errs.append("give 4-6 chapters")
        for c in chs:
            if " ".join(norm(c.get("at", "")).split()) not in body:
                errs.append(f"chapter 'at' text not found verbatim in script: {c.get('at')}")
    return errs


def ask(system, prompt, kind, schema_hint, tries=3, max_tokens=4096):
    msg = prompt + "\n\nReturn JSON with exactly these keys: " + schema_hint
    last = None
    for _ in range(tries):
        data, prov = chat_json(system, msg, max_tokens=max_tokens)
        errs = check(data, kind)
        if not errs:
            return data, prov
        last = errs
        msg = prompt + "\n\nYour previous answer had these problems, fix all of them: " + "; ".join(errs) + \
            "\nPrevious script for reference:\n" + data.get("script", "")[:9000] + "\n\nReturn JSON with exactly these keys: " + schema_hint
    raise SystemExit(f"Could not get a valid {kind} script: {last}")


class Repeat(Exception):
    pass


def repair(data, issues, kind, options):
    """Fix only the sentences the fact-checker rejected (one small request) instead of rewriting the whole script. True when something changed and the script is still valid."""
    topic = next((o for o in options if o["topic"] == data.get("topic")), {})
    try:
        fix, _ = chat_json("You correct science narration. Answer with one JSON object only.",
                           "A fact-checker rejected statements in this narration. For every sentence that contains one of the problems, give the sentence exactly as written and a corrected "
                           "sentence of about the same length in the same friendly spoken style. If a claim cannot be made true, replace it with a plain true sentence from the verified facts. "
                           "Use no number that is not in the verified facts or in the fact-checker's correction. No quotation marks inside sentences. Change nothing else.\n"
                           'Return {"edits": [{"old": "<exact sentence>", "new": "<corrected sentence>"}]}.\n\n'
                           f"PROBLEMS: {json.dumps(issues)}\nVERIFIED FACTS: {json.dumps(topic.get('facts', []))}\n\nNARRATION:\n{data['script']}", max_tokens=2500, temperature=0.2)
    except RuntimeError:
        return False
    old_script, old_ch = data["script"], json.loads(json.dumps(data.get("chapters", [])))
    sc, n = " ".join(old_script.split()), 0
    for e in fix.get("edits", []):
        a, b = " ".join(str(e.get("old", "")).split()), " ".join(re.sub(r'[()\[\]*#"]', "", str(e.get("new", ""))).split())
        if len(a.split()) < 3 or a not in sc:
            continue
        for c in data.get("chapters", []):  # keep chapter marks valid when their first sentence changes
            if a.startswith(c.get("at", "\0")) and b:
                c["at"] = " ".join(b.split()[:5])
        sc = " ".join(sc.replace(a, b, 1).split())
        n += 1
    data["script"] = sc
    if n and not check(data, kind):
        print(f"[repair] corrected {n} sentence(s)", file=sys.stderr)
        return True
    data["script"], data["chapters"] = old_script, old_ch
    return False


def ask_long(system, prompt, options, forced=False):
    """Long-form in small steps: one small outline request, then 4 chapter requests of about 350 words each, answered as PLAIN TEXT
    (no JSON to break) with 5 s between calls. Every request stays far below the free per-minute token limits."""
    import time
    outline_hint = ('{"title", "topic" (copy the chosen topic name exactly), "thumb_words" (2-4 words), "description_p1", "description_p2", '
                    '"hashtags", "tags" (15), "sections": [{"heading" (3-6 words), "covers" (one sentence: what this part explains and its twist)}] }')
    data, prov = chat_json(system, prompt.split("Write a long-form")[0] + "\nPLAN a long-form explainer (8-10 minutes) in exactly 4 chapters. "
                           "Chapter 1 opens with the shock hook, chapters 2-3 each open with a re-hook (a new twist, an unanswered question or a scale comparison), "
                           "chapter 4 resolves everything and ends with the closing call to action.\n"
                           + prompt[prompt.index("Build the whole video"):] + "\nReturn JSON with exactly these keys: " + outline_hint, max_tokens=3000)
    secs = data.get("sections", [])
    if len(secs) != 4:
        raise SystemExit(f"outline had {len(secs)} chapters, need 4")
    dup = "" if forced else repeats_earlier(data, "long")
    if dup:  # find out before writing 1,500 words, not after
        raise Repeat(dup)
    topic = next((o for o in options if o["topic"] == data.get("topic")), options[0])
    facts = json.dumps(topic.get("facts", []))
    plan = "\n".join(f"{i + 1}. {x['heading']}: {x['covers']}" for i, x in enumerate(secs))
    roles = ["Open with a shock hook in the very first sentence. Never say welcome back or in this video. About two thirds through, add a re-hook: a new twist or an unanswered question.",
             "Start with a re-hook (a new twist or an unanswered question). After about four sentences add one short line asking viewers to like the video and subscribe so they never miss the next chapter of the story. About two thirds through, add another re-hook.",
             "Start with a re-hook (a new twist or a scale comparison). About two thirds through, add one more unanswered question that the last chapter will resolve.",
             "Resolve the story and tie it back to the opening. End with a closing line asking viewers to like, subscribe and tap the bell icon so they never miss the next chapter of the story, then one more line inviting questions in the comments."]
    texts, tail = [], ""
    for i, x in enumerate(secs):
        if i:
            time.sleep(5)
        for attempt in range(2):
            t, _ = chat_json(system, (
                f"Video: {data['title']}. Plan:\n{plan}\n\nVerified facts you may use: {facts}\n"
                "You may add well-established textbook science explanations and everyday analogies, but every number, date, distance, mass or statistic must come from the verified facts. "
                "Never exaggerate and never invent a comparison: no claim that something small outshines, outweighs, contains or outruns something huge unless a verified fact says so.\n"
                f"{'The previous chapter ended with: ' + tail if tail else ''}\n"
                f"Write ONLY chapter {i + 1} of 4 ({x['heading']}): {x['covers']}. {roles[i]}\n"
                "Length: 340 to 380 words. Spoken narration only, plain punctuation, no headings, no lists, no quotation marks, no parentheses, no asterisks. "
                "Reply with the narration text only."), max_tokens=2400, temperature=0.7, plain=True)
            if 300 <= words(t) <= 450:
                break
        texts.append(t.strip())
        tail = " ".join(t.split()[-30:])
    script = " ".join(texts)
    data["script"] = script
    data["chapters"] = [{"title": x["heading"], "at": " ".join(texts[i].split()[:5])} for i, x in enumerate(secs)]
    errs = check(data, "long")
    if errs:
        raise SystemExit("long script problems: " + "; ".join(errs))
    return data, prov


def fact_check(script, kind, gen_provider):
    """Independent check by a different provider when possible. Returns a list of false statements (empty = OK)."""
    sys_fc = "You are a strict science fact-checker for a science YouTube channel. Answer with one JSON object only."
    prompt = ("Check this narration ONLY for statements that are factually false, wildly exaggerated, speculative claims presented as fact, or wrong numbers.\n"
              "Simplifications, everyday analogies and clearly hypothetical what-if scenarios are fine.\n"
              'Return {"ok": true} if nothing is false, otherwise {"ok": false, "issues": ["<false statement> -> <correct fact>", ...]}.\n\n'
              "NARRATION:\n" + script)
    from llm import PROVIDERS
    import os
    names = [p["name"] for p in PROVIDERS if os.environ.get(p["key"])]
    order = [n for n in names if n != gen_provider] + [n for n in names if n == gen_provider]
    issues, checks = [], 0
    for n in order:  # two independent approvals required (other providers first, generator last)
        try:
            data, prov = chat_json(sys_fc, prompt, max_tokens=1500, temperature=0.1, skip=tuple(x for x in names if x != n))
        except RuntimeError:
            continue
        found = [] if data.get("ok") is True else [str(i) for i in data.get("issues", [])] or ["unspecified issue"]
        print(f"[fact-check by {prov}] " + ("OK" if not found else "; ".join(found)[:400]), file=sys.stderr)
        issues += found
        checks += 1
        if issues or checks == 2:
            break
    if checks == 0:
        issues = ["no fact-checker available"]
    return issues


VISUALS = {"andromeda": "andromeda galaxy", "hubble": "hubble deep field", "webb": "webb deep field", "microwave": "cosmic microwave background", "bang": "cosmic microwave background", "redshift": "galaxy cluster", "lightyear": "galaxy cluster", "expansion": "cosmic web", "cosmic": "cosmic web", "observable": "hubble ultra deep field", "galaxy": "galaxy", "galaxies": "galaxy", "star": "stars", "stars": "stars", "sun": "sun", "solar": "sun", "light": "sun",
           "universe": "nebula", "space": "space", "planet": "planet", "earth": "earth from space", "moon": "moon", "atom": "atom",
           "atoms": "atom", "electron": "abstract particles", "quantum": "abstract particles", "water": "water", "ice": "ice",
           "lightning": "lightning", "coin": "coin", "paper": "nebula", "ocean": "earth from space", "sky": "milky way",
           "black": "black hole", "telescope": "telescope", "time": "black hole", "clock": "black hole", "bread": "galaxy", "sound": "nebula",
           "heat": "sun", "hot": "sun", "cold": "frost", "balloon": "balloon", "ship": "earth from space", "horizon": "earth from space",
           "glow": "nebula", "radio": "radio telescope", "expand": "nebula", "stretch": "galaxy", "fog": "nebula", "supernova": "supernova", "comet": "comet", "mars": "mars surface", "jupiter": "jupiter hubble", "saturn": "saturn rings", "milky": "milky way"}
DEFAULT_VISUALS = [["nebula", "stars"], ["galaxy", "space"], ["milky way", "stars"], ["nebula", "galaxy"], ["planet", "earth from space"]]


def fallback_queries(chunks):
    out = []
    for i, c in enumerate(chunks):
        hits = []
        for w in re.findall(r"[a-z]+", c.lower()):
            v = VISUALS.get(w)
            if v and v not in hits:
                hits.append(v)
        pair = (hits + DEFAULT_VISUALS[i % len(DEFAULT_VISUALS)])[:2]
        out.append(pair)
    return out


def shot_queries(chunks, title):
    """-> list of (queries, label) per chunk. label = short on-screen headline used by the concept card."""
    out = []
    for i in range(0, len(chunks), 45):  # long scripts have 100-220 shots: far too many for one answer
        part = chunks[i:i + 45]
        try:
            out += _llm_shot_queries(part, title)
        except Exception as e:  # LLM down: pick footage by keywords; shots without a keyword match become animated scenes
            print(f"(footage queries by keyword fallback: {str(e)[:80]})", file=sys.stderr, flush=True)
            out += [(q, "", None, "footage") for q in fallback_queries(part)]
    return out


def _llm_shot_queries(chunks, title):
    numbered = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(chunks))
    import scenes
    data, _ = chat_json("You choose pictures for a science video so that every picture matches the sentence being spoken. Answer with one JSON object only.", (
        f"Video: {title}\nFor each numbered narration chunk return:\n"
        "- q: 1 or 2 search queries of 1-3 words for free stock footage or photos (Pixabay, NASA). Each query names the specific thing the "
        "narration literally talks about: the object, material, instrument, planet, particle, body part or phenomenon "
        "(feather, brain scan, popcorn kernel, lightning, magnet, laboratory, atom model, Saturn rings, Andromeda galaxy, Hubble Deep Field). "
        "Use space imagery (galaxies, nebulae, stars, black holes, Sun, planets, Moon, Earth from space) ONLY when the narration is about space or astronomy. "
        "For everyday physics, chemistry, biology or quantum topics use the real everyday object or lab scene, never galaxies as decoration. "
        "NEVER people's faces, animals (unless named), cities, vehicles, religion, text, logos or screens. "
        "If nothing concrete can be filmed, return q as an empty list.\n"
        f"- scene: ALWAYS give one animated science scene that shows what this chunk explains, as \"type:mode\", only from this menu: {scenes.GUIDE}. "
        "Pick the one that shows the actual mechanism or object in the sentence, and vary the scenes across the video.\n"
        "- use: \"footage\" when the chunk names an ordinary object, place or planet that a camera or telescope can film; \"scene\" when it explains something invisible, "
        "microscopic, a cause, a mechanism, a comparison or an idea.\n"
        "- label: a 2-4 word on-screen headline for this chunk in plain words, no quotes (for example: Prediction signal, 8 minutes old, No air no sound).\n"
        f'Return {{"shots": [{{"q": ["q1","q2"], "label": "...", "scene": "type:mode", "use": "scene"}}, ...]}} with exactly {len(chunks)} items.\n\n{numbered}'),
        max_tokens=4096, temperature=0.3)
    items = data.get("shots") or []
    out = []
    for i in range(len(chunks)):
        it = items[i] if i < len(items) and isinstance(items[i], dict) else {}
        q = [str(x).strip() for x in (it.get("q") or []) if str(x).strip()][:2]
        label = re.sub(r"[^A-Za-z0-9 ,'-]", "", str(it.get("label") or "")).strip()[:40]
        out.append((q, label, scenes.clean(it.get("scene")), "footage" if str(it.get("use")).lower() == "footage" and q else "scene"))
    return out


NASA_VARIANTS = {
    "galax": ["spiral galaxy", "galaxy cluster", "hubble deep field", "andromeda galaxy", "elliptical galaxy", "colliding galaxies", "galaxy hubble"],
    "nebula": ["nebula hubble", "planetary nebula", "pillars of creation", "orion nebula", "carina nebula webb", "supernova remnant", "crab nebula"],
    "star": ["star cluster", "star forming region", "red giant star", "white dwarf", "globular cluster", "stellar nursery", "pleiades"],
    "sun": ["solar flare", "sun corona", "solar eruption", "sunspot", "solar dynamics observatory sun", "solar prominence"],
    "planet": ["exoplanet", "jupiter hubble", "saturn rings", "mars surface", "venus surface", "neptune", "earth from space"],
    "black hole": ["black hole accretion disk", "supermassive black hole", "black hole jet", "event horizon telescope", "black hole chandra", "gravitational lensing"],
    "space": ["hubble ultra deep field", "cosmic web", "galaxy cluster lensing", "webb first deep field", "deep space"],
    "universe": ["cosmic microwave background", "hubble ultra deep field", "galaxy cluster", "cosmic web", "webb deep field"],
    "milky way": ["milky way galactic center", "milky way infrared", "milky way spitzer", "galactic center"],
    "moon": ["lunar surface", "full moon", "lunar crater", "moon apollo"],
    "earth from space": ["earth from orbit", "blue marble", "earth horizon", "earth night lights"],
    "comet": ["comet", "comet tail", "asteroid", "meteor"],
    "supernova": ["supernova remnant", "crab nebula", "cassiopeia a", "supernova 1987a"],
}
COSMIC = re.compile(r"galax|nebula|black hole|sun\b|moon|mars|jupiter|saturn|venus|mercury|neptune|uranus|planet|supernova|comet|asteroid|milky way|aurora|"
                    r"hubble|webb|telescope|earth from space|solar|star|space|cosmic|universe|cluster|pulsar|quasar|eclipse|radio|atom|particle")


# Real things a camera can film: named in a sentence of a hand-written script -> a photo of exactly that (query on the right).
PHOTOS = [(rf"\\b({k})\\b", q) for k, q in {
    "dinosaurs?|tyrannosaurus|triceratops": "dinosaur skeleton", "fossils?|bones": "fossil", "ferns?": "fern", "crocodiles?": "crocodile", "turtles?": "turtle", "frogs?": "frog", "sharks?": "shark", "snakes": "snake",
    "feathers?": "feather", "birds?|geese": "birds flying", "eagles?": "eagle", "albatross|swift": "seagull flying", "ants?": "ant macro", "spiders?": "spider", "beetles?": "beetle", "bees?": "bee", "fly|flies": "fly insect", "elephants?": "elephant",
    "pond": "pond", "waterfall": "waterfall", "ocean|sea": "ocean waves", "beach|shore": "beach", "river|rivers": "river", "rain": "rain", "snow|snowflakes?": "snowflake", "iceberg|icebergs": "iceberg", "volcanoes|volcano": "volcano eruption",
    "lightning": "lightning", "thunder|storms?|thunderstorm": "thunderstorm", "rainbow": "rainbow", "mountains?|everest": "mountain peak", "desert": "desert", "forests?|jungles?": "forest", "trees?": "tree", "caves?": "cave", "mine|mines": "mine tunnel",
    "bananas?": "banana", "bread": "bread", "rice": "rice grains", "coffee": "coffee cup", "tea": "tea cup", "potatoes": "potatoes", "nuts": "nuts", "cake": "cake", "eggs?": "egg", "salt": "salt crystals", "sugar": "sugar cubes",
    "airplanes?|passenger plane|big plane|planes": "airplane flying", "wings?": "airplane wing", "helicopters?": "helicopter", "rockets?|launch": "rocket launch", "satellites?": "satellite", "space station": "space station", "astronauts?": "astronaut",
    "telescopes?": "telescope observatory", "antennas?|radio telescope": "radio telescope", "microscopes?": "microscope", "laboratory|laboratories": "laboratory", "lasers?": "laser", "magnets?|compass": "compass", "clocks?|watch": "clock", "pendulums?": "pendulum",
    "paper": "paper", "chess|chessboard": "chess board", "coins?|cents?": "coins", "money|dollars?": "money", "books?|notebook": "book", "candles?": "candle", "smoke": "smoke", "fire|flames?": "fire flame", "mirrors?": "mirror", "glass": "glass", "gold|ring": "gold", "diamonds?": "diamond",
    "guitar|strings": "guitar strings", "bells?": "bell", "drums?": "drum", "violin": "violin", "bridge": "bridge", "train|trains": "train", "ship|ships|boat": "ship sea", "submarine": "submarine", "bicycles?": "bicycle", "spoon": "spoon", "kitchen": "kitchen", "oven": "oven",
    "computers?|chips?": "computer chip", "phone": "smartphone", "cables?": "cable", "battery|batteries": "battery", "power plant": "power plant", "x rays?|x ray": "x-ray", "blood": "blood cells", "brain": "brain", "bacteria|bacterium": "bacteria", "cells?": "cells microscope", "dna|genes": "dna",
    "balloons?": "balloon", "bubbles?": "soap bubble", "pebbles?|stones?": "pebbles", "sand": "sand", "clay": "clay", "granite": "granite", "crystals?": "crystal", "sponge": "sponge", "leaf|leaves": "leaf", "seeds?": "seeds", "flowers?": "flower", "grass": "grass", "plants?": "green plant",
    "fish": "fish", "mice|mouse": "mouse animal", "library": "library", "church|castles?": "castle", "city|cities": "city skyline", "earthquakes?": "seismograph", "tsunami|waves": "ocean waves", "ice": "ice", "frost|freez\\w+": "frost", "steam": "steam", "sunset|sunrise": "sunset"}.items()]


def named_photos(text):
    """Up to two photo queries for the things this sentence names, in the order they are spoken."""
    hits = sorted((m.start(), q) for rx, q in PHOTOS for m in [re.search(rx, text, re.I)] if m)
    return list(dict.fromkeys(q for _, q in hits))[:2]


def write_episode(slug, kind, data, publish_at, playlist, fmt):
    ep = episode_dir(slug)
    script = data["script"].strip()
    (ep / "script.txt").write_text(script + "\n")
    chunks = chunk_script(script, 12 if fmt == "short" else 13)
    # hand-written scripts: no AI guessing. Every picture comes from the words of the sentence or the paragraph's own scene, and is reviewed on a storyboard.
    qs = [(named_photos(c), "", None, "footage") for c in chunks] if data.get("_scenes") else shot_queries(chunks, data.get("title", slug))
    paras = []
    if data.get("_scenes"):  # hand-picked scene per paragraph: used when the AI gave none or suggested one that is off the subject
        norm = lambda x: re.sub(r"[^a-z0-9 ]", "", x.lower())
        import scenes
        para = [(norm(t), scenes.clean(sc)) for sc, t in data["_scenes"]]
        fixed, last = [], None
        for c, (q, label, scene, use) in zip(chunks, qs):
            hit = next((sc for t, sc in para if norm(c)[:40] in t), last)
            last = hit
            fixed.append((q, label, scene or scenes.pick(c) or hit, "footage" if q else "scene"))
            paras.append(hit)
        qs = fixed
    shots = []
    for i, (c, (q, label, scene, use)) in enumerate(zip(chunks, qs), 1):
        at = " ".join(c.split()[:4])
        qq = [["pixabay_video", x] for x in q[:2]] + [["pixabay_photo", x] for x in q[:2]]
        for x in q[:2]:  # real NASA imagery: a specific, varied NASA query for every cosmic query
            if COSMIC.search(x.lower()):
                v = next((vs for k, vs in NASA_VARIANTS.items() if k in x.lower()), None)
                qq.append(["nasa_image", v[i % len(v)] if v and len(x.split()) <= 2 else x])
        shots.append({"id": i, "at": at, "desc": c[:80], "text": c, "queries": qq, "label": label or (q[0] if q else ""),
                      "scene": scene, "use": use, **({"para": paras[i - 1]} if paras and paras[i - 1] else {})})
    (ep / "shots.json").write_text(json.dumps(shots, indent=1))
    tags_line = " ".join(dict.fromkeys(["#space", "#science", "#physics", "#universe"] +
                                       ["#" + re.sub(r"[^A-Za-z0-9]", "", h.lstrip("#")) for h in data.get("hashtags", [])][:3] +
                                       (["#shorts"] if fmt == "short" else [])))
    desc = f"{data.get('description_p1', '').strip()}\n\n{data.get('description_p2', '').strip()}\n\nFootage: Pixabay and NASA (public domain).\n\n{tags_line}"
    meta = {"format": fmt, "title": data["title"].strip()[:60], "description": desc, "tags": data.get("tags", [])[:15],
            "privacy": "private", "publishAt": publish_at, "playlist": playlist, "slot": kind,
            "thumb_words": data.get("thumb_words", ""), "generated_by": "llm-chain"}
    if data.get("_hand"):
        meta.update(section_cards=False, voice_rate=data.get("_rate"), board=data.get("_board"), thumb_scene=data.get("_thumb_scene"), generated_by="hand-written")
    if data.get("chapters"):
        meta["chapters"] = [{"at": c["at"], "title": c["title"]} for c in data["chapters"]]
    (ep / "metadata.json").write_text(json.dumps(meta, indent=1))
    return ep


SPARE_MODE = "--spare" in sys.argv


def make_video(kind, publish_at, date):
    sch = CFG["schedule"]
    if kind.startswith("short"):
        slot = sch["shorts"][int(kind[-1])]
        theme, playlist, fmt = slot["theme"], slot["playlist"], "short"
        spec = ("Write a YouTube Short narration of 115-130 words (about 45-55 seconds). "
                "Ask for nothing until the end. The second-to-last sentence is the ONLY call to action, at most 14 words: Like, subscribe, tap the bell, and ask your science question in the comments. "
                "The final sentence must flow grammatically straight back into the first sentence so the video loops seamlessly.")
        hint = '{"title", "script", "description_p1", "description_p2", "hashtags" (3 topic hashtags), "tags" (15 search tags), "thumb_words" (2-4 words)}'
    else:
        wd = datetime.fromisoformat(date).strftime("%a")
        L = sch["long"]["days"].get(wd) or next(iter(sch["long"]["days"].values()))
        theme, playlist, fmt = "any theme: the highest-demand topic in the list", "*", "long"
        spec = ("Write a long-form YouTube explainer narration of 1,350-1,550 words (8-10 minutes). Every ~200 words add a "
                "re-hook: a new twist, an unanswered question or a visual scale comparison. After the first re-hook add one short line asking viewers to like the video and subscribe, and end with a closing line asking them to like, subscribe and tap the bell icon so they never miss the next chapter of the story, then one more line inviting questions, such as: Ask your science question in the comments, tell us which topic you want next, and we will answer it. "
                "Also give 4-6 chapters: each has a short title and 'at' = the exact first 4-6 words of the sentence where it starts, copied verbatim "
                "from your script; the first chapter starts at the very first words.")
        hint = ('{"title", "script", "description_p1", "description_p2", "hashtags", "tags" (15), "thumb_words" (2-4 words), '
                '"chapters": [{"title", "at"}]}')
    news = headlines()
    options = topic_options(playlist, kind=kind)
    forced = planned_option(kind)
    if forced:
        options = [forced] + [o for o in options if o['topic'] != forced['topic']][:5]
    hint = hint[:-1] + ', "topic" (copy the chosen topic name exactly, or "news: <headline>")}'
    angle = ANGLES[(datetime.fromisoformat(date).toordinal() * 3 + sum(map(ord, kind))) % len(ANGLES)]
    vq = viewer_questions()
    prompt = (f"Slot theme: {theme}.\n{spec}\n{AUDIENCE}\nTODAY'S ANGLE (shape the whole script around it, even if the topic was used in another style before): {angle}\n"
              + (f"Real questions from our viewers: {json.dumps(vq)}. If one of them fits the slot theme and you can answer it with established science, you may build the video around it: "
                 "set topic to \"viewer: <the question in 8 words>\", put the facts you use in the script, say a viewer asked, and keep every statement true. Otherwise ignore them.\n" if vq else "")
              + "Build the whole video around ONE well-established core fact. Choose a topic from this vetted list. It is sorted by "
              "proven YouTube demand in the last 30 days, so prefer the first ones. Each has verified facts, its recent demand and the "
              f"title of the best-performing recent video: learn from that video's angle but never copy its title. {json.dumps(options)}\n"
              "Do not add speculative or exaggerated claims; every statement must be true. The title must describe exactly what the script covers.\n"
              f"Do not repeat or closely copy these recent titles: {json.dumps(recent_titles(120))}\n"
              + (f"Fresh science headlines you may use if one fits the theme (otherwise pick a strong evergreen topic): {json.dumps(news)}\n" if news else "")
              + "description_p1: 2-3 sentences, the first one a punchy hook in plain words, keyword-rich. "
              "description_p2: 2-3 sentences that add one more fact and invite viewers to subscribe to Cosmic Frontier Science.")
    if forced:
        prompt += (f"\nThis topic was already announced to viewers at the end of the previous video, so you MUST write about exactly this one: "
                   f"{forced['topic']} (copy the name exactly).\n")
    issues, base = [], prompt
    try:
        if os.environ.get("USE_SPARE") == "true":  # manual run: skip live writing and take the banked, hand-checked script
            raise SystemExit("USE_SPARE requested")
        hand = None if SPARE_MODE or fmt == "short" else take_spare(fmt, playlist, hand=True)
        if hand:  # hand-written, hand-checked scripts always go first: no free AI needed
            raise SystemExit("hand-written script available")
        for attempt in range(4):
            if fmt == "long":
                try:
                    data, prov = ask_long(STYLE, prompt, options, bool(forced))
                except Repeat as e:
                    issues = [f"REPEAT: {e}"]
                    prompt = base + f"\nYour last plan was rejected: {e}. Choose a DIFFERENT, unused topic from the list and a clearly different title."
                    continue
            else:
                data, prov = ask(STYLE, prompt, kind, hint, max_tokens=3000)
            dup = None if forced else repeats_earlier(data, fmt)
            issues = [f"REPEAT: {dup}. Choose a different topic from the list that has not been used"] if dup else fact_check(data["script"], kind, prov)
            for _ in range(3):  # correct the wrong sentences, then check the whole script again
                if not issues or dup or issues == ["no fact-checker available"] or not repair(data, issues, kind, options):
                    break
                issues = fact_check(data["script"], kind, prov)
            if not issues:
                break
            prompt = base + "\nYour last script was rejected: " + "; ".join(issues) + \
                (". Write a completely new script on a DIFFERENT, unused topic from the list. " if any(i.startswith("REPEAT") for i in issues) else ". Write a completely new script on a solid topic from the list, with only true statements.")
        if issues:
            raise SystemExit("Fact-check failed 4 times; nothing will be uploaded for this slot: " + "; ".join(issues))
    except (RuntimeError, SystemExit) as e:
        spare = None if SPARE_MODE else take_spare(fmt, playlist)
        if not spare:
            raise
        print(f"live generation failed ({str(e)[:200]}); using a banked, fact-checked spare script: {spare.get('topic')}", flush=True)
        data = spare
        if playlist == "*":
            playlist = spare.get("_playlist") or L["playlist"]
    if playlist == "*":
        playlist = next((o["theme"] for o in options if o["topic"] == data.get("topic")), None) or L["playlist"]
    if SPARE_MODE:  # bank it for emergencies instead of building a video
        SPARES.mkdir(exist_ok=True)
        f = SPARES / f"{fmt}-{date}-{slugify(data['title'])}.json"
        f.write_text(json.dumps(dict(data, _playlist=playlist, _kind=kind), indent=1))
        return f.name
    pool = "*" if fmt == "long" else playlist
    ensure_question_invite(data, fmt)
    add_next_teaser(data, kind, playlist, fmt, pool)
    slug = f"{date}-{slugify(data['title'])}"
    write_episode(slug, kind, data, publish_at, playlist, fmt)
    m = episode_dir(slug) / "metadata.json"
    meta = json.loads(m.read_text()); meta["topic"] = data.get("topic", ""); m.write_text(json.dumps(meta, indent=1))
    if data.get("_file"):  # a banked spare is used up only once its episode exists
        pathlib.Path(data["_file"]).unlink(missing_ok=True)
    return slug


def make_compilation(publish_at, date, parts):
    infos = []
    for s in parts:
        m = json.loads((EPISODES / s / "metadata.json").read_text())
        infos.append({"slug": s, "title": m["title"], "opening": (EPISODES / s / "script.txt").read_text()[:600]})
    hint = ('{"title", "hook" (85-100 words), "bridge1" (35-55 words), "bridge2" (35-55 words), "description_p1", '
            '"description_p2", "hashtags", "tags" (15), "thumb_words" (2-4 words)}')
    prompt = ("We are joining three of our explainers into one 20-25 minute documentary. Write ORIGINAL new narration:\n"
              "- hook: a brand-new opening (about 40 seconds) that sets up all three stories and makes viewers stay to the end;\n"
              "- bridge1: a fresh transition from part 1 into part 2; bridge2: from part 2 into part 3 (each 15-25 seconds);\n"
              "- a compilation title (formula rules apply) and description.\n\n" +
              "\n".join(f"PART {i + 1}: {x['title']}\nOpening: {x['opening']}" for i, x in enumerate(infos)))
    data, _ = chat_json(STYLE, prompt + "\n\nReturn JSON with exactly these keys: " + hint, max_tokens=3000)
    comp = f"{date}-{slugify(data['title'])}"
    for key in ("hook", "bridge1", "bridge2"):
        seg = {"title": f"{data['title']} ({key})", "script": data[key], "tags": [], "description_p1": "", "description_p2": ""}
        ep = write_episode(f"{comp}-{key}", "segment", seg, None, None, "long")
        m = json.loads((ep / "metadata.json").read_text())
        m["format"] = "segment"
        (ep / "metadata.json").write_text(json.dumps(m, indent=1))
    ep = episode_dir(comp)
    tags_line = "#space #science #physics #universe #documentary"
    desc = f"{data['description_p1'].strip()}\n\n{data['description_p2'].strip()}\n\nFootage: Pixabay and NASA (public domain).\n\n{tags_line}"
    meta = {"format": "compilation", "title": data["title"][:60], "description": desc, "tags": data.get("tags", [])[:15],
            "privacy": "private", "publishAt": publish_at, "playlist": CFG["schedule"]["compilation"]["playlist"],
            "slot": "compilation", "thumb_words": data.get("thumb_words", ""), "parts": parts, "generated_by": "llm-chain"}
    (ep / "metadata.json").write_text(json.dumps(meta, indent=1))
    return comp


if __name__ == "__main__":
    a = sys.argv[1:]
    kind = a[0]
    publish_at = a[a.index("--publish-at") + 1] if "--publish-at" in a else None
    date = a[a.index("--date") + 1] if "--date" in a else datetime.now(KSA).date().isoformat()
    if kind == "compilation":
        from compile_week import newest_longs
        print(make_compilation(publish_at, date, newest_longs()))
    else:
        print(make_video(kind, publish_at, date))
