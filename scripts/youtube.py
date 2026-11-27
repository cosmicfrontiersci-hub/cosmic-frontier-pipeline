"""YouTube Data API helper for Cosmic Frontier Science. Every call first checks the token's channel.

  python3 scripts/youtube.py whoami
  python3 scripts/youtube.py latest [--long]            -> newest uploads (any privacy), or newest long-form
  python3 scripts/youtube.py apply <slug> <videoId>     -> sets title/description/tags/language/category/kids flag/privacy from metadata.json
"""
import json, re, sys, urllib.error, urllib.parse, urllib.request
from common import CFG, ROOT, episode_dir

API = "https://www.googleapis.com/youtube/v3"
TOKEN = json.loads((ROOT / CFG["oauth"]["token_path"]).read_text())
_access = None


def access_token():
    global _access
    if not _access:
        data = urllib.parse.urlencode({"client_id": TOKEN["client_id"], "client_secret": TOKEN["client_secret"],
                                       "refresh_token": TOKEN["refresh_token"], "grant_type": "refresh_token"}).encode()
        with urllib.request.urlopen(urllib.request.Request(TOKEN["token_uri"], data=data), timeout=30) as r:
            _access = json.load(r)["access_token"]
    return _access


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
    if cmd == "whoami":
        ch = guard()
        print(ch["id"], ch["snippet"]["title"])
    elif cmd == "latest":
        print(json.dumps(latest_long() if "--long" in sys.argv else uploads(10), indent=1))
    elif cmd == "apply":
        apply(sys.argv[2], sys.argv[3])
