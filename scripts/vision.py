"""Picture editor: a free vision model (Groq, Llama 4) looks at candidate pictures and rejects the ones that do not fit the narration.

  review(narration, topic, urls) -> list of acceptable candidate numbers (1-based), best first, or None when no vision model is available.
  python3 scripts/vision.py --selftest   known good and bad thumbnails, prints how the model judged them.
"""
import base64, io, json, os, re, sys, urllib.request
from PIL import Image, ImageDraw

MODELS = ["meta-llama/llama-4-scout-17b-16e-instruct", "meta-llama/llama-4-maverick-17b-128e-instruct"]
UA = {"User-Agent": "CosmicFrontierScience/1.0"}
_state = {"client": None, "model": "", "calls": 0, "dead": False}
MAX_CALLS = int(os.environ.get("VISION_MAX_CALLS", "400"))

RULES = ("You are the picture editor of an educational science YouTube channel. A narrator is saying the sentence below, and the picture "
         "shown with it must be a real, accurate illustration of what is being said (real astronomy photos, real science imagery, or the exact "
         "object named). ACCEPT only pictures that clearly relate to the narration. REJECT: people or faces, animals (unless the narration is about "
         "them), cities, buildings, religion or mythology, fantasy art, AI art, cartoons, icons, logos, readable text, screens, abstract neon or "
         "psychedelic patterns, plain colour frames, and anything unrelated to the narration.")


def _client():
    if _state["client"] or _state["dead"]:
        return _state["client"]
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        _state["dead"] = True
        return None
    try:
        from openai import OpenAI
        c = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=key, timeout=90, max_retries=1)
        offered = {m.id for m in c.models.list().data}
        _state["model"] = next((m for m in MODELS if m in offered), "")
        if not _state["model"]:
            print("[vision] no vision model offered on this key; skipping visual review", file=sys.stderr)
            _state["dead"] = True
            return None
        _state["client"] = c
        print(f"[vision] using {_state['model']}", file=sys.stderr)
    except Exception as e:
        print(f"[vision] unavailable: {str(e)[:120]}", file=sys.stderr)
        _state["dead"] = True
    return _state["client"]


def _sheet(urls, w=448, h=252):
    ims = []
    for u in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                ims.append(Image.open(io.BytesIO(r.read())).convert("RGB").resize((w, h)))
        except Exception:
            ims.append(Image.new("RGB", (w, h), "gray"))
    cols = 2
    rows = (len(ims) + 1) // 2
    sh = Image.new("RGB", (cols * w, rows * h), "black")
    d = ImageDraw.Draw(sh)
    for i, im in enumerate(ims):
        x, y = (i % cols) * w, (i // cols) * h
        sh.paste(im, (x, y))
        d.rectangle([x, y, x + 46, y + 40], fill="black")
        d.text((x + 8, y + 6), str(i + 1), fill="yellow", font_size=28) if hasattr(d, "textlength") else d.text((x + 8, y + 6), str(i + 1), fill="yellow")
    buf = io.BytesIO()
    sh.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


def review(narration, topic, urls):
    c = _client()
    if not c or _state["calls"] >= MAX_CALLS or not urls:
        return None
    _state["calls"] += 1
    try:
        r = c.chat.completions.create(
            model=_state["model"], temperature=0, max_tokens=200,
            messages=[{"role": "user", "content": [
                {"type": "text", "text": f"{RULES}\n\nVideo topic: {topic}\nNarration: {narration}\n\nThe image is a grid of {len(urls)} numbered candidate "
                 'pictures. Reply with JSON only: {"ok": [numbers that are acceptable, best first], "why_not": "<one short phrase>"}'},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + _sheet(urls)}}]}])
        text = r.choices[0].message.content or ""
        m = re.search(r"\{.*\}", text, re.S)
        ok = json.loads(m.group(0)).get("ok", []) if m else []
        return [int(x) for x in ok if str(x).isdigit() and 1 <= int(x) <= len(urls)]
    except Exception as e:
        print(f"[vision] review failed: {str(e)[:140]}", file=sys.stderr)
        if "429" in str(e) or "rate" in str(e).lower():
            _state["dead"] = True  # out of budget: continue without visual review
        return None


if __name__ == "__main__" and "--selftest" in sys.argv:
    s = json.load(open(os.path.join(os.path.dirname(__file__), "vision_samples.json")))
    narr = "A galaxy holds hundreds of billions of stars, and the universe holds hundreds of billions of galaxies."
    for label in ("bad", "good"):
        for k in range(0, len(s[label]), 4):
            urls = s[label][k:k + 4]
            print(label, "candidates", k + 1, "-", k + len(urls), "-> accepted:", review(narr, "How big is the universe", urls))
