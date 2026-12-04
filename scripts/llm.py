"""Free 3-tier LLM fallback chain (OpenAI-compatible SDK).

  1. Groq            https://api.groq.com/openai/v1      GROQ_API_KEY        llama-3.3-70b-versatile whenever the key offers it, else openai/gpt-oss-120b
                     (checked once per run against Groq's model list; GROQ_MODEL forces one). At least 3 s between Groq calls.
  2. OpenRouter      https://openrouter.ai/api/v1        OPENROUTER_API_KEY  openrouter/free
  3. GitHub Models   https://models.github.ai/inference  GITHUB_TOKEN        openai/gpt-4o-mini   (workflow needs `permissions: models: read`;
                     sent with GitHub's API headers: Accept application/vnd.github+json, X-GitHub-Api-Version 2022-11-28)

chat_json(system, user) returns parsed JSON from the first provider that answers with valid JSON.
"""
import json, os, re, sys, time
from openai import OpenAI

PROVIDERS = [
    {"name": "groq", "base_url": "https://api.groq.com/openai/v1", "key": "GROQ_API_KEY",
     "model": os.environ.get("GROQ_MODEL", ""), "prefer": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"],
     "json_mode": True, "gap": 3.0},
    {"name": "groq-20b", "base_url": "https://api.groq.com/openai/v1", "key": "GROQ_API_KEY",
     "model": "openai/gpt-oss-20b", "prefer": ["openai/gpt-oss-20b"], "json_mode": False, "gap": 3.0},
    {"name": "groq-safeguard", "base_url": "https://api.groq.com/openai/v1", "key": "GROQ_API_KEY",
     "model": "openai/gpt-oss-safeguard-20b", "prefer": ["openai/gpt-oss-safeguard-20b"], "json_mode": False, "gap": 3.0},
    {"name": "openrouter", "base_url": "https://openrouter.ai/api/v1", "key": "OPENROUTER_API_KEY",
     "model": os.environ.get("OPENROUTER_MODEL", "openrouter/free"), "json_mode": False},
    {"name": "github-models", "base_url": "https://models.github.ai/inference", "key": "GITHUB_TOKEN",
     "model": os.environ.get("GITHUB_MODELS_MODEL", "openai/gpt-4o-mini"), "json_mode": True,
     "headers": {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}},
]


def _parse(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


_last_call = {}


def _model(p, client):
    """Groq: the first preferred model the key actually offers (looked up once per run)."""
    if not p["model"]:
        try:
            offered = {m.id for m in client.models.list().data}
            p["model"] = next((m for m in p["prefer"] if m in offered), p["prefer"][-1])
        except Exception:
            p["model"] = p["prefer"][-1]
        print(f"[llm] {p['name']} model: {p['model']}", file=sys.stderr)
    return p["model"]


def chat_json(system, user, max_tokens=4096, temperature=0.8, skip=(), plain=False):
    """plain=True returns the raw text answer (no JSON mode, no parsing) - used for the long-form chapters."""
    errors = []
    first = os.environ.get("LLM_FIRST")  # e.g. spare-script jobs try the secondary model first to save the main model's daily budget
    for p in sorted(PROVIDERS, key=lambda q: q["name"] != first):
        key = os.environ.get(p["key"])
        if not key or p["name"] in skip:
            continue
        client = OpenAI(base_url=p["base_url"], api_key=key, timeout=180, max_retries=1,
                        default_headers=p.get("headers"))
        model = _model(p, client)
        json_mode = p["json_mode"] and not plain
        for attempt in range(3):
            try:
                kw = {"response_format": {"type": "json_object"}} if json_mode else {}
                if "groq" in p["base_url"] and "gpt-oss" in model:
                    # gpt-oss models think before answering and the hidden thinking eats max_tokens (that is where the empty replies came from)
                    kw["extra_body"] = {"reasoning_effort": "low"}
                wait = p.get("gap", 0) - (time.time() - _last_call.get(p["name"], 0))
                if wait > 0:
                    time.sleep(wait)  # stay under the free per-minute limits
                _last_call[p["name"]] = time.time()
                r = client.chat.completions.create(
                    model=model, temperature=temperature, max_tokens=max_tokens,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kw)
                # GitHub Models (Actions token) answers with text/plain, so the SDK hands back the body as a str
                content = r if isinstance(r, str) else (r.choices[0].message.content or "")
                if plain:
                    out = re.sub(r"^```\w*\s*|\s*```$", "", content.strip()).strip()
                    if len(out.split()) < 40:
                        raise ValueError(f"reply too short {content[:100]!r}")
                else:
                    try:
                        out = _parse(content)
                    except ValueError as pe:
                        raise ValueError(f"unparseable reply {content[:150]!r}") from pe
                print(f"[llm] {p['name']} ({model}) ok", file=sys.stderr)
                return out, p["name"]
            except Exception as e:  # rate limit, outage, bad JSON -> retry, then next provider
                errors.append(f"{p['name']}: {type(e).__name__}: {str(e)[:160]}")
                if "json" in str(e).lower():
                    json_mode = False  # some models fail strict JSON mode; parse the plain answer instead
                if "429" in str(e) or "rate" in str(e).lower():
                    m = re.search(r"try again in ([0-9.]+)\s*(ms|s|m)\b", str(e))
                    wait = float(m.group(1)) * {"ms": 0.001, "s": 1, "m": 60}[m.group(2)] if m else None
                    if wait is not None and wait <= 75 and attempt < 2:
                        time.sleep(wait + 1)  # a per-minute limit: wait it out on this provider
                        continue
                    break  # daily quota exhausted: go straight to the next provider
                time.sleep(4 * (attempt + 1))
    raise RuntimeError("All LLM providers failed: " + " | ".join(errors))


if __name__ == "__main__" and "--selftest" in sys.argv:
    for p in PROVIDERS:
        if not os.environ.get(p["key"]):
            print(f"{p['name']}: no {p['key']}")
            continue
        try:
            out, _ = chat_json("Answer with one JSON object only.", 'Return {"ok": true}.', max_tokens=400, temperature=0,
                               skip=tuple(q["name"] for q in PROVIDERS if q["name"] != p["name"]))
            print(f"{p['name']}: OK {out}")
        except RuntimeError as e:
            print(f"{p['name']}: FAILED {str(e)[:400]}")
    import urllib.request, urllib.error  # diagnostic: GitHub Models user and org endpoints with GitHub's API headers
    for url in ("https://models.github.ai/inference/chat/completions",
                "https://models.github.ai/orgs/cosmicfrontiersci-hub/inference/chat/completions"):
        body = json.dumps({"model": "openai/gpt-4o-mini", "max_tokens": 20,
                           "messages": [{"role": "user", "content": "Reply with the word PONG"}]}).encode()
        req = urllib.request.Request(url, body, {"Content-Type": "application/json", "Accept": "application/vnd.github+json",
                                                 "X-GitHub-Api-Version": "2022-11-28",
                                                 "Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", "")})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(f"RAW {url}: {r.status} {r.headers.get('content-type')} {r.read()[:200]!r}")
        except urllib.error.HTTPError as e:
            print(f"RAW {url}: HTTP {e.code} {e.read()[:200]!r}")
        except Exception as e:
            print(f"RAW {url}: {type(e).__name__} {e}")
