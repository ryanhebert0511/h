#!/bin/sh
# One-tap install of claudekey for a-Shell (free on the App Store).
# Tap the button on https://ryanhebert0511.github.io/h/claudekey/ or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/claudekey/go.sh | sh
# It downloads one Python file into Documents. That file checks itself against
# the fingerprint below, swaps itself in and runs a practice run. An older copy
# stays in place unless the fingerprint matches. Run it again at any time to update.
# This is the one-button setup. After claudekey has passed its practice run it does the
# rest: it installs OCR Plus from https://ryanhebert0511.github.io/h/ocr/, takes the Claude
# API key from the clipboard, checks it with api.anthropic.com, saves it on this iPhone, and
# opens the website again with a short result. The key is never printed or put in the address.
CK_BASE="${CK_BASE:-https://ryanhebert0511.github.io/h/claudekey}"
CK_SHA="cec308ccff772506eceb113c2cbcdf7a3a44b4323438a0f6e07223679be5edab"
CK_DIR="$HOME/Documents"
ck_ok=0
if [ ! -d "$CK_DIR" ]; then
  CK_DIR="$HOME"
fi
echo "Downloading claudekey 1.5.0 ..."
rm -f "$CK_DIR/claudekey.new"
# What counts is that the file arrived, not curl's exit code: older a-Shell versions
# share one exit code between commands that run at the same time, as these do.
curl -fsSL --connect-timeout 20 --max-time 120 --retry 2 "$CK_BASE/claudekey.py" -o "$CK_DIR/claudekey.new"
if [ -s "$CK_DIR/claudekey.new" ]; then
  ck_ok=1
  echo "Checking it. If the next line does not say Installed, tap the same button again."
else
  echo "The download failed. Check the internet connection, then tap the same button again."
  rm -f "$CK_DIR/claudekey.new"
fi
if [ "$ck_ok" = 1 ]; then python3 "$CK_DIR/claudekey.new" finish-install "$CK_SHA" go; fi
