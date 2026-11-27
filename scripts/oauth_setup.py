"""One-time OAuth for Cosmic Frontier Science (desktop client, PKCE, loopback redirect).

  python3 scripts/oauth_setup.py url                    -> prints the Google sign-in URL
  python3 scripts/oauth_setup.py exchange "<redirect>"  -> trades the code for tokens and verifies the channel
"""
import base64, hashlib, json, os, pathlib, secrets, sys, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "config" / "channel.json").read_text())
SEC = ROOT / "secrets"
CLIENT = json.loads((ROOT / CFG["oauth"]["client_secret_path"]).read_text())["installed"]
TOKEN_PATH = ROOT / CFG["oauth"]["token_path"]
PKCE_PATH = SEC / ".pkce.json"
REDIRECT = "http://localhost"
SCOPES = CFG["oauth"]["scopes"]
EXPECTED = CFG["channel_id"]


def post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def cmd_url():
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    PKCE_PATH.write_text(json.dumps({"verifier": verifier, "state": state}))
    os.chmod(PKCE_PATH, 0o600)
    q = {
        "client_id": CLIENT["client_id"], "redirect_uri": REDIRECT, "response_type": "code",
        "scope": " ".join(SCOPES), "access_type": "offline", "prompt": "consent select_account",
        "include_granted_scopes": "true", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    print(CLIENT["auth_uri"] + "?" + urllib.parse.urlencode(q))


def cmd_exchange(redirect_url):
    pk = json.loads(PKCE_PATH.read_text())
    params = urllib.parse.parse_qs(urllib.parse.urlparse(redirect_url).query)
    if "error" in params:
        sys.exit(f"Google returned an error: {params['error'][0]}")
    if params.get("state", [""])[0] != pk["state"]:
        sys.exit("State mismatch - start again with the url command.")
    tok = post(CLIENT["token_uri"], {
        "code": params["code"][0], "client_id": CLIENT["client_id"], "client_secret": CLIENT["client_secret"],
        "redirect_uri": REDIRECT, "grant_type": "authorization_code", "code_verifier": pk["verifier"],
    })
    if "refresh_token" not in tok:
        sys.exit("No refresh token returned - revoke the app's access and sign in again.")
    me = get("https://www.googleapis.com/youtube/v3/channels?part=id,snippet&mine=true", tok["access_token"])
    items = me.get("items", [])
    got = [(c["id"], c["snippet"]["title"]) for c in items]
    print("Signed-in channel(s):", got)
    if not any(cid == EXPECTED for cid, _ in got):
        sys.exit(f"WRONG CHANNEL - expected {EXPECTED}. Token NOT saved. Sign in again and pick Cosmic Frontier Science.")
    TOKEN_PATH.write_text(json.dumps({
        "client_id": CLIENT["client_id"], "client_secret": CLIENT["client_secret"], "token_uri": CLIENT["token_uri"],
        "refresh_token": tok["refresh_token"], "scopes": tok.get("scope", "").split(), "channel_id": EXPECTED,
    }, indent=2))
    os.chmod(TOKEN_PATH, 0o600)
    PKCE_PATH.unlink(missing_ok=True)
    print(f"Token saved for {EXPECTED} (Cosmic Frontier Science). Scopes: {tok.get('scope')}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["url"]:
        cmd_url()
    elif sys.argv[1:2] == ["exchange"] and len(sys.argv) == 3:
        cmd_exchange(sys.argv[2])
    else:
        sys.exit(__doc__)
