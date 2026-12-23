#!/usr/bin/env python3
"""Reply to viewer comments on Cosmic Frontier Science: scientific, accurate, and written like a person.

Runs on GitHub Actions (workflow replies.yml), uses only the free LLM chain, costs no Claude quota.

  python3 scripts/reply_comments.py            # find new comments, write replies, post them
  python3 scripts/reply_comments.py --dry-run  # same, but print the replies and post nothing
  options: --max N (replies per run, default 8)  --days N (look back, default 10)

Safety rules
  * Never replies twice: every answered comment id is stored in config/replies_log.json, and a comment that already has
    a reply from the channel is skipped.
  * Skips spam, links, ads, abuse and emoji-only comments. Never replies to the channel's own comments.
  * Waits 20+ minutes after a comment appears and 25-75 s between posts, so it does not look automatic.
  * Factual answers are verified by a second, independent LLM provider before they are posted; if no second
    provider is available only non-factual replies (thanks, praise) go out.
  * Hard cap of DAILY_MAX replies per YouTube quota day (comments.insert costs 50 units each).
"""
import json, random, re, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import youtube as yt
import llm
from common import CFG, ROOT

LOG = ROOT / "config" / "replies_log.json"
DAILY_MAX = 25            # 25 x 50 = 1,250 units/day; uploads use up to 6,400 of the 10,000
PT = ZoneInfo("America/Los_Angeles")   # YouTube's quota day runs on Pacific time
MIN_AGE = timedelta(minutes=20)
MAX_TRIES = 3

SPAM = re.compile(r"https?://|www\.|\.com\b|t\.me/|wa\.me|whatsapp|telegram|sub4sub|sub for sub|check (out )?my (channel|video)|"
                  r"subscribe to my|follow me|dm me|crypto|bitcoin|forex|giveaway|promo ?sm|earn \$|investment", re.I)
