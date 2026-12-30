"""YouTube Data API helper for Cosmic Frontier Science. Every action first checks the token's channel.

  python3 scripts/youtube.py whoami
  python3 scripts/youtube.py latest [--long]            newest uploads, or newest public long-form
  python3 scripts/youtube.py slot short 0|1|2            publishAt (UTC) for a Short slot (KSA times in config)
  python3 scripts/youtube.py slot long | compilation     publishAt for today's long-form / Sunday compilation
  python3 scripts/youtube.py playlists                   create any missing channel playlists, save their IDs
  python3 scripts/youtube.py upload <slug> <file.mp4>    upload + playlist + thumbnail + chapters (max 4 uploads/day)
  python3 scripts/youtube.py apply <slug> <videoId>      apply metadata.json to an existing video
  python3 scripts/youtube.py apply-pending               title videos Manzoor uploaded by hand (file name = slug)
  python3 scripts/youtube.py thumb <slug> <videoId>      set episodes/<slug>/thumbnail.jpg
  python3 scripts/youtube.py status <videoId>
"""
import os, json, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from common import CFG, EPISODES, ROOT, episode_dir

API = "https://www.googleapis.com/youtube/v3"
UPLOAD_API = "https://www.googleapis.com/upload/youtube/v3"
KSA = ZoneInfo(CFG["schedule"]["timezone"])
# Primary: this channel's own Google Cloud project (own upload quota). Fallback: the shared project's token.
TOKEN_FILES = [ROOT / CFG["oauth"]["token_path"], ROOT / "secrets" / "token_shared_project.json"]
_access = None


def _mask(*values):
    """In GitHub Actions, hide these values if they are ever printed (logs of a public repo are public)."""
    if os.environ.get("GITHUB_ACTIONS"):
        for v in values:
            if v and len(str(v)) > 5:
                print(f"::add-mask::{v}", flush=True)


