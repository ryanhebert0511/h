#!/bin/sh
# One-tap install of claudekey for a-Shell (free on the App Store).
# Tap Install on https://ryanhebert0511.github.io/h/claudekey/ or paste this line into a-Shell:
#   curl -fsSL https://ryanhebert0511.github.io/h/claudekey/install-all.sh | sh
# It downloads one Python file into Documents. That file checks itself against
# the fingerprint below, swaps itself in and runs a practice run. An older copy
# stays in place until the new one has passed. Run it again at any time to update.
# This is the Install all script: after claudekey has passed its practice run,
# claudekey downloads OCR Plus from https://ryanhebert0511.github.io/h/ocr/,
# checks it against that page's fingerprint and lets it install itself.
CK_BASE="${CK_BASE:-https://ryanhebert0511.github.io/h/claudekey}"
CK_SHA="72048be2952a0c93835f55f5de098b1e4946abed4a24350b9f6c53ce1f8b5867"
CK_DIR="$HOME/Documents"
ck_ok=1
if [ ! -d "$CK_DIR" ]; then
  CK_DIR="$HOME"
fi
echo "Downloading claudekey 1.3.0 ..."
rm -f "$CK_DIR/claudekey.new"
if ! curl -fsSL "$CK_BASE/claudekey.py" -o "$CK_DIR/claudekey.new"; then
  echo "The download failed. Check the internet connection, then tap Install again."
  rm -f "$CK_DIR/claudekey.new"
  ck_ok=0
fi
if [ "$ck_ok" = 1 ]; then python3 "$CK_DIR/claudekey.new" finish-install "$CK_SHA" all; fi
