"""Shared paths, config and network setup for the Cosmic Frontier Science pipeline."""
import json, os, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "config" / "channel.json").read_text())
SECRETS = ROOT / "secrets"
EPISODES = ROOT / "episodes"

# The cloud workspace re-terminates TLS at a proxy; point Python's TLS libraries at its CA bundle.
_CA = "/root/.ccr/ca-bundle.crt"
if os.path.exists(_CA):
    os.environ.setdefault("SSL_CERT_FILE", _CA)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", _CA)
    try:
        import certifi
        certifi.where = lambda: _CA
    except ImportError:
        pass


def episode_dir(slug: str) -> pathlib.Path:
    d = EPISODES / slug
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_env(path: pathlib.Path) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


def pixabay_key() -> str:
    return os.environ.get("PIXABAY_API_KEY") or load_env(SECRETS / "pixabay.env").get("PIXABAY_API_KEY", "")
