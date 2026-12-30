"""One publishing slot, end to end, with no human or Claude in the loop (used by GitHub Actions).

  python3 scripts/run_slot.py short0|short1|short2|long|compilation [--dry-run] [--no-push]

1. channel guard, work out the publish time (next occurrence of the slot's KSA time), skip if already filled
2. script via the free LLM chain (generate_script.py) with an automatic fact-check
3. voice (Edge-TTS Andrew) -> rule-based footage -> render (Remotion for Shorts; FFmpeg fast renderer for long-form by default)
4. thumbnail (long-form, compilation) -> upload as Scheduled + playlist + chapters -> commit the recipe back to the repo
"""
import json, os, subprocess, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from common import CFG, EPISODES, ROOT

KSA = ZoneInfo("Asia/Riyadh")
S = ROOT / "scripts"
LONG_RENDERER = os.environ.get("LONG_RENDERER", "fast")  # fast | remotion


def sh(*cmd, cwd=S, capture=False):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, check=True, text=True, stdout=subprocess.PIPE if capture else None)
    return r.stdout.strip() if capture else None


def py(*args, capture=False):
    return sh(sys.executable, *args, capture=capture)


def generate(*args):
    """Script generation with up to 4 attempts. Short waits: every waiting minute is a billed GitHub minute."""
    import time
    for attempt, wait in enumerate((45, 90, 180, 0), 1):
        try:
            return py("generate_script.py", *args, capture=True).splitlines()[-1]
        except subprocess.CalledProcessError:
            if not wait:
                raise
            print(f"script generation failed (attempt {attempt}/4); retrying in {wait} s", flush=True)
            time.sleep(wait)


def slot_time(kind):
    sch = CFG["schedule"]
    hhmm = {"short0": sch["shorts"][0]["time"], "short1": sch["shorts"][1]["time"], "short2": sch["shorts"][2]["time"],
            "long": sch["long"]["time"], "compilation": sch["compilation"]["time"]}[kind]
    h, m = map(int, hhmm.split(":"))
    now = datetime.now(KSA)
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    while t < now + timedelta(minutes=20):
        t += timedelta(days=1)
    return t


def already_filled(publish_at):
    for st in EPISODES.glob("*/status.json"):
        s = json.loads(st.read_text())
        if s.get("publishAt") == publish_at and s.get("state") == "uploaded":
            return st.parent.name
    return None


def taken_on_youtube(publish_at):
    """True if the channel already has a video scheduled for this exact time (so a rescue run never duplicates)."""
    from youtube import call
    from common import CFG
    cid = CFG["channel_id"] if "channel_id" in CFG else CFG.get("channel", {}).get("id", "")
    ups = "UU" + cid[2:]
    ids = [i["contentDetails"]["videoId"] for i in call("GET", "playlistItems", {"part": "contentDetails", "playlistId": ups, "maxResults": 25}).get("items", [])]
    for v in call("GET", "videos", {"part": "status", "id": ",".join(ids)}).get("items", []) if ids else []:
        if v["status"].get("publishAt", "").replace(".000Z", "Z") == publish_at:
            return v["id"]
    return None


LONG_AHEAD = 2  # long videos are built two days early, so a failed build still leaves time for several more tries


def utc_iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_filled(publish_at):
    """Repo recipe first, then YouTube itself; a failing check never blocks a slot."""
    who = already_filled(publish_at)
    if who:
        return who
    try:
        return taken_on_youtube(publish_at)
    except Exception as e:
        print(f"(YouTube slot check skipped: {e})", flush=True)
        return None


def long_done_today():
    """One long upload a day: the other uploads of the daily limit of 4 belong to the Shorts."""
    today = datetime.now(KSA).date().isoformat()
    for st in EPISODES.glob("*/status.json"):
        s, m = json.loads(st.read_text()), st.parent / "metadata.json"
        if str(s.get("uploaded_at", "")).startswith(today) and m.exists() and json.loads(m.read_text()).get("format") == "long":
            return st.parent.name
    return None


def first_open_long():
    """The earliest long slot without a video, from the next one up to LONG_AHEAD days later (the last one if all are filled)."""
    t = slot_time("long")
    if t - datetime.now(KSA) < timedelta(minutes=60):  # too close to build in time
        t += timedelta(days=1)
    last = datetime.now(KSA).date() + timedelta(days=LONG_AHEAD)
    while t.date() < last and is_filled(utc_iso(t)):
        t += timedelta(days=1)
    return t


def render(slug, fmt):
    py("prep.py", slug, "short" if fmt == "short" else "long")
    if fmt == "short" or LONG_RENDERER == "remotion":
        sh("npx", "remotion", "render", "src/index.ts", "Episode", f"../episodes/{slug}/render_video.mp4",
           "--props=public/ep/props.json", f"--browser-executable={os.environ.get('CHROME_PATH', '/usr/bin/google-chrome')}",
           f"--concurrency={os.environ.get('RENDER_CONCURRENCY', '2')}", "--muted", "--codec=h264", "--crf=18",
           "--x264-preset=veryfast", "--log=error", cwd=ROOT / "remotion")
    else:
        py("render_fast.py", slug)
    py("finalize.py", slug)


