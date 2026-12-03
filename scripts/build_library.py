"""Developer tool: write config/approved_media.json from stock clips that a person reviewed on a contact sheet.

The pipeline may use Pixabay stock footage ONLY if its id is in that file (plus NASA imagery). Each entry has keywords that say what the clip shows,
so the picker can match it to the narration. Re-run after adding reviewed clips:  python3 scripts/build_library.py
"""
import json, sys, time, urllib.parse
from common import ROOT
import fetch_media as fm



def main():
    stub = json.load(open("/tmp/approved_stub.json")) if len(sys.argv) < 2 else json.load(open(sys.argv[1]))
    out = []
    for e in stub:
        pid = e["id"].lstrip("px")
        url = "https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": fm.pixabay_key(), "id": pid})
        h = fm.http_json(url)["hits"][0]
        v = h["videos"]
        best = v.get("large") if v.get("large", {}).get("url") else v.get("medium")
        out.append({"src": "pixabay", "kind": "video", "id": e["id"], "page": h["pageURL"], "url": best["url"], "w": best["width"], "h": best["height"],
                    "dur": h["duration"], "thumb": best.get("thumbnail") or v["medium"].get("thumbnail"), "credit": h.get("user", ""),
                    "tags": sorted({t.strip().lower() for t in h.get("tags", "").split(",")}), "keys": e["keys"], "generic": e["generic"]})
        time.sleep(0.7)
    (ROOT / "config" / "approved_media.json").write_text(json.dumps(out, indent=1))
    print(len(out), "approved clips written to config/approved_media.json")


if __name__ == "__main__":
    main()
