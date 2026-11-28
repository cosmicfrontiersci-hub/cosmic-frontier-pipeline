"""Free 3-tier LLM fallback chain (OpenAI-compatible SDK).

  1. Groq            https://api.groq.com/openai/v1      GROQ_API_KEY        openai/gpt-oss-120b (llama-3.3-70b-versatile is no longer offered on this key; set GROQ_MODEL to change)
  2. OpenRouter      https://openrouter.ai/api/v1        OPENROUTER_API_KEY  openrouter/free
  3. GitHub Models   https://models.github.ai/inference  GITHUB_TOKEN        openai/gpt-4o-mini   (workflow needs `permissions: models: read`)

chat_json(system, user) returns parsed JSON from the first provider that answers with valid JSON.
"""
import json, os, re, sys, time
from openai import OpenAI

PROVIDERS = [
    {"name": "groq", "base_url": "https://api.groq.com/openai/v1", "key": "GROQ_API_KEY",
     "model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), "json_mode": True},
    {"name": "openrouter", "base_url": "https://openrouter.ai/api/v1", "key": "OPENROUTER_API_KEY",
     "model": os.environ.get("OPENROUTER_MODEL", "openrouter/free"), "json_mode": False},
    {"name": "github-models", "base_url": "https://models.github.ai/inference", "key": "GITHUB_TOKEN",
     "model": os.environ.get("GITHUB_MODELS_MODEL", "openai/gpt-4o-mini"), "json_mode": True},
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


def chat_json(system, user, max_tokens=4096, temperature=0.8, skip=()):
    errors = []
    for p in PROVIDERS:
        key = os.environ.get(p["key"])
        if not key or p["name"] in skip:
            continue
        client = OpenAI(base_url=p["base_url"], api_key=key, timeout=180, max_retries=1)
        json_mode = p["json_mode"]
        for attempt in range(3):
            try:
                kw = {"response_format": {"type": "json_object"}} if json_mode else {}
                r = client.chat.completions.create(
                    model=p["model"], temperature=temperature, max_tokens=max_tokens,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kw)
                # GitHub Models (Actions token) answers with text/plain, so the SDK hands back the body as a str
                content = r if isinstance(r, str) else (r.choices[0].message.content or "")
                try:
                    out = _parse(content)
                except ValueError as pe:
                    raise ValueError(f"unparseable reply {content[:150]!r}") from pe
                print(f"[llm] {p['name']} ({p['model']}) ok", file=sys.stderr)
                return out, p["name"]
            except Exception as e:  # rate limit, outage, bad JSON -> retry, then next provider
                errors.append(f"{p['name']}: {type(e).__name__}: {str(e)[:160]}")
                if "json" in str(e).lower():
                    json_mode = False  # some models fail strict JSON mode; parse the plain answer instead
                if "429" in str(e) or "rate" in str(e).lower():
                    break  # quota exhausted: go straight to the next provider
                time.sleep(4 * (attempt + 1))
    raise RuntimeError("All LLM providers failed: " + " | ".join(errors))


if __name__ == "__main__" and "--selftest" in sys.argv:
    for p in PROVIDERS:
        if not os.environ.get(p["key"]):
            print(f"{p['name']}: no {p['key']}")
            continue
        try:
            out, _ = chat_json("Answer with one JSON object only.", 'Return {"ok": true}.', max_tokens=50, temperature=0,
                               skip=tuple(q["name"] for q in PROVIDERS if q["name"] != p["name"]))
            print(f"{p['name']}: OK {out}")
        except RuntimeError as e:
            print(f"{p['name']}: FAILED {str(e)[:400]}")