def build(slug, fmt):
    py("tts.py", slug)
    py("fetch_media.py", "auto", slug, fmt)
    py("fetch_media.py", "download", slug)
    render(slug, fmt)


def thumb(slug, image=None):
    meta = json.loads((EPISODES / slug / "metadata.json").read_text())
    words = (meta.get("thumb_words") or " ".join(meta["title"].split()[:3])).replace("?", "").split()[:4]
    if len(words) < 2:
        words = meta["title"].split()[:3]
    args = ["thumbnail.py", slug, " ".join(words[:3])]  # hero picture: an animated-scene frame that shows the topic
    try:
        py(*args)
    except subprocess.CalledProcessError:
        print("thumbnail failed; continuing without it", flush=True)


def push(paths, message):
    sh("git", "add", *paths, cwd=ROOT)
    subprocess.run(["git", "add", "-A", "config"], cwd=ROOT)  # also stages a used-up spare script (deleted) and next_up.json
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return
    sh("git", "commit", "-m", message, cwd=ROOT)
    for _ in range(4):
        if subprocess.run(["git", "pull", "--rebase", "--autostash", "-X", "theirs"], cwd=ROOT).returncode == 0 and \
           subprocess.run(["git", "push"], cwd=ROOT).returncode == 0:
            return
    print("WARNING: could not push the recipe", flush=True)


def recipe_paths(slug):
    ep = EPISODES / slug
    return [str(p) for n in ("script.txt", "shots.json", "metadata.json", "words.json", "candidates.json", "media.json", "status.json", "chapters.json", "parts.json")
            for p in [ep / n] if p.exists()]


def main(kind, dry=False, do_push=True, check_only=False):
    py("youtube.py", "whoami")
    when = slot_time(kind)
    if kind == "long" and not os.environ.get("PUBLISH_AT"):
        when = first_open_long()
    if os.environ.get("PUBLISH_AT"):  # manual run for an extra/late slot, e.g. 2026-12-04T21:00:00Z
        when = datetime.fromisoformat(os.environ["PUBLISH_AT"].replace("Z", "+00:00")).astimezone(KSA)
    publish_at = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"slot {kind} -> {when:%a %d %b %H:%M} KSA ({publish_at})", flush=True)
    filled = already_filled(publish_at)
    if not filled and not dry:
        try:
            filled = taken_on_youtube(publish_at)
        except Exception as e:  # never block a slot because the check itself failed
            print(f"(YouTube slot check skipped: {e})", flush=True)
    if not filled and not dry and kind == "long" and not os.environ.get("PUBLISH_AT") and when - datetime.now(KSA) > timedelta(hours=26):
        filled = long_done_today()  # a slot more than a day away waits for tomorrow's build
    if check_only:  # cheap pre-check used by the workflow: exit 10 = slot already filled, anything else = build it
        print(f"CHECK: slot filled by {filled}" if filled else "CHECK: slot is empty")
        sys.exit(10 if filled else 0)
    if filled and not dry:
        print(f"Slot already filled by {filled}; nothing to do.")
        return
    if filled:
        print(f"Slot is filled by {filled}, but this is a dry run, so building a test video anyway.")
    date = (when - timedelta(days=1) if when.hour < 10 else when).date().isoformat()  # 02:30 belongs to the previous day's batch

    if kind == "compilation":
        longs = [d for d in EPISODES.iterdir() if (d / "metadata.json").exists()
                 and json.loads((d / "metadata.json").read_text()).get("format") == "long"]
        if len(longs) < 3:
            print(f"Only {len(longs)} long-form episodes so far; the compilation starts once there are 3. Skipping.")
            return
        comp = generate("compilation", "--publish-at", publish_at, "--date", date)
        for k in ("hook", "bridge1", "bridge2"):
            build(f"{comp}-{k}", "long")
        py("compile_week.py", comp, *json.loads((EPISODES / comp / "metadata.json").read_text())["parts"])
        thumb(comp)
        slug, segs = comp, [f"{comp}-{k}" for k in ("hook", "bridge1", "bridge2")]
    else:
        slug = generate(kind, "--publish-at", publish_at, "--date", date)
        fmt = "short" if kind.startswith("short") else "long"
        build(slug, fmt)
        if fmt == "long":
            thumb(slug)
        segs = []

    if dry:
        print(f"DRY RUN: built episodes/{slug}/final.mp4, not uploading.")
        return
    py("youtube.py", "upload", slug, f"../episodes/{slug}/final.mp4")
    if do_push:
        paths = recipe_paths(slug) + [p for s in segs for p in recipe_paths(s)] + [str(ROOT / "config" / "next_up.json")] * (ROOT / "config" / "next_up.json").exists()
        push(paths, f"Episode {slug} ({kind}) scheduled {publish_at}")


if __name__ == "__main__":
    a = sys.argv[1:]
    main(a[0], dry="--dry-run" in a, do_push="--no-push" not in a, check_only="--check-only" in a)
