"""Keep a bank of fact-checked spare scripts (config/spares) so a slot can still go out when live script
generation fails. Run daily by GitHub Actions (kind: spares); costs only free LLM calls, no uploads.

  python3 scripts/make_spares.py            # top up to the target
"""
import json, os, subprocess, sys, time
from datetime import datetime
from zoneinfo import ZoneInfo
from common import ROOT, CFG

TARGET = {"short0": 2, "short1": 2, "short2": 2, "long": 2}   # spare scripts kept per slot type
SPARES = ROOT / "config" / "spares"


def used(fmt):
    out = set()
    for m in (ROOT / "episodes").glob("*/metadata.json"):
        try:
            d = json.loads(m.read_text())
            if d.get("format") == fmt:
                out.add(d.get("topic"))
        except Exception:
            pass
    return out


def have(kind):
    """Spares that could still be used: for the same format, topics already published do not count."""
    fmt = "short" if kind.startswith("short") else "long"
    gone = used(fmt)
    n = 0
    for f in SPARES.glob("*.json") if SPARES.exists() else []:
        d = json.loads(f.read_text())
        n += d.get("_kind", "") == kind and d.get("topic") not in gone
    return n


def one(kind, date):
    for attempt in range(2):
        try:
            r = subprocess.run([sys.executable, "generate_script.py", kind, "--spare", "--date", date,
                                "--publish-at", "2099-01-01T00:00:00Z"], cwd=ROOT / "scripts", text=True,
                               env=dict(os.environ, LLM_FIRST="groq-20b"),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=420)
        except subprocess.TimeoutExpired:
            print(f"spare {kind} timed out", flush=True)
            continue
        if r.returncode == 0:
            print(f"banked {kind}: {r.stdout.strip().splitlines()[-1]}", flush=True)
            return
        err = r.stderr.strip().splitlines()
        print(f"spare {kind} failed (attempt {attempt + 1}): {err[-1][:200] if err else ''}", flush=True)
        time.sleep(60)


def main():
    date = datetime.now(ZoneInfo("Asia/Riyadh")).date().isoformat()
    for kind, want in TARGET.items():
        for _ in range(want - have(kind)):
            one(kind, date)
    print({k: have(k) for k in TARGET})


if __name__ == "__main__":
    main()