ABUSE = re.compile(r"\b(fuck|shit|bitch|asshole|cunt|dick|retard|nigg|faggot|kill yourself|kys)\w*", re.I)
ROBOTIC = re.compile(r"thank you for (your|the) (comment|feedback|support|kind)|great question|good question|excellent question|as an ai|"
                     r"i appreciate (your|the)|happy to help|feel free to|hope this helps|let me know if|stay curious|keep exploring|"
                     r"fun fact|absolutely|totally agree|so true|don'?t forget to|dive (deeper )?into|fascinating (question|topic)|valid point|absolutely!|certainly!", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


# ---------- state ----------
def load_log():
    if LOG.exists():
        return json.loads(LOG.read_text())
    return {"replied": {}, "tries": {}, "openings": []}


def save_log(log):
    LOG.parent.mkdir(exist_ok=True)
    log["openings"] = log["openings"][-30:]
    LOG.write_text(json.dumps(log, indent=1, ensure_ascii=False))


def sent_today(log):
    today = datetime.now(PT).date()
    return sum(1 for r in log["replied"].values()
               if datetime.fromisoformat(r["at"]).astimezone(PT).date() == today)


# ---------- fetching ----------
def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def fetch_threads(days):
    """Recent top-level comments on the channel's videos that nobody on the channel has answered."""
    cid = CFG["channel_id"]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    out, token = [], None
    for _ in range(3):  # up to 300 newest threads, 1 unit each
        params = {"part": "snippet,replies", "allThreadsRelatedToChannelId": cid, "order": "time", "maxResults": 100,
                  "textFormat": "plainText"}
        if token:
            params["pageToken"] = token
        res = yt.call("GET", "commentThreads", params)
        for t in res.get("items", []):
            top = t["snippet"]["topLevelComment"]
            sn = top["snippet"]
            when = parse_time(sn["publishedAt"])
            if when < since:
                return out
            mine = any((r["snippet"].get("authorChannelId") or {}).get("value") == cid
                       for r in t.get("replies", {}).get("comments", []))
            author = (sn.get("authorChannelId") or {}).get("value")
            if mine or author == cid:
                continue
            out.append({"id": top["id"], "video": sn["videoId"], "author": sn["authorDisplayName"],
                        "text": sn["textDisplay"].strip(), "when": when, "likes": sn.get("likeCount", 0)})
        token = res.get("nextPageToken")
        if not token:
            break
    return out


def video_info(ids):
    info = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        for v in yt.call("GET", "videos", {"part": "snippet", "id": ",".join(ids[i:i + 50])}).get("items", []):
            info[v["id"]] = {"title": v["snippet"]["title"], "about": v["snippet"]["description"][:900]}
    return info


# ---------- selection ----------
def first_name(author):
    a = author.lstrip("@")
    if re.fullmatch(r"[A-Za-z][a-z]{2,}( [A-Za-z][a-z]+)*", a):  # a real-looking name, not a handle like xX_gamer99
        return a.split()[0]
    return ""


def worth_replying(c):
    t = c["text"]
    words = re.findall(r"[A-Za-zÀ-ɏ؀-ۿ]{2,}", t)
    if SPAM.search(t) or ABUSE.search(t) or not words:
        return False
    if len(words) < 2 and "?" not in t:
        return False
    return True


def priority(c):
    t = c["text"]
    score = 0
    if "?" in t:
        score += 5
    if re.search(r"\b(wrong|actually|incorrect|mistake|not true|but |however|disagree)\b", t, re.I):
        score += 3
    score += min(len(t) / 120, 2) + min(c["likes"], 3)
    return score


# ---------- writing ----------
WRITER = """You write replies to YouTube comments for Cosmic Frontier Science, a space and physics channel. You are the person
behind the channel: curious, warm, and exact. You reply the way a thoughtful science communicator replies to a friend.

HOW A GOOD REPLY SOUNDS
- One to three short sentences, usually under 230 characters. Plain, conversational American English with contractions.
- Answer THIS person. Pick up one concrete detail from their comment so it is obvious you read it.
- Question: give the real answer in plain words. Use a small everyday comparison if it helps. If the science is unsettled or
  you are not certain, say what is known and what is not. Never invent numbers, studies, names or dates.
- They correct us: if they are right, say so and name what they got right. If they are wrong, explain the accurate fact kindly,
  with no defensiveness and no lecture.
- Praise or thanks: answer warmly in your own words and add one small, true detail or thought about the topic. No gushing.
- Pseudoscience or a strong opinion: stay calm and curious, say what the evidence shows, never mock.
- Faith, awe or wonder ("God is amazing", "the universe is incredible"): respond to the feeling with one warm, respectful
  sentence. Never argue, never correct, and never turn it into a science lecture nobody asked for.
- Do not explain science the person did not ask about. A comment that asks nothing gets a short, human reaction.
- You may use the person's first name when one is given, but only now and then.

NEVER
- Open with "Thanks for", "Great question", "Good point" or any stock phrase. Vary how each reply starts.
- Say: thank you for your comment, I appreciate, hope this helps, feel free, let me know, stay curious, keep exploring.
- Use hashtags, links, @mentions, sign-offs, bullet points or em dashes. An emoji only if they used one, and only one.
- Claim personal experiences (no "I watched this last night"), or promise a specific future video.
- Reply to spam, ads, hate, or comments with nothing to answer: set "skip" to true.

EXAMPLES OF THE RIGHT TONE (do not copy the wording)
  comment "God is an amazing God, Creator" -> "It really is humbling to look up at all of that. Glad the video stirred it."
  comment "Does the Sun ever run out of fuel?" -> "It does, just not soon. It has burned hydrogen for about 4.6 billion years and has roughly 5 billion to go, then it swells into a red giant."
  comment "wait, isn't the universe 13.8 billion years old? how is it 93 billion wide?" -> "Both are true. Space kept stretching while the light was traveling, so the edge we can see is now about 46 billion light-years away in every direction."
  comment "this was so cool" -> "Glad it landed! The ice one is next-level weird if you like this kind of thing."

Answer in the commenter's language only if you write it fluently; otherwise answer in English.
Return ONE JSON object: {"replies":[{"id":"<comment id>","skip":false,"kind":"question|correction|praise|opinion|other",
"factual":true,"reply":"<text>"}]}. "factual" is true when the reply states any scientific fact or answer."""

CHECKER = """You are a strict science editor reviewing replies a science YouTube channel is about to post under viewer comments.
For each item decide if the reply is scientifically correct, consistent with the video, free of invented numbers or claims,
and polite. Also flag replies that sound robotic, salesy or generic. Return ONE JSON object:
{"checks":[{"id":"<comment id>","ok":true,"problem":"<empty if ok>"}]}. Be strict: when a claim is doubtful, ok is false."""


def write_replies(batch, info, recent):
    items = []
    for c in batch:
        v = info.get(c["video"], {})
        items.append({"id": c["id"], "first_name": first_name(c["author"]), "comment": c["text"][:700],
                      "video_title": v.get("title", ""), "video_description": v.get("about", "")})
    user = ("Recent reply openings already used (do not start the same way): " + json.dumps(recent[-12:]) +
            "\n\nComments to answer:\n" + json.dumps(items, ensure_ascii=False))
    out, who = llm.chat_json(WRITER, user, max_tokens=3000, temperature=0.8)
    return out.get("replies", []), who


def check_replies(drafts, by_id, info, writer):
    """Independent verification of the factual replies by a different provider."""
    items = [{"id": d["id"], "video_title": info.get(by_id[d["id"]]["video"], {}).get("title", ""),
              "comment": by_id[d["id"]]["text"][:500], "reply": d["reply"]} for d in drafts]
    if not items:
        return {}
    others = tuple(p["name"] for p in llm.PROVIDERS if p["name"] == writer)
    try:
        out, who = llm.chat_json(CHECKER, json.dumps(items, ensure_ascii=False), max_tokens=2000, temperature=0, skip=others)
    except RuntimeError as e:
        print(f"  no independent checker available: {str(e)[:120]}")
        return None
    print(f"  checked by {who}")
    return {c["id"]: c for c in out.get("checks", [])}


def clean(reply, comment):
    r = re.sub(r"\s*[—–]\s*", ", ", reply.strip().strip('"'))
    r = re.sub(r"\s+", " ", r)
    if not EMOJI.search(comment):
        r = EMOJI.sub("", r).strip()
    return r


def problem(reply, comment, log):
    if not 12 <= len(reply) <= 400:
        return "length"
    if re.search(r"https?://|www\.|#\w|@\w", reply):
        return "link/tag"
    if ROBOTIC.search(reply):
        return "robotic phrase"
    if "?" not in comment and len(reply) > 190:
        return "too long for a comment that asked nothing"
    if len(EMOJI.findall(reply)) > 1:
        return "emoji"
    opening = " ".join(reply.lower().split()[:2])
    if opening in log["openings"][-25:]:
        return "same opening as a recent reply"
    return ""


# ---------- main ----------
REQ = ROOT / "config" / "viewer_requests.json"


def save_requests(threads):
    """Keep viewers' science questions / topic wishes (text only, no names) so new videos can answer them."""
    try:
        have = json.loads(REQ.read_text()) if REQ.exists() else []
        seen = {r["id"] for r in have}
        for c in threads:
            t = " ".join(c["text"].split())
            if c["id"] in seen or "?" not in t or len(t.split()) < 5 or len(t) > 220 or SPAM.search(t) or ABUSE.search(t) or "http" in t:
                continue
            have.append({"id": c["id"], "q": t[:200]})
        REQ.write_text(json.dumps(have[-40:], indent=1, ensure_ascii=False))
    except Exception as e:
        print(f"(could not save viewer questions: {str(e)[:100]})")


def main():
    dry = "--dry-run" in sys.argv
    arg = lambda k, d: int(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else d
    run_max, days = arg("--max", 8), arg("--days", 10)

    yt.guard()  # refuses to continue unless the token belongs to Cosmic Frontier Science
    log = load_log()
    room = DAILY_MAX - sent_today(log)
    if room <= 0:
        print(f"Daily cap of {DAILY_MAX} replies reached; nothing to do.")
        return
    now = datetime.now(timezone.utc)
    threads = fetch_threads(days)
    todo = [c for c in threads if c["id"] not in log["replied"] and now - c["when"] >= MIN_AGE
            and log["tries"].get(c["id"], 0) < MAX_TRIES and worth_replying(c)]
    save_requests(threads)
    print(f"{len(threads)} unanswered comments, {len(todo)} worth a reply; room for {room} today.")
    if not todo:
        return
    batch = sorted(todo, key=priority, reverse=True)[:min(run_max, room)]
    by_id = {c["id"]: c for c in batch}
    info = video_info({c["video"] for c in batch})
    for c in batch:
        log["tries"][c["id"]] = log["tries"].get(c["id"], 0) + 1

    try:
        drafts, writer = write_replies(batch, info, log["openings"])
    except RuntimeError as e:
        print(f"Could not write replies this run (will retry next run): {str(e)[:300]}")
        save_log(log) if not dry else None
        return

    ready = []
    for d in drafts:
        c = by_id.get(str(d.get("id")))
        if not c or d.get("skip") or not d.get("reply"):
            if c:
                print(f"  skip  {c['text'][:60]!r}")
                log["tries"][c["id"]] = MAX_TRIES  # the writer judged it not worth answering
            continue
        d["id"], d["reply"] = c["id"], clean(str(d["reply"]), c["text"])
        why = problem(d["reply"], c["text"], log)
        if why:
            print(f"  drop  ({why}) {d['reply'][:70]!r}")
            continue
        ready.append(d)

    factual = [d for d in ready if d.get("factual", True)]
    verdict = check_replies(factual, by_id, info, writer)
    final = []
    for d in ready:
        if d in factual:
            if verdict is None:
                print(f"  hold  (no second provider to verify) {d['reply'][:70]!r}")
                continue
            v = verdict.get(d["id"])
            if not v or not v.get("ok"):
                print(f"  reject {d['reply'][:70]!r}: {(v or {}).get('problem', 'not checked')}")
                continue
        final.append(d)

    print(f"{len(final)} replies ready ({'dry run, nothing posted' if dry else 'posting'}).")
    for n, d in enumerate(final):
        c = by_id[d["id"]]
        print(f"\n  [{info.get(c['video'], {}).get('title', c['video'])[:50]}] {c['author']}: {c['text'][:140]!r}\n  -> {d['reply']}")
        if dry:
            continue
        try:
            yt.call("POST", "comments", {"part": "snippet"}, {"snippet": {"parentId": c["id"], "textOriginal": d["reply"]}})
        except SystemExit as e:
            msg = str(e)
            print(f"  FAILED: {msg[:200]}")
            if "quota" in msg.lower() or "rateLimit" in msg:
                break
            continue
        log["replied"][c["id"]] = {"at": datetime.now(timezone.utc).isoformat(), "video": c["video"]}
        log["openings"].append(" ".join(d["reply"].lower().split()[:2]))
        save_log(log)
        if n < len(final) - 1:
            time.sleep(random.uniform(25, 75))
    if not dry:
        save_log(log)


if __name__ == "__main__":
    main()
