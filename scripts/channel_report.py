"""Channel analysis -> docs/channel-report.md   (python3 scripts/channel_report.py)
Per-video views/likes/comments from the Data API plus impressions, CTR, watch time and retention from the Analytics API,
traffic sources, and which high-demand topics already have a long-form video."""
import json, urllib.parse, urllib.request, urllib.error
from datetime import datetime, timedelta, timezone
from common import CFG, EPISODES, ROOT
import youtube as yt

AN = "https://youtubeanalytics.googleapis.com/v2/reports"


def analytics(params):
    url = AN + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {yt.access_token()}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": f"{e.code}: {e.read().decode()[:300]}"}


def rows(res):
    cols = [c["name"] for c in res.get("columnHeaders", [])]
    return [dict(zip(cols, r)) for r in res.get("rows", [])]


def main():
    ch = yt.guard()
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while len(ids) < 150:
        p = {"part": "contentDetails", "playlistId": pl, "maxResults": 50}
        if tok:
            p["pageToken"] = tok
        r = yt.call("GET", "playlistItems", p)
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        tok = r.get("nextPageToken")
        if not tok:
            break
    vids = []
    for i in range(0, len(ids), 50):
        vids += yt.call("GET", "videos", {"part": "snippet,statistics,status,contentDetails", "id": ",".join(ids[i:i + 50])}).get("items", [])
    stats = ch.get("statistics", {})
    start = (datetime.now(timezone.utc) - timedelta(days=60)).date().isoformat()
    end = datetime.now(timezone.utc).date().isoformat()
    base = {"ids": "channel==MINE", "startDate": start, "endDate": end}
    per = {}
    for metrics in ("views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained",
                    "videoThumbnailImpressions,videoThumbnailImpressionsClickRate"):
        res = analytics({**base, "metrics": metrics, "dimensions": "video", "sort": "-" + metrics.split(",")[0], "maxResults": 200})
        if "error" in res:
            per.setdefault("_errors", []).append(res["error"])
            continue
        for r in rows(res):
            per.setdefault(r["video"], {}).update(r)
    traffic = analytics({**base, "metrics": "views,estimatedMinutesWatched", "dimensions": "insightTrafficSourceType", "sort": "-views"})
    total = analytics({**base, "metrics": "views,estimatedMinutesWatched,subscribersGained,subscribersLost,videoThumbnailImpressions,videoThumbnailImpressionsClickRate"})
    ep = {}
    for st in EPISODES.glob("*/status.json"):
        s = json.loads(st.read_text())
        m = json.loads((st.parent / "metadata.json").read_text()) if (st.parent / "metadata.json").exists() else {}
        if s.get("video_id"):
            ep[s["video_id"]] = m
    out = [f"# Channel report ({end})", "",
           f"Subscribers {stats.get('subscriberCount')}, total views {stats.get('viewCount')}, videos {stats.get('videoCount')}. Analytics window: {start} to {end}.", ""]
    if "error" not in total:
        out += ["Channel totals in the window: " + json.dumps(rows(total)[0] if rows(total) else {}), ""]
    else:
        out += ["Channel totals error: " + total["error"], ""]
    out += ["## Videos", "", "| Video | Fmt | Privacy | Views | Likes | Impr. | CTR % | Avg view % | Avg sec | Subs |", "|---|---|---|---|---|---|---|---|---|---|"]
    for v in sorted(vids, key=lambda v: -int(v["statistics"].get("viewCount", 0))):
        a = per.get(v["id"], {})
        dur = yt.iso_seconds(v["contentDetails"]["duration"])
        fmt = "short" if dur <= 61 else "long"
        out.append(f"| {v['snippet']['title'][:48]} | {fmt} {dur}s | {v['status']['privacyStatus']} | {v['statistics'].get('viewCount', 0)} | {v['statistics'].get('likeCount', 0)} | "
                   f"{a.get('videoThumbnailImpressions', '-')} | {round(a['videoThumbnailImpressionsClickRate'], 2) if 'videoThumbnailImpressionsClickRate' in a else '-'} | "
                   f"{round(a['averageViewPercentage'], 1) if 'averageViewPercentage' in a else '-'} | {round(a['averageViewDuration']) if 'averageViewDuration' in a else '-'} | {a.get('subscribersGained', '-')} |")
    out += ["", "## Traffic sources (views)", ""]
    out += [f"- {r['insightTrafficSourceType']}: {r['views']}" for r in rows(traffic)] if "error" not in traffic else [traffic["error"]]
    if per.get("_errors"):
        out += ["", "Analytics errors: " + "; ".join(per["_errors"])]
    demand = json.loads((ROOT / "config" / "topic_demand.json").read_text())
    done = {m.get("topic") for m in ep.values() if m.get("format") == "long"}
    out += ["", f"## Most-searched topics (YouTube search, last {demand.get('days')} days, scanned {demand.get('scanned')})", "",
            "| Topic | Demand score | Top video views | Videos >100K | Long-form on this topic? |", "|---|---|---|---|---|"]
    for name, t in sorted(demand["topics"].items(), key=lambda kv: -kv[1]["score"])[:15]:
        out.append(f"| {name} | {t['score']} | {t['top_views']:,} | {t['over_100k']} | {'yes' if name in done else 'no'} |")
    (ROOT / "docs" / "channel-report.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
