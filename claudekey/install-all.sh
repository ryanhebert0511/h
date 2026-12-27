#!/bin/sh
# One-tap install of claudekey for a-Shell (free on the App Store).
# Tap Install on https://ryanhebert0511.github.io/h/claudekey/ or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install-all.sh | sh
# It downloads one Python file into Documents. That file checks itself against
# the fingerprint below, swaps itself in and runs a practice run. An older copy
# stays in place unless the fingerprint matches. Run it again at any time to update.
# This is the Install all script: after claudekey has passed its practice run,
# claudekey downloads OCR Plus from https://ryanhebert0511.github.io/h/ocr/,
# checks it against that page's fingerprint and lets it install itself.
CK_BASE="${CK_BASE:-https://ryanhebert0511.github.io/h/claudekey}"
CK_SHA="0aa98b0f08acf980d29a04a04bd6d9f02c5213e292aeb1fd00f0ab22d37bd316"
CK_DIR="$HOME/Documents"
ck_ok=0
if [ ! -d "$CK_DIR" ]; then
  CK_DIR="$HOME"
fi
echo "Downloading claudekey 1.4.0 ..."
rm -f "$CK_DIR/claudekey.new"
# What counts is that the file arrived, not curl's exit code: older a-Shell versions
# share one exit code between commands that run at the same time, as these do.
curl -fsSL --connect-timeout 20 --max-time 120 --retry 2 "$CK_BASE/claudekey.py" -o "$CK_DIR/claudekey.new"
if [ -s "$CK_DIR/claudekey.new" ]; then
  ck_ok=1
  echo "Checking it. If the next line does not say Installed, tap Install again."
else
  echo "The download failed. Check the internet connection, then tap Install again."
  rm -f "$CK_DIR/claudekey.new"
fi
if [ "$ck_ok" = 1 ]; then python3 "$CK_DIR/claudekey.new" finish-install "$CK_SHA" all; fi
