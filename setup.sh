#!/usr/bin/env bash
# Prepare a fresh cloud session: Python + Node packages, then decrypt secrets.
#   CFS_SECRETS_KEY=<passphrase> bash setup.sh
set -euo pipefail
cd "$(dirname "$0")"
pip install --break-system-packages -q edge-tts pillow playwright >/dev/null 2>&1 || pip install --break-system-packages edge-tts pillow playwright
(cd remotion && npm install --no-audit --no-fund --loglevel=error)
mkdir -p secrets && chmod 700 secrets
if [ -n "${CFS_SECRETS_KEY:-}" ]; then
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in secrets.enc -pass env:CFS_SECRETS_KEY | tar -xz -C secrets
  chmod 600 secrets/*
  echo "secrets decrypted: $(ls secrets | tr '\n' ' ')"
else
  echo "CFS_SECRETS_KEY not set - secrets not decrypted" >&2
fi
python3 scripts/youtube.py whoami
