"""YouTube Data API helper for Cosmic Frontier Science. Every call first checks the token's channel.

  python3 scripts/youtube.py whoami
  python3 scripts/youtube.py latest [--long]            -> newest uploads (any privacy), or newest long-form
  python3 scripts/youtube.py apply <slug> <videoId>     -> sets title/description/tags/language/category/kids flag/privacy from metadata.json
"""
import json, re, sys, urllib.error, urllib.parse, urllib.request
from common import CFG, ROOT, episode_dir

API = "https://www.googleapis.com/youtube/v3"
# Primary: this channel's own Google Cloud project (own upload quota). Fallback: the shared project's token.
TOKEN_FILES = [ROOT / CFG["oauth"]["token_path"], ROOT / "secrets" / "token_shared_project.json"]
_access = None


def access_token():
    global _access
    if _access:
        return _access
    errors = []
    for path in TOKEN_FILES:
        if not path.exists():
            continue
        tok = json.loads(path.read_text())
        data = urllib.parse.urlencode({"client_id": tok["client_id"], "client_secret": tok["client_secret"],
                                       "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(tok["token_uri"], data=data), timeout=30) as r:
                _access = json.load(r)["access_token"]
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
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"YouTube API {e.code}: {e.read().decode()[:600]}")


def guard():
    """Refuse to do anything unless the token belongs to Cosmic Frontier Science."""
    items = call("GET", "channels", {"part": "id,snippet,contentDetails", "mine": "true"}).get("items", [])
    ch = next((c for c in items if c["id"] == CFG["channel_id"]), None)
    if not ch:
        raise SystemExit(f"STOP: token is not for {CFG['channel_id']} ({[c['id'] for c in items]})")
    return ch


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


def apply(slug, video_id):
    guard()
    meta = json.loads((episode_dir(slug) / "metadata.json").read_text())
    v = call("GET", "videos", {"part": "snippet,status", "id": video_id}).get("items", [])
    if not v:
        raise SystemExit(f"Video {video_id} not found on this channel")
    snippet = {"title": meta["title"][:100], "description": meta["description"], "tags": meta["tags"],
               "categoryId": "28", "defaultLanguage": "en", "defaultAudioLanguage": "en"}
    status = {"privacyStatus": meta.get("privacy", CFG["upload"]["default_privacy"]), "selfDeclaredMadeForKids": False,
              "embeddable": True, "publicStatsViewable": True}
    if meta.get("publishAt"):
        status.update(privacyStatus="private", publishAt=meta["publishAt"])
    call("PUT", "videos", {"part": "snippet,status"}, {"id": video_id, "snippet": snippet, "status": status})
    print(f"Updated {video_id}: '{snippet['title']}' -> {status['privacyStatus']}{' at ' + meta['publishAt'] if meta.get('publishAt') else ''}")


def upload(slug, path):
    """Resumable API upload with the episode's metadata. Only works fully if the Google Cloud project passed
    YouTube's API audit; otherwise YouTube forces the video to private (we detect and report that)."""
    import os
    guard()
    meta = json.loads((episode_dir(slug) / "metadata.json").read_text())
    want = meta.get("privacy", CFG["upload"]["default_privacy"])
    status = {"privacyStatus": want, "selfDeclaredMadeForKids": False, "embeddable": True}
    if meta.get("publishAt"):
        status.update(privacyStatus="private", publishAt=meta["publishAt"])
    body = {"snippet": {"title": meta["title"][:100], "description": meta["description"], "tags": meta["tags"],
                        "categoryId": "28", "defaultLanguage": "en", "defaultAudioLanguage": "en"}, "status": status}
    size = os.path.getsize(path)
    init = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {access_token()}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
    with urllib.request.urlopen(init, timeout=60) as r:
        location = r.headers["Location"]
    with open(path, "rb") as f:
        put = urllib.request.Request(location, data=f.read(), method="PUT", headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
    try:
        with urllib.request.urlopen(put, timeout=900) as r:
            v = json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Upload failed {e.code}: {e.read().decode()[:600]}")
    got = v["status"]["privacyStatus"]
    locked = got != status["privacyStatus"]
    (episode_dir(slug) / "status.json").write_text(json.dumps({"state": "uploaded", "video_id": v["id"], "via": "api",
                                                                 "privacy": got, "locked_private": locked}, indent=1))
    print(f"Uploaded {v['id']} https://youtu.be/{v['id']} privacy={got}" + ("  (LOCKED PRIVATE: project not audited)" if locked else ""))
    return v


def slot(kind, index=0, date=None):
    """publishAt (UTC ISO) for a schedule slot in config.schedule (US Eastern). Uses the next future occurrence."""
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    sch = CFG["schedule"]
    tz = ZoneInfo(sch["timezone"])
    hhmm = {"short": sch["shorts_publish_times"][int(index)], "long": sch["long_publish_time"],
            "compilation": sch["compilation_publish_time"]}[kind]
    h, m = map(int, hhmm.split(":"))
    now = datetime.now(tz)
    day = datetime.fromisoformat(date).date() if date else now.date()
    when = datetime(day.year, day.month, day.day, h, m, tzinfo=tz)
    while when < now + timedelta(minutes=30):
        when += timedelta(days=1)
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def apply_pending():
    """Long-form/compilation files are dragged into Studio by hand; YouTube titles them with the file name (= slug).
    Find those uploads and apply each episode's metadata, then mark the episode uploaded."""
    from common import EPISODES
    pending = {}
    for st in EPISODES.glob("*/status.json"):
        s = json.loads(st.read_text())
        if s.get("state") == "pending_upload":
            pending[st.parent.name] = st
    if not pending:
        print("No pending uploads.")
        return
    for v in uploads(50):
        slug = v["title"].strip().removesuffix(".mp4")
        if slug in pending:
            apply(slug, v["id"])
            st = pending.pop(slug)
            st.write_text(json.dumps({"state": "uploaded", "video_id": v["id"]}, indent=1))
    for slug in pending:
        print(f"Still waiting for the manual upload of {slug}.mp4")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "whoami"
    if cmd == "apply-pending":
        apply_pending(); sys.exit()
    if cmd == "slot":   # slot short 0|1|2  /  slot long  /  slot compilation
        print(slot(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else 0)); sys.exit()
    if cmd == "upload":
        upload(sys.argv[2], sys.argv[3]); sys.exit()
    if cmd == "status":
        v = call("GET", "videos", {"part": "status,processingDetails,snippet", "id": sys.argv[2]})
        print(json.dumps(v.get("items", []), indent=1)); sys.exit()
    if cmd == "whoami":
        ch = guard()
        print(ch["id"], ch["snippet"]["title"])
    elif cmd == "latest":
        print(json.dumps(latest_long() if "--long" in sys.argv else uploads(10), indent=1))
    elif cmd == "apply":
        apply(sys.argv[2], sys.argv[3])