# ---------- auth ----------
def access_token():
    global _access
    if _access:
        return _access
    errors = []
    for path in TOKEN_FILES:
        if not path.exists():
            continue
        tok = json.loads(path.read_text())
        _mask(tok.get("client_secret"), tok.get("refresh_token"))
        data = urllib.parse.urlencode({"client_id": tok["client_id"], "client_secret": tok["client_secret"],
                                       "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(tok["token_uri"], data=data), timeout=30) as r:
                _access = json.load(r)["access_token"]
            _mask(_access)
            if path != TOKEN_FILES[0]:
                print(f"WARNING: main token failed ({errors[-1] if errors else 'missing'}); using fallback {path.name}. "
                      "Ask Manzoor to redo the Google sign-in (scripts/oauth_setup.py).", file=sys.stderr)
            return _access
        except urllib.error.HTTPError as e:
            errors.append(f"{path.name}: {e.code} {e.read().decode()[:120]}")
    raise SystemExit("No working YouTube token: " + " | ".join(errors))


def call(method, path, params=None, body=None):
    url = f"{API}/{path}?" + urllib.parse.urlencode(params or {})
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {access_token()}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise SystemExit(f"YouTube API {e.code}: {e.read().decode()[:600]}")


def guard():
    """Refuse to do anything unless the token belongs to Cosmic Frontier Science."""
    items = call("GET", "channels", {"part": "id,snippet,contentDetails", "mine": "true"}).get("items", [])
    ch = next((c for c in items if c["id"] == CFG["channel_id"]), None)
    if not ch:
        raise SystemExit(f"STOP: token is not for {CFG['channel_id']} ({[c['id'] for c in items]})")
    return ch


# ---------- schedule ----------
def batch_slots(day=None):
    """Publish slots for one day's batch (KSA). Times before 10:00 (e.g. the 02:30 Short) fall the following night."""
    sch = CFG["schedule"]
    d = datetime.fromisoformat(day).date() if day else datetime.now(KSA).date()
    def at(hhmm):
        h, m = map(int, hhmm.split(":"))
        t = datetime(d.year, d.month, d.day, h, m, tzinfo=KSA)
        return t + timedelta(days=1) if h < 10 else t
    out = [(f"short {i}", s["theme"], s["playlist"], at(s["time"])) for i, s in enumerate(sch["shorts"])]
    wd = d.strftime("%a")
    if wd in sch["long"]["days"]:
        L = sch["long"]["days"][wd]
        out.append(("long", L["theme"], L["playlist"], at(sch["long"]["time"])))
    if wd == sch["compilation"]["day"]:
        out.append(("compilation", "20-25 min compilation of the week's 3 long-forms", sch["compilation"]["playlist"], at(sch["compilation"]["time"])))
    return d, out


def utc(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slot(kind, index=0, day=None):
    """publishAt (UTC ISO) for a slot of today's batch (or --date YYYY-MM-DD)."""
    name = f"short {int(index)}" if kind == "short" else kind
    _, slots = batch_slots(day)
    match = next((s for s in slots if s[0] == name), None)
    if not match:
        raise SystemExit(f"No '{name}' slot in this day's plan.")
    if match[3] < datetime.now(KSA) + timedelta(minutes=30):
        raise SystemExit(f"The {name} slot ({match[3]:%a %d %b %H:%M} KSA) has already passed or is too close.")
    return utc(match[3])


def lineup(day=None):
    """Which of the day's slots already have a video scheduled (from status.json publishAt)."""
    d, slots = batch_slots(day)
    taken = {}
    for st in EPISODES.glob("*/status.json"):
        s = json.loads(st.read_text())
        if s.get("publishAt") and s.get("state") in ("uploaded", "scheduled"):
            taken[s["publishAt"]] = st.parent.name
    print(f"Batch {d} ({d:%A}):")
    todo = 0
    for name, theme, pl, t in slots:
        who = taken.get(utc(t))
        todo += not who
        print(f"  {name:<12} {t:%a %H:%M} KSA  {theme:<55} [{pl}]  -> {'DONE: ' + who if who else 'TO MAKE'}")
    print(f"{todo} still to make.")


def uploads_today():
    today = datetime.now(KSA).date().isoformat()
    n = 0
    for st in EPISODES.glob("*/status.json"):
        s = json.loads(st.read_text())
        if s.get("via") == "api" and s.get("uploaded_at", "").startswith(today):
            n += 1
    return n


# ---------- channel data ----------
def iso_seconds(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    return (int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0)) if m else 0


def uploads(n=25):
    ch = guard()
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = call("GET", "playlistItems", {"part": "contentDetails", "playlistId": pl, "maxResults": n}).get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    if not ids:
        return []
    vids = call("GET", "videos", {"part": "snippet,status,contentDetails", "id": ",".join(ids)}).get("items", [])
    return [{"id": v["id"], "title": v["snippet"]["title"], "privacy": v["status"]["privacyStatus"],
             "seconds": iso_seconds(v["contentDetails"]["duration"]), "published": v["snippet"]["publishedAt"]} for v in vids]


def latest_long():
    return next((v for v in uploads(50) if v["seconds"] > 180 and v["privacy"] == "public"), None)


# ---------- playlists ----------
PLAYLIST_DESC = {
    "space": "Black holes, James Webb discoveries, cosmic scale and the strangest places in the universe.",
    "quantum": "Quantum paradoxes, time, relativity and the deep rules of the universe, explained simply.",
    "everyday": "The surprising physics and chemistry hiding in everyday life. What happens if...?",
    "docs": "Long-form science documentaries: 20+ minute deep dives into space, physics and the universe.",
}


def ensure_playlists():
    guard()
    cfg_path = ROOT / "config" / "channel.json"
    cfg = json.loads(cfg_path.read_text())
    existing = {}
    token = None
    while True:
        params = {"part": "snippet", "mine": "true", "maxResults": 50}
        if token:
            params["pageToken"] = token
        r = call("GET", "playlists", params)
        for p in r.get("items", []):
            existing[p["snippet"]["title"]] = p["id"]
        token = r.get("nextPageToken")
        if not token:
            break
    for key, pl in cfg["playlists"].items():
        pid = existing.get(pl["title"])
        if not pid:
            body = {"snippet": {"title": pl["title"], "description": PLAYLIST_DESC.get(key, ""), "defaultLanguage": "en"},
                    "status": {"privacyStatus": "public"}}
            pid = call("POST", "playlists", {"part": "snippet,status"}, body)["id"]
            print(f"created playlist '{pl['title']}' {pid}")
        pl["id"] = pid
    cfg_path.write_text(json.dumps(cfg, indent=2))
    CFG["playlists"] = cfg["playlists"]
    return cfg["playlists"]


def add_to_playlist(video_id, key):
    pl = CFG["playlists"].get(key, {})
    if not pl.get("id"):
        pl = ensure_playlists()[key]
    call("POST", "playlistItems", {"part": "snippet"},
         {"snippet": {"playlistId": pl["id"], "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
    return pl["title"]


# ---------- thumbnails & chapters ----------
def set_thumbnail(video_id, path):
    data = path.read_bytes()
    ctype = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    req = urllib.request.Request(f"{UPLOAD_API}/thumbnails/set?videoId={video_id}", data=data, method="POST",
                                 headers={"Authorization": f"Bearer {access_token()}", "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=120):
            return True
    except urllib.error.HTTPError as e:
        print(f"thumbnail not set ({e.code}): {e.read().decode()[:300]}  "
              "(custom thumbnails need a phone-verified channel)", file=sys.stderr)
        return False


def chapters_block(ep):
    f = ep / "chapters.json"
    if not f.exists():
        return ""
    ch = json.loads(f.read_text())
    if len(ch) < 3:
        return ""
    def stamp(s):
        s = int(s)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"
    return "\n\nChapters:\n" + "\n".join(f"{stamp(c['start'])} {c['title']}" for c in ch)


def full_video_link(meta):
    """A Short sends viewers to the newest long-form video on the same theme (else that theme's playlist)."""
    best = None
    for m in EPISODES.glob("*/metadata.json"):
        try:
            d = json.loads(m.read_text()); st = json.loads((m.parent / "status.json").read_text())
        except Exception:
            continue
        if d.get("format") == "long" and d.get("playlist") == meta.get("playlist") and st.get("video_id"):
            if (st.get("publishAt") or "") > (meta.get("publishAt") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")):
                continue  # long videos are built days ahead: never link one that is not public yet when this Short goes live
            if best is None or m.parent.name > best[0]:
                best = (m.parent.name, st["video_id"])
    if best:
        return f"https://youtu.be/{best[1]}"
    pid = CFG["playlists"].get(meta.get("playlist"), {}).get("id")
    return f"https://www.youtube.com/playlist?list={pid}" if pid else ""


def build_body(slug, meta):
    ep = episode_dir(slug)
    desc = meta["description"]
    if meta.get("format") == "short" and "Watch the full video" not in desc:
        link = full_video_link(meta)
        if link:
            desc = f"Watch the full video: {link}\n\n" + desc
    if "Chapters:" not in desc:
        block = chapters_block(ep)
        if block:  # chapters go after the two paragraphs, before the hashtags
            parts = desc.rsplit("\n\n", 1)
            desc = (parts[0] + block + "\n\n" + parts[1]) if len(parts) == 2 and parts[1].startswith("#") else desc + block
    desc = re.sub(r"#\s+(?=[A-Za-z0-9])", "#", desc)            # '# space' -> '#space' so hashtags are clickable
    desc = re.sub(r"playlist\s*\?\s*list\s*=\s*", "playlist?list=", desc)  # a playlist link must have no spaces
    snippet = {"title": meta["title"][:100], "description": desc[:5000], "tags": meta["tags"],
               "categoryId": "28", "defaultLanguage": "en", "defaultAudioLanguage": "en"}
    status = {"privacyStatus": meta.get("privacy", "private"), "selfDeclaredMadeForKids": False,
              "embeddable": True, "publicStatsViewable": True}
    if meta.get("publishAt"):
        status.update(privacyStatus="private", publishAt=meta["publishAt"])
    return snippet, status


def finish(slug, video_id, meta):
    """Playlist + thumbnail after an upload/apply."""
    ep = episode_dir(slug)
    notes = []
    if meta.get("playlist"):
        notes.append("playlist: " + add_to_playlist(video_id, meta["playlist"]))
    thumb = next((p for p in (ep / "thumbnail.jpg", ep / "thumbnail.png") if p.exists()), None)
    if thumb and meta.get("format") in ("long", "compilation"):
        notes.append("thumbnail: " + ("set" if set_thumbnail(video_id, thumb) else "FAILED"))
    return notes


# ---------- upload / apply ----------
def upload(slug, path):
    import os
    guard()
    cap = CFG["schedule"]["max_uploads_per_day"]
    if uploads_today() >= cap:
        ep = episode_dir(slug)
        (ep / "status.json").write_text(json.dumps({"state": "pending_retry", "reason": f"daily cap of {cap} uploads"}, indent=1))
        raise SystemExit(f"STOP: already {cap} uploads today (KSA); {slug} marked pending_retry.")
    meta = json.loads((episode_dir(slug) / "metadata.json").read_text())
    snippet, status = build_body(slug, meta)
    size = os.path.getsize(path)
    init = urllib.request.Request(
        f"{UPLOAD_API}/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps({"snippet": snippet, "status": status}).encode(), method="POST",
        headers={"Authorization": f"Bearer {access_token()}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    try:
        with urllib.request.urlopen(init, timeout=60) as r:
            location = r.headers["Location"]
        with open(path, "rb") as f:
            put = urllib.request.Request(location, data=f.read(), method="PUT", headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
        with urllib.request.urlopen(put, timeout=1800) as r:
            v = json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:600]
        state = "pending_retry" if e.code in (403, 429, 500, 503) else "failed"
        (episode_dir(slug) / "status.json").write_text(json.dumps({"state": state, "error": f"{e.code} {body[:200]}"}, indent=1))
        raise SystemExit(f"Upload failed {e.code}: {body}")
    got = v["status"]["privacyStatus"]
    locked = got != status["privacyStatus"]
    notes = [] if locked else finish(slug, v["id"], meta)
    (episode_dir(slug) / "status.json").write_text(json.dumps({
        "state": "uploaded", "video_id": v["id"], "via": "api", "privacy": got, "publishAt": status.get("publishAt"),
        "locked_private": locked, "uploaded_at": datetime.now(KSA).isoformat(timespec="seconds"), "notes": notes}, indent=1))
    print(f"Uploaded {v['id']} https://youtu.be/{v['id']} privacy={got}"
          + (f" publishAt={status['publishAt']}" if status.get("publishAt") else "") + (f" | {'; '.join(notes)}" if notes else "")
          + ("  (LOCKED PRIVATE: stop API uploads)" if locked else ""))
    return v


def apply(slug, video_id):
    guard()
    meta = json.loads((episode_dir(slug) / "metadata.json").read_text())
    if not call("GET", "videos", {"part": "id", "id": video_id}).get("items"):
        raise SystemExit(f"Video {video_id} not found on this channel")
    snippet, status = build_body(slug, meta)
    call("PUT", "videos", {"part": "snippet,status"}, {"id": video_id, "snippet": snippet, "status": status})
    notes = finish(slug, video_id, meta)
    st = episode_dir(slug) / "status.json"
    prev = json.loads(st.read_text()) if st.exists() else {}
    prev.update({"state": "uploaded", "video_id": video_id, "privacy": status["privacyStatus"],
                 "publishAt": status.get("publishAt"), "notes": notes})
    st.write_text(json.dumps(prev, indent=1))
    print(f"Updated {video_id}: '{snippet['title']}' -> {status['privacyStatus']}"
          + (f" at {status['publishAt']}" if status.get("publishAt") else "") + (f" | {'; '.join(notes)}" if notes else ""))


def apply_pending():
    pending = {}
    for st in EPISODES.glob("*/status.json"):
        s = json.loads(st.read_text())
        if s.get("state") == "pending_upload":
            pending[st.parent.name] = st
    if not pending:
        print("No pending manual uploads.")
        return
    for v in uploads(50):
        slug = v["title"].strip().removesuffix(".mp4")
        if slug in pending:
            apply(slug, v["id"])
            pending.pop(slug).write_text(json.dumps({"state": "uploaded", "video_id": v["id"], "via": "manual"}, indent=1))
    for slug in pending:
        print(f"Still waiting for the manual upload of {slug}.mp4")


if __name__ == "__main__":
    a = sys.argv[1:] or ["whoami"]
    cmd = a[0]
    if cmd == "whoami":
        ch = guard(); print(ch["id"], ch["snippet"]["title"])
    elif cmd == "latest":
        print(json.dumps(latest_long() if "--long" in a else uploads(10), indent=1))
    elif cmd == "slot":
        day = a[a.index("--date") + 1] if "--date" in a else None
        rest = [x for x in a[1:] if x != "--date" and x != day]
        print(slot(rest[0], rest[1] if len(rest) > 1 else 0, day))
    elif cmd == "lineup":
        lineup(a[a.index("--date") + 1] if "--date" in a else None)
    elif cmd == "playlists":
        for k, p in ensure_playlists().items():
            print(k, p["id"], p["title"])
    elif cmd == "upload":
        upload(a[1], a[2])
    elif cmd == "apply":
        apply(a[1], a[2])
    elif cmd == "apply-pending":
        apply_pending()
    elif cmd == "thumb":
        guard(); print("set" if set_thumbnail(a[2], next(p for p in (episode_dir(a[1]) / "thumbnail.jpg", episode_dir(a[1]) / "thumbnail.png") if p.exists())) else "failed")
    elif cmd == "unschedule":  # take a video off its publish schedule (stays private): youtube.py unschedule <video_id>
        guard()
        call("PUT", "videos", {"part": "status"}, {"id": a[1], "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                                                           "embeddable": True, "publicStatsViewable": True}})
        print(f"{a[1]} is private and no longer scheduled")
    elif cmd == "status":
        print(json.dumps(call("GET", "videos", {"part": "status,processingDetails,snippet", "id": a[1]}).get("items", []), indent=1))
    else:
        sys.exit(__doc__)
